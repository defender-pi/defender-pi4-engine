# """
# DEFENDER TARGETING ALGORITHM
# =============================
# Integrates YOLOv8 bounding box inference with:
#   - Size-based distance estimation (camera model)
#   - Angle detection from frame center
#   - Kalman filter tracking
#   - Target lock-on logic
#   - Ultrasonic sensor fusion (plug-in ready)

# Architecture:
#   Pi (NCNN inference) → TCP → Laptop (this script)
#   Bounding boxes → TargetingEngine → Distance + Angle → Lock
# """

# import cv2
# import numpy as np
# import math
# import struct
# import socket
# import threading
# import time
# from dataclasses import dataclass, field
# from typing import Optional, List, Tuple

# # ============================================================
# # CONFIGURATION
# # ============================================================

# class Config:
#     # Network
#     PI_HOST         = "192.168.1.100"   # Change to Pi's IP
#     PI_PORT         = 8888
#     FRAME_W         = 640
#     FRAME_H         = 480
#     JPEG_QUALITY    = 80

#     # Camera intrinsics (calibrate for your lens)
#     # Focal length in pixels: f = (pixel_width * known_distance) / known_real_width
#     FOCAL_LENGTH_PX = 600.0             # tune per camera
#     HFOV_DEG        = 62.2              # horizontal FOV (Pi Cam V2 default)
#     VFOV_DEG        = 48.8

#     # Known real-world object widths in meters (for size-based distance)
#     REAL_WIDTHS = {
#         0: 2.5,   # Buffalo  (~2.5m shoulder width)
#         1: 3.0,   # Elephant (~3.0m)
#         2: 1.8,   # Rhino    (~1.8m)
#         3: 1.4,   # Zebra    (~1.4m)
#     }
#     CLASS_NAMES = ["Buffalo", "Elephant", "Rhino", "Zebra"]

#     # Targeting
#     LOCK_CONF_THRESHOLD  = 0.55         # min confidence to lock
#     LOCK_STABLE_FRAMES   = 8            # frames center must stay within tolerance
#     LOCK_CENTER_TOL_PX   = 30           # px tolerance for "stable" lock
#     MAX_TRACK_LOST_MS    = 500          # ms before dropping a track

#     # Kalman
#     PROCESS_NOISE        = 0.03
#     MEASUREMENT_NOISE    = 1.0

#     # Ultrasonic (future)
#     USE_ULTRASONIC       = False        # flip True when sensor is wired
#     ULTRASONIC_WEIGHT    = 0.65         # blend weight toward sensor reading


# # ============================================================
# # DATA STRUCTURES
# # ============================================================

# @dataclass
# class Detection:
#     x: float; y: float; w: float; h: float
#     label: int; prob: float

#     @property
#     def cx(self): return self.x + self.w / 2
#     @property
#     def cy(self): return self.y + self.h / 2
#     @property
#     def area(self): return self.w * self.h


# @dataclass
# class TargetState:
#     detection:      Detection
#     distance_m:     float = 0.0
#     angle_h_deg:    float = 0.0         # horizontal angle from camera center
#     angle_v_deg:    float = 0.0         # vertical angle from camera center
#     kalman_cx:      float = 0.0
#     kalman_cy:      float = 0.0
#     locked:         bool  = False
#     stable_count:   int   = 0
#     last_seen_ms:   float = field(default_factory=lambda: time.time() * 1000)


# # ============================================================
# # DISTANCE ESTIMATOR
# # ============================================================

# class DistanceEstimator:
#     """
#     Primary:   size-based pinhole model
#     Secondary: ultrasonic sensor fusion (stub)
#     """
#     def __init__(self, cfg: Config):
#         self.cfg = cfg

#     def from_bbox(self, det: Detection) -> float:
#         """Estimate distance using known object width and bbox pixel width."""
#         real_w = self.cfg.REAL_WIDTHS.get(det.label, 2.0)
#         if det.w < 1:
#             return 999.0
#         dist = (real_w * self.cfg.FOCAL_LENGTH_PX) / det.w
#         return round(dist, 2)

#     def fuse_ultrasonic(self, bbox_dist: float, ultrasonic_m: float) -> float:
#         """
#         Blend camera estimate with ultrasonic reading.
#         Call this when USE_ULTRASONIC=True and sensor data arrives.
#         """
#         w = self.cfg.ULTRASONIC_WEIGHT
#         return round(w * ultrasonic_m + (1 - w) * bbox_dist, 2)

#     def estimate(self, det: Detection, ultrasonic_m: Optional[float] = None) -> float:
#         base = self.from_bbox(det)
#         if self.cfg.USE_ULTRASONIC and ultrasonic_m is not None:
#             return self.fuse_ultrasonic(base, ultrasonic_m)
#         return base


# # ============================================================
# # ANGLE CALCULATOR
# # ============================================================

# class AngleCalculator:
#     """
#     Converts bbox center pixel offset from frame center
#     to real-world horizontal + vertical angles.
#     """
#     def __init__(self, cfg: Config):
#         self.cfg = cfg
#         self.cx_frame = cfg.FRAME_W / 2
#         self.cy_frame = cfg.FRAME_H / 2
#         # radians per pixel
#         self.h_rad_per_px = math.radians(cfg.HFOV_DEG) / cfg.FRAME_W
#         self.v_rad_per_px = math.radians(cfg.VFOV_DEG) / cfg.FRAME_H

#     def compute(self, px: float, py: float) -> Tuple[float, float]:
#         """
#         Returns (horiz_deg, vert_deg).
#         Positive horizontal = right of center.
#         Positive vertical   = below center.
#         """
#         dx = px - self.cx_frame
#         dy = py - self.cy_frame
#         h_deg = math.degrees(math.atan(dx * self.h_rad_per_px))
#         v_deg = math.degrees(math.atan(dy * self.v_rad_per_px))
#         return round(h_deg, 2), round(v_deg, 2)

#     def bearing_from_distance(self, dist_m: float, h_deg: float) -> Tuple[float, float]:
#         """
#         Given distance and horizontal angle, compute X/Y in world plane.
#         Returns (x_m, y_m) relative to camera origin.
#         """
#         x = dist_m * math.sin(math.radians(h_deg))
#         y = dist_m * math.cos(math.radians(h_deg))
#         return round(x, 3), round(y, 3)


# # ============================================================
# # KALMAN TRACKER
# # ============================================================

# class KalmanTracker:
#     """Per-object Kalman filter (cx, cy, vx, vy)."""
#     def __init__(self, cfg: Config):
#         self.kf = cv2.KalmanFilter(4, 2)
#         self.kf.measurementMatrix = np.array(
#             [[1,0,0,0],[0,1,0,0]], np.float32)
#         self.kf.transitionMatrix = np.array(
#             [[1,0,1,0],[0,1,0,1],[0,0,1,0],[0,0,0,1]], np.float32)
#         self.kf.processNoiseCov = np.eye(4, dtype=np.float32) * cfg.PROCESS_NOISE
#         self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * cfg.MEASUREMENT_NOISE
#         self.initialized = False

#     def update(self, cx: float, cy: float) -> Tuple[float, float]:
#         meas = np.array([[np.float32(cx)], [np.float32(cy)]])
#         if not self.initialized:
#             self.kf.statePre = np.array(
#                 [cx, cy, 0, 0], dtype=np.float32).reshape(4,1)
#             self.initialized = True
#         self.kf.correct(meas)
#         pred = self.kf.predict()
#         return float(pred[0]), float(pred[1])


# # ============================================================
# # TARGETING ENGINE
# # ============================================================

# class TargetingEngine:
#     """
#     Core targeting brain. 
#     Call process_frame() with fresh detections each frame.
#     """
#     def __init__(self, cfg: Config = None):
#         self.cfg        = cfg or Config()
#         self.dist_est   = DistanceEstimator(self.cfg)
#         self.angle_calc = AngleCalculator(self.cfg)
#         self.tracker    = KalmanTracker(self.cfg)
#         self.state:     Optional[TargetState] = None
#         self._ultrasonic_m: Optional[float] = None  # set from sensor thread
#         self._lock      = threading.Lock()

#     # ---- External sensor update (call from ultrasonic thread) ----
#     def update_ultrasonic(self, distance_m: float):
#         with self._lock:
#             self._ultrasonic_m = distance_m

#     # ---- Select best target from detections ----
#     def _select_target(self, dets: List[Detection]) -> Optional[Detection]:
#         """
#         Priority: highest confidence above threshold.
#         Tiebreak: largest bounding box (closest / most visible).
#         """
#         candidates = [d for d in dets if d.prob >= self.cfg.LOCK_CONF_THRESHOLD]
#         if not candidates:
#             return None
#         return max(candidates, key=lambda d: (d.prob, d.area))

#     # ---- Main per-frame call ----
#     def process_frame(self, dets: List[Detection],
#                       ultrasonic_m: Optional[float] = None) -> Optional[TargetState]:

#         if ultrasonic_m is not None:
#             self.update_ultrasonic(ultrasonic_m)
#         with self._lock:
#             sonic = self._ultrasonic_m

#         target_det = self._select_target(dets)

#         if target_det is None:
#             # Lost target — decay stable count
#             if self.state:
#                 now = time.time() * 1000
#                 if now - self.state.last_seen_ms > self.cfg.MAX_TRACK_LOST_MS:
#                     self.state = None
#             return self.state

#         # Kalman smooth the center
#         kcx, kcy = self.tracker.update(target_det.cx, target_det.cy)

#         # Distance & angles
#         dist   = self.dist_est.estimate(target_det, sonic)
#         h_deg, v_deg = self.angle_calc.compute(kcx, kcy)

#         # Lock-on stability check
#         if self.state is None:
#             self.state = TargetState(
#                 detection=target_det,
#                 distance_m=dist,
#                 angle_h_deg=h_deg,
#                 angle_v_deg=v_deg,
#                 kalman_cx=kcx,
#                 kalman_cy=kcy,
#             )
#         else:
#             prev_cx = self.state.kalman_cx
#             prev_cy = self.state.kalman_cy
#             drift = math.hypot(kcx - prev_cx, kcy - prev_cy)

#             self.state.detection    = target_det
#             self.state.distance_m   = dist
#             self.state.angle_h_deg  = h_deg
#             self.state.angle_v_deg  = v_deg
#             self.state.kalman_cx    = kcx
#             self.state.kalman_cy    = kcy
#             self.state.last_seen_ms = time.time() * 1000

#             if drift < self.cfg.LOCK_CENTER_TOL_PX:
#                 self.state.stable_count = min(
#                     self.state.stable_count + 1,
#                     self.cfg.LOCK_STABLE_FRAMES * 2)
#             else:
#                 self.state.stable_count = max(0, self.state.stable_count - 2)

#             self.state.locked = (
#                 self.state.stable_count >= self.cfg.LOCK_STABLE_FRAMES
#             )

#         return self.state

#     # ---- Servo / turret command output ----
#     def get_servo_command(self) -> Tuple[float, float]:
#         """
#         Returns (pan_deg, tilt_deg) to feed a servo controller.
#         Positive pan = rotate right. Positive tilt = tilt down.
#         """
#         if self.state is None:
#             return 0.0, 0.0
#         return self.state.angle_h_deg, self.state.angle_v_deg


# # ============================================================
# # TCP CLIENT (receives boxes from Pi)
# # ============================================================

# BOX_FMT  = '<ffffif'   # x y w h label prob  (24 bytes)
# BOX_SIZE = struct.calcsize(BOX_FMT)

# class PiClient:
#     def __init__(self, host: str, port: int):
#         self.host = host
#         self.port = port
#         self.sock: Optional[socket.socket] = None

#     def connect(self):
#         self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
#         self.sock.connect((self.host, self.port))
#         print(f"[PiClient] Connected to {self.host}:{self.port}")

#     def send_frame(self, frame: np.ndarray, quality: int = 80):
#         _, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
#         data = buf.tobytes()
#         size = struct.pack('<I', len(data))
#         self.sock.sendall(size + data)

#     def recv_detections(self) -> List[Detection]:
#         raw = self.sock.recv(4, socket.MSG_WAITALL)
#         if len(raw) < 4:
#             return []
#         count = struct.unpack('<i', raw)[0]
#         dets = []
#         for _ in range(count):
#             raw_box = self.sock.recv(BOX_SIZE, socket.MSG_WAITALL)
#             if len(raw_box) < BOX_SIZE:
#                 break
#             x, y, w, h, label, prob = struct.unpack(BOX_FMT, raw_box)
#             dets.append(Detection(x, y, w, h, label, prob))
#         return dets

#     def close(self):
#         if self.sock:
#             self.sock.close()


# # ============================================================
# # VISUALIZER
# # ============================================================

# COLORS = [(255,100,0),(0,200,255),(100,255,100),(255,255,0)]
# LOCK_COLOR  = (0, 0, 255)
# TRACK_COLOR = (0, 255, 0)

# def draw_overlay(frame: np.ndarray, dets: List[Detection],
#                  state: Optional[TargetState], cfg: Config):
#     h, w = frame.shape[:2]
#     cx_frame, cy_frame = w // 2, h // 2

#     # Crosshair
#     cv2.line(frame, (cx_frame-20, cy_frame), (cx_frame+20, cy_frame), (180,180,180), 1)
#     cv2.line(frame, (cx_frame, cy_frame-20), (cx_frame, cy_frame+20), (180,180,180), 1)

#     # All detections (dim)
#     for d in dets:
#         color = COLORS[d.label % len(COLORS)]
#         x,y,bw,bh = int(d.x), int(d.y), int(d.w), int(d.h)
#         cv2.rectangle(frame, (x,y), (x+bw, y+bh), color, 1)
#         cv2.putText(frame,
#                     f"{cfg.CLASS_NAMES[d.label]} {d.prob:.0%}",
#                     (x, y-4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

#     # Active target
#     if state:
#         d = state.detection
#         x,y,bw,bh = int(d.x), int(d.y), int(d.w), int(d.h)
#         box_color = LOCK_COLOR if state.locked else TRACK_COLOR
#         thickness = 3 if state.locked else 2

#         # Bounding box
#         cv2.rectangle(frame, (x,y), (x+bw, y+bh), box_color, thickness)

#         # Corner brackets
#         sz = 14
#         for (rx, ry) in [(x,y),(x+bw,y),(x,y+bh),(x+bw,y+bh)]:
#             dx = sz if rx == x else -sz
#             dy = sz if ry == y else -sz
#             cv2.line(frame, (rx,ry), (rx+dx,ry), box_color, 2)
#             cv2.line(frame, (rx,ry), (rx,ry+dy), box_color, 2)

#         # Kalman center dot
#         kcx, kcy = int(state.kalman_cx), int(state.kalman_cy)
#         cv2.circle(frame, (kcx, kcy), 5, box_color, -1)

#         # Line from frame center to target center
#         cv2.line(frame, (cx_frame, cy_frame), (kcx, kcy), (200,200,200), 1, cv2.LINE_AA)

#         # Telemetry HUD
#         label_str = cfg.CLASS_NAMES[d.label]
#         lock_str  = "LOCKED" if state.locked else f"ACQ {state.stable_count}/{cfg.LOCK_STABLE_FRAMES}"
#         lines = [
#             f"{label_str}  {d.prob:.0%}",
#             f"Dist:  {state.distance_m:.1f} m",
#             f"H-Ang: {state.angle_h_deg:+.1f} deg",
#             f"V-Ang: {state.angle_v_deg:+.1f} deg",
#             lock_str,
#         ]
#         ty = y + bh + 16
#         for ln in lines:
#             color = LOCK_COLOR if state.locked else (200,255,200)
#             cv2.putText(frame, ln, (x, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
#             ty += 17

#     return frame


# # ============================================================
# # MAIN LOOP
# # ============================================================

# def main():
#     cfg     = Config()
#     engine  = TargetingEngine(cfg)
#     cap     = cv2.VideoCapture(0)
#     cap.set(cv2.CAP_PROP_FRAME_WIDTH,  cfg.FRAME_W)
#     cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.FRAME_H)

#     # Optionally connect to Pi for remote inference
#     USE_PI = False   # set True to receive boxes over TCP from Pi
#     pi_client = None
#     if USE_PI:
#         pi_client = PiClient(cfg.PI_HOST, cfg.PI_PORT)
#         try:
#             pi_client.connect()
#         except Exception as e:
#             print(f"[WARN] Pi not reachable: {e}. Falling back to local dummy.")
#             pi_client = None

#     print("DEFENDER Targeting System running. ESC = quit.")

#     while True:
#         ret, frame = cap.read()
#         if not ret:
#             break
#         frame = cv2.resize(frame, (cfg.FRAME_W, cfg.FRAME_H))

#         # --- Get detections ---
#         if pi_client:
#             pi_client.send_frame(frame, cfg.JPEG_QUALITY)
#             dets = pi_client.recv_detections()
#         else:
#             # DEMO MODE: simulate a detection in centre of frame
#             dets = [Detection(
#                 x=240, y=160, w=160, h=120,
#                 label=2, prob=0.78
#             )]

#         # --- Run targeting engine ---
#         # Pass ultrasonic reading here when available, e.g.:
#         #   state = engine.process_frame(dets, ultrasonic_m=sonar.read())
#         state = engine.process_frame(dets)

#         # --- Servo command output ---
#         pan, tilt = engine.get_servo_command()
#         # servo_controller.set(pan, tilt)  # plug your servo driver here

#         # --- Visualise ---
#         vis = draw_overlay(frame.copy(), dets, state, cfg)
#         cv2.imshow("DEFENDER Targeting", vis)

#         # Console telemetry
#         if state and state.locked:
#             print(f"[LOCK] {cfg.CLASS_NAMES[state.detection.label]}"
#                   f"  dist={state.distance_m:.1f}m"
#                   f"  H={state.angle_h_deg:+.1f}°"
#                   f"  V={state.angle_v_deg:+.1f}°"
#                   f"  pan={pan:+.1f}° tilt={tilt:+.1f}°")

#         if cv2.waitKey(1) == 27:
#             break

#     cap.release()
#     if pi_client:
#         pi_client.close()
#     cv2.destroyAllWindows()


# if __name__ == "__main__":
#     main()


"""
DEFENDER CLIENT + TARGETING ENGINE
====================================
Single process that:
  1. Owns the camera (VideoCapture)
  2. Sends JPEG frames to Pi inference engine over TCP
  3. Receives bounding boxes back
  4. Runs targeting (distance, angle, Kalman, lock-on)
  5. Draws full HUD overlay
"""

import argparse
import socket
import struct
import cv2
import numpy as np
import math
import time
from typing import Optional, List, Tuple
from dataclasses import dataclass

# ============================================================
# CLI
# ============================================================

parser = argparse.ArgumentParser(description="DEFENDER Edge Camera Client")
parser.add_argument('--wsl',  action='store_true', help="Route to WSL (127.0.0.1)")
parser.add_argument('--ip',   type=str,            help="Manual IP override")
args = parser.parse_args()

PORT = 8888
if args.ip:
    TARGET_IP = args.ip
    print(f"[*] ENGINE MODE: Custom IP Override -> {TARGET_IP}:{PORT}")
elif args.wsl:
    TARGET_IP = '127.0.0.1'
    print(f"[*] ENGINE MODE: WSL Local Testing -> {TARGET_IP}:{PORT}")
else:
    TARGET_IP = '100.122.74.118'
    print(f"[*] ENGINE MODE: Raspberry Pi (Tailscale) -> {TARGET_IP}:{PORT}")

# ============================================================
# CONFIG
# ============================================================

TARGET_SIZE  = 416
CLASS_NAMES  = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}
BOX_COLORS   = [(255,255,0),(0,69,255),(0,215,255),(0,255,0)]  # BGR per class

# --- Camera intrinsics (tune per lens) ---
FOCAL_LENGTH_PX  = 600.0    # pixels  — calibrate: f = (px_w * known_dist) / known_real_w
HFOV_DEG         = 62.2     # horizontal field of view
VFOV_DEG         = 48.8     # vertical field of view

# Known real-world shoulder widths in metres
REAL_WIDTHS = {0: 2.5, 1: 3.0, 2: 1.8, 3: 1.4}

# --- Lock-on thresholds ---
LOCK_CONF_THRESHOLD  = 0.45   # min prob to consider as target
LOCK_STABLE_FRAMES   = 8      # consecutive frames within tolerance to call LOCKED
LOCK_CENTER_TOL_PX   = 25     # px — max drift still counted as "stable"
MAX_LOST_MS          = 600    # ms before dropping track entirely

# --- Kalman ---
PROCESS_NOISE        = 0.03
MEASUREMENT_NOISE    = 1.0

# --- Ultrasonic (future plug-in) ---
USE_ULTRASONIC       = False   # flip True when wired
ULTRASONIC_WEIGHT    = 0.65    # blend weight toward sensor reading

# ============================================================
# DATA
# ============================================================

@dataclass
class Detection:
    x: float; y: float; w: float; h: float
    label: int; prob: float

    @property
    def cx(self): return self.x + self.w / 2
    @property
    def cy(self): return self.y + self.h / 2
    @property
    def area(self): return self.w * self.h

# ============================================================
# KALMAN TRACKER  (cx, cy, vx, vy)
# ============================================================

class KalmanTracker:
    def __init__(self):
        self.kf = cv2.KalmanFilter(4, 2)
        self.kf.measurementMatrix  = np.array([[1,0,0,0],[0,1,0,0]], np.float32)
        self.kf.transitionMatrix   = np.array([[1,0,1,0],[0,1,0,1],
                                               [0,0,1,0],[0,0,0,1]], np.float32)
        self.kf.processNoiseCov    = np.eye(4, dtype=np.float32) * PROCESS_NOISE
        self.kf.measurementNoiseCov= np.eye(2, dtype=np.float32) * MEASUREMENT_NOISE
        self.initialized           = False

    def update(self, cx: float, cy: float) -> Tuple[float, float]:
        if not self.initialized:
            self.kf.statePre = np.array([cx, cy, 0, 0], np.float32).reshape(4,1)
            self.initialized = True
        self.kf.correct(np.array([[np.float32(cx)],[np.float32(cy)]]))
        pred = self.kf.predict()
        return float(pred[0]), float(pred[1])

    def reset(self):
        self.initialized = False

# ============================================================
# DISTANCE ESTIMATOR
# ============================================================

def estimate_distance(det: Detection, ultrasonic_m: Optional[float] = None) -> float:
    """Pinhole model. Fuses ultrasonic if available."""
    real_w = REAL_WIDTHS.get(det.label, 2.0)
    bbox_dist = (real_w * FOCAL_LENGTH_PX) / det.w if det.w > 1 else 999.0
    if USE_ULTRASONIC and ultrasonic_m is not None:
        return round(ULTRASONIC_WEIGHT * ultrasonic_m +
                     (1 - ULTRASONIC_WEIGHT) * bbox_dist, 2)
    return round(bbox_dist, 2)

# ============================================================
# ANGLE CALCULATOR
# ============================================================

H_RAD_PER_PX = math.radians(HFOV_DEG) / TARGET_SIZE
V_RAD_PER_PX = math.radians(VFOV_DEG) / TARGET_SIZE
CX_FRAME     = TARGET_SIZE / 2
CY_FRAME     = TARGET_SIZE / 2

def compute_angles(px: float, py: float) -> Tuple[float, float]:
    """Returns (horiz_deg, vert_deg) from frame centre. Right/Down = positive."""
    h_deg = math.degrees(math.atan((px - CX_FRAME) * H_RAD_PER_PX))
    v_deg = math.degrees(math.atan((py - CY_FRAME) * V_RAD_PER_PX))
    return round(h_deg, 2), round(v_deg, 2)

# ============================================================
# TARGET STATE
# ============================================================

class TargetState:
    def __init__(self):
        self.det:          Optional[Detection] = None
        self.kalman_cx:    float = 0.0
        self.kalman_cy:    float = 0.0
        self.distance_m:   float = 0.0
        self.angle_h:      float = 0.0
        self.angle_v:      float = 0.0
        self.stable_count: int   = 0
        self.locked:       bool  = False
        self.last_seen_ms: float = 0.0

    def is_expired(self) -> bool:
        return (time.time() * 1000 - self.last_seen_ms) > MAX_LOST_MS

    def servo_command(self) -> Tuple[float, float]:
        """(pan_deg, tilt_deg) — feed directly to servo driver."""
        return self.angle_h, self.angle_v

# ============================================================
# TARGETING ENGINE
# ============================================================

class TargetingEngine:
    def __init__(self):
        self.kalman = KalmanTracker()
        self.state  = TargetState()
        self._has_target = False

    def _best_detection(self, dets: List[Detection]) -> Optional[Detection]:
        candidates = [d for d in dets if d.prob >= LOCK_CONF_THRESHOLD]
        if not candidates:
            return None
        return max(candidates, key=lambda d: (d.prob, d.area))

    def process(self, dets: List[Detection],
                ultrasonic_m: Optional[float] = None) -> TargetState:

        best = self._best_detection(dets)

        if best is None:
            # No candidate — check if track has expired
            if self._has_target and self.state.is_expired():
                self._has_target = False
                self.kalman.reset()
                self.state = TargetState()
            return self.state

        # Kalman smooth
        kcx, kcy = self.kalman.update(best.cx, best.cy)

        # Compute targeting data
        dist         = estimate_distance(best, ultrasonic_m)
        h_ang, v_ang = compute_angles(kcx, kcy)

        now_ms = time.time() * 1000

        if not self._has_target:
            # Fresh acquisition
            self._has_target       = True
            self.state.stable_count = 0
            self.state.locked       = False
        else:
            # Stability gate
            drift = math.hypot(kcx - self.state.kalman_cx,
                               kcy - self.state.kalman_cy)
            if drift < LOCK_CENTER_TOL_PX:
                self.state.stable_count = min(self.state.stable_count + 1,
                                              LOCK_STABLE_FRAMES * 2)
            else:
                self.state.stable_count = max(0, self.state.stable_count - 2)

            self.state.locked = self.state.stable_count >= LOCK_STABLE_FRAMES

        # Write state
        self.state.det          = best
        self.state.kalman_cx    = kcx
        self.state.kalman_cy    = kcy
        self.state.distance_m   = dist
        self.state.angle_h      = h_ang
        self.state.angle_v      = v_ang
        self.state.last_seen_ms = now_ms

        return self.state

# ============================================================
# HUD DRAW
# ============================================================

LOCK_COLOR  = (0, 0, 255)
TRACK_COLOR = (0, 255, 80)

def draw_hud(frame: np.ndarray, dets: List[Detection], state: TargetState,
             fps: float, latency_ms: float):

    # All raw detections (thin)
    for d in dets:
        col = BOX_COLORS[d.label % len(BOX_COLORS)]
        cv2.rectangle(frame, (int(d.x), int(d.y)),
                      (int(d.x+d.w), int(d.y+d.h)), col, 1)
        cv2.putText(frame,
                    f"{CLASS_NAMES.get(d.label,'?')} {d.prob:.0%}",
                    (int(d.x), int(d.y)-4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, col, 1)

    # Crosshair
    cv2.line(frame, (CX_FRAME-18, CY_FRAME), (CX_FRAME+18, CY_FRAME), (160,160,160), 1)
    cv2.line(frame, (CX_FRAME, CY_FRAME-18), (CX_FRAME, CY_FRAME+18), (160,160,160), 1)

    # Active target overlay
    if state.det is not None:
        d   = state.det
        col = LOCK_COLOR if state.locked else TRACK_COLOR
        thk = 3 if state.locked else 2
        x, y, bw, bh = int(d.x), int(d.y), int(d.w), int(d.h)

        # Bounding box
        cv2.rectangle(frame, (x,y), (x+bw, y+bh), col, thk)

        # Corner brackets
        for (rx, ry) in [(x,y),(x+bw,y),(x,y+bh),(x+bw,y+bh)]:
            dx = 12 if rx == x else -12
            dy = 12 if ry == y else -12
            cv2.line(frame, (rx,ry), (rx+dx,ry), col, 2)
            cv2.line(frame, (rx,ry), (rx,ry+dy), col, 2)

        # Kalman centre dot + line from crosshair
        kcx, kcy = int(state.kalman_cx), int(state.kalman_cy)
        cv2.circle(frame, (kcx, kcy), 5, col, -1)
        cv2.line(frame, (CX_FRAME, CY_FRAME), (kcx, kcy), (100,100,100), 1, cv2.LINE_AA)

        # Telemetry panel below box
        lock_str = ">>> LOCKED <<<" if state.locked else \
                   f"ACQ {state.stable_count}/{LOCK_STABLE_FRAMES}"
        lines = [
            f"{CLASS_NAMES.get(d.label,'?')}  {d.prob:.0%}",
            f"Dist : {state.distance_m:.1f} m",
            f"H    : {state.angle_h:+.1f} deg",
            f"V    : {state.angle_v:+.1f} deg",
            lock_str,
        ]
        ty = y + bh + 16
        for ln in lines:
            cv2.putText(frame, ln, (x, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1)
            ty += 16

    # FPS / latency panel (top-left)
    cv2.rectangle(frame, (0,0), (165, 42), (0,0,0), -1)
    cv2.putText(frame, f"FPS: {int(fps)}",
                (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,255), 1)
    cv2.putText(frame, f"Lat: {int(latency_ms)} ms",
                (8, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255,255,255), 1)

# ============================================================
# NETWORK HELPERS
# ============================================================

def recvall(sock: socket.socket, n: int) -> Optional[bytes]:
    data = bytearray()
    while len(data) < n:
        pkt = sock.recv(n - len(data))
        if not pkt:
            return None
        data.extend(pkt)
    return bytes(data)

def connect_to_engine() -> socket.socket:
    while True:
        try:
            print(f"[*] Connecting to DEFENDER Engine ({TARGET_IP}:{PORT})...")
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(5.0)
            s.connect((TARGET_IP, PORT))
            s.settimeout(None)
            print("[+] Connected to Inference Engine!")
            return s
        except Exception as e:
            print(f"[-] Failed ({e}). Retrying in 3s...")
            time.sleep(3)

# ============================================================
# MAIN
# ============================================================

def main():
    cap = cv2.VideoCapture(0)
    time.sleep(1.0)

    engine         = TargetingEngine()
    prev_frame_time = 0.0

    while True:  # outer reconnect loop
        sock = connect_to_engine()

        try:
            while True:
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue

                start = time.time()

                # 1. Resize + encode
                frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
                _, img_enc = cv2.imencode('.jpg', frame_resized,
                                          [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                data = img_enc.tobytes()

                # 2. Send to Pi
                sock.sendall(struct.pack("<I", len(data)) + data)

                # 3. Receive count
                count_raw = recvall(sock, 4)
                if not count_raw:
                    print("[!] Engine disconnected.")
                    break
                obj_count = struct.unpack("<i", count_raw)[0]

                if obj_count < 0 or obj_count > 1000:
                    print(f"[!] Bad count {obj_count}, skipping.")
                    continue

                # 4. Receive boxes
                dets: List[Detection] = []
                if obj_count > 0:
                    box_data = recvall(sock, obj_count * 24)
                    if not box_data:
                        break
                    for i in range(obj_count):
                        chunk = box_data[i*24:(i+1)*24]
                        x, y, w, h, label, prob = struct.unpack("<ffffif", chunk)
                        dets.append(Detection(x, y, w, h, label, prob))

                # 5. Run targeting engine
                #    Pass ultrasonic reading here when wired:
                #      state = engine.process(dets, ultrasonic_m=sonar.read())
                state = engine.process(dets)

                # 6. Servo output (plug your driver here)
                pan, tilt = state.servo_command()
                # servo.set_pan(pan)
                # servo.set_tilt(tilt)

                # 7. FPS
                now = time.time()
                fps = 1.0 / (now - prev_frame_time) if (now - prev_frame_time) > 0 else 0
                prev_frame_time = now
                latency_ms = (now - start) * 1000

                # 8. Draw HUD
                draw_hud(frame_resized, dets, state, fps, latency_ms)

                # Console lock log
                if state.locked:
                    print(f"[LOCK] {CLASS_NAMES.get(state.det.label,'?')}"
                          f"  dist={state.distance_m:.1f}m"
                          f"  H={state.angle_h:+.1f}°  V={state.angle_v:+.1f}°"
                          f"  pan={pan:+.1f}°  tilt={tilt:+.1f}°")

                cv2.imshow("DEFENDER", frame_resized)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    cap.release()
                    sock.close()
                    cv2.destroyAllWindows()
                    return

        except (ConnectionResetError, BrokenPipeError, struct.error) as e:
            print(f"[!] Stream error: {e}")
            sock.close()


if __name__ == "__main__":
    main()