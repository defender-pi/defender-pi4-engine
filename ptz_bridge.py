# """
# PTZ BRIDGE  —  DEFENDER INTERMEDIATE CONTROLLER
# =================================================
# Sits BETWEEN the inference engine and the ESP32-CAM PTZ unit.

# Architecture:
#   ┌──────────────┐   TCP boxes   ┌─────────────┐   UDP angles  ┌──────────────┐
#   │ Inference    │ ────────────► │  PTZ BRIDGE │ ────────────► │  ESP32-CAM   │
#   │ Engine (Pi/  │               │  (this file)│               │  PTZ Firmware│
#   │  WSL)        │               │             │               └──────────────┘
#   └──────────────┘               │  • targeting│
#         ▲                        │  • Kalman   │
#         │  MJPEG stream          │  • angle→   │
#   ┌─────┴────────┐               │    servo    │
#   │ ESP32 /stream│               └─────────────┘
#   └──────────────┘

# Run this on your LAPTOP / PC.

# Usage:
#   python ptz_bridge.py --esp 192.168.1.x  [--wsl | --ip ENGINE_IP]

#   --esp     IP of the ESP32-CAM on your LAN  (required)
#   --wsl     engine is WSL  (127.0.0.1:8888)
#   --ip      custom engine IP
#   (default engine = Tailscale Pi at 100.122.74.118)

#   --show    open a small preview window (OpenCV)
#   --flip    vertically flip preview (not the stream)
# """

# import argparse
# import socket
# import struct
# import math
# import time
# import threading
# import urllib.request
# import sys
# from typing import Optional, Tuple
# from dataclasses import dataclass

# try:
#     import cv2
#     import numpy as np
#     CV2_AVAILABLE = True
# except ImportError:
#     CV2_AVAILABLE = False
#     print("[WARN] OpenCV not found — running headless (no preview)")

# # ═══════════════════════════════════════════════════════════════════════════════
# # CLI
# # ═══════════════════════════════════════════════════════════════════════════════

# parser = argparse.ArgumentParser(description="DEFENDER PTZ Bridge")
# parser.add_argument('--esp',  type=str, required=True, help="ESP32-CAM IP (e.g. 192.168.1.42)")
# parser.add_argument('--wsl',  action='store_true',     help="Engine = WSL localhost")
# parser.add_argument('--ip',   type=str,                help="Engine IP override")
# parser.add_argument('--show', action='store_true',     help="Show preview window")
# parser.add_argument('--flip', action='store_true',     help="Flip preview vertically")
# args = parser.parse_args()

# ENGINE_PORT = 8888
# ESP_UDP_PORT = 5005
# ESP_STREAM_PORT = 80
# TARGET_SIZE = 416

# if args.ip:
#     ENGINE_IP = args.ip
# elif args.wsl:
#     ENGINE_IP = '127.0.0.1'
# else:
#     ENGINE_IP = '100.122.74.118'   # Tailscale Pi

# print(f"[CONFIG] Engine    : {ENGINE_IP}:{ENGINE_PORT}")
# print(f"[CONFIG] ESP32-CAM : {args.esp}  (stream + UDP:{ESP_UDP_PORT})")

# # ═══════════════════════════════════════════════════════════════════════════════
# # PAN-TILT CONFIG
# # ═══════════════════════════════════════════════════════════════════════════════

# # Servo home positions (degrees) — must match ESP32 firmware PAN_HOME / TILT_HOME
# PAN_HOME   = 90
# TILT_HOME  = 90

# # Servo travel limits
# PAN_MIN, PAN_MAX   = 20, 160
# TILT_MIN, TILT_MAX = 40, 140

# # Camera FOV — must match what the engine / targeting engine uses
# HFOV_DEG = 62.2
# VFOV_DEG = 48.8

# # Sensitivity scale: 1.0 = full angular correction per frame
# # Lower = smoother/slower tracking; higher = snappier
# PAN_GAIN  = 0.35
# TILT_GAIN = 0.35

# # Dead-zone: angles smaller than this (deg) are ignored (prevents jitter)
# DEADZONE_DEG = 0.8

# # Lock-on / detection thresholds
# LOCK_CONF_THRESHOLD = 0.45
# LOCK_STABLE_FRAMES  = 8
# LOCK_CENTER_TOL_PX  = 25
# MAX_LOST_MS         = 600

# # ═══════════════════════════════════════════════════════════════════════════════
# # DATA STRUCTURES
# # ═══════════════════════════════════════════════════════════════════════════════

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

# CLASS_NAMES = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}

# # ═══════════════════════════════════════════════════════════════════════════════
# # KALMAN TRACKER
# # ═══════════════════════════════════════════════════════════════════════════════

# class KalmanTracker:
#     def __init__(self):
#         if not CV2_AVAILABLE:
#             self._cx = self._cy = None
#             return
#         self.kf = cv2.KalmanFilter(4, 2)
#         self.kf.measurementMatrix   = np.array([[1,0,0,0],[0,1,0,0]], np.float32)
#         self.kf.transitionMatrix    = np.array([[1,0,1,0],[0,1,0,1],
#                                                 [0,0,1,0],[0,0,0,1]], np.float32)
#         self.kf.processNoiseCov     = np.eye(4, dtype=np.float32) * 0.03
#         self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * 1.0
#         self.initialized = False

#     def update(self, cx: float, cy: float) -> Tuple[float, float]:
#         if not CV2_AVAILABLE:
#             return cx, cy
#         if not self.initialized:
#             self.kf.statePre = np.array([cx, cy, 0, 0], np.float32).reshape(4,1)
#             self.initialized = True
#         self.kf.correct(np.array([[np.float32(cx)],[np.float32(cy)]]))
#         pred = self.kf.predict()
#         return float(pred[0]), float(pred[1])

#     def reset(self):
#         if CV2_AVAILABLE:
#             self.initialized = False

# # ═══════════════════════════════════════════════════════════════════════════════
# # ANGLE → SERVO CONVERTER
# # ═══════════════════════════════════════════════════════════════════════════════

# H_RAD_PER_PX = math.radians(HFOV_DEG) / TARGET_SIZE
# V_RAD_PER_PX = math.radians(VFOV_DEG) / TARGET_SIZE
# CX_FRAME = TARGET_SIZE // 2
# CY_FRAME = TARGET_SIZE // 2

# def pixel_error_to_angle(px: float, py: float) -> Tuple[float, float]:
#     """
#     Given the pixel coordinates of the target centre,
#     returns (h_error_deg, v_error_deg) — angular offset from frame centre.
#     Positive h = target is to the RIGHT  → pan CW (increase angle)
#     Positive v = target is BELOW centre  → tilt down (decrease angle)
#     """
#     h_deg = math.degrees(math.atan((px - CX_FRAME) * H_RAD_PER_PX))
#     v_deg = math.degrees(math.atan((py - CY_FRAME) * V_RAD_PER_PX))
#     return h_deg, v_deg


# class ServoController:
#     """Converts angular errors into absolute servo positions."""
#     def __init__(self):
#         self.pan_abs  = float(PAN_HOME)
#         self.tilt_abs = float(TILT_HOME)

#     def update(self, h_error_deg: float, v_error_deg: float) -> Tuple[int, int]:
#         """
#         Apply proportional gain + dead-zone, return clamped servo positions.
#         Pan  : positive error → target right  → pan angle increases
#         Tilt : positive error → target down   → tilt angle decreases
#                (servo geometry: increasing tilt angle = cam looks up on most brackets)
#         """
#         if abs(h_error_deg) > DEADZONE_DEG:
#             self.pan_abs  += h_error_deg * PAN_GAIN
#         if abs(v_error_deg) > DEADZONE_DEG:
#             self.tilt_abs -= v_error_deg * TILT_GAIN   # invert for typical bracket

#         self.pan_abs  = max(PAN_MIN,  min(PAN_MAX,  self.pan_abs))
#         self.tilt_abs = max(TILT_MIN, min(TILT_MAX, self.tilt_abs))

#         return int(round(self.pan_abs)), int(round(self.tilt_abs))

#     def home(self):
#         self.pan_abs  = float(PAN_HOME)
#         self.tilt_abs = float(TILT_HOME)

# # ═══════════════════════════════════════════════════════════════════════════════
# # TARGETING STATE (lock-on logic — mirrors defender_client but no GUI)
# # ═══════════════════════════════════════════════════════════════════════════════

# class TargetingEngine:
#     def __init__(self):
#         self.kalman      = KalmanTracker()
#         self.stable_count = 0
#         self.locked       = False
#         self._has_target  = False
#         self._last_kcx    = CX_FRAME
#         self._last_kcy    = CY_FRAME
#         self._last_seen   = 0.0

#     def process(self, dets):
#         """Returns (kcx, kcy, locked) or None if no valid target."""
#         candidates = [d for d in dets if d.prob >= LOCK_CONF_THRESHOLD]
#         if not candidates:
#             if self._has_target and (time.time()*1000 - self._last_seen) > MAX_LOST_MS:
#                 self._has_target = False
#                 self.kalman.reset()
#                 self.stable_count = 0
#                 self.locked = False
#             return None

#         best = max(candidates, key=lambda d: (d.prob, d.area))
#         kcx, kcy = self.kalman.update(best.cx, best.cy)

#         if not self._has_target:
#             self._has_target = True
#             self.stable_count = 0
#             self.locked = False
#         else:
#             drift = math.hypot(kcx - self._last_kcx, kcy - self._last_kcy)
#             if drift < LOCK_CENTER_TOL_PX:
#                 self.stable_count = min(self.stable_count + 1, LOCK_STABLE_FRAMES * 2)
#             else:
#                 self.stable_count = max(0, self.stable_count - 2)
#             self.locked = self.stable_count >= LOCK_STABLE_FRAMES

#         self._last_kcx  = kcx
#         self._last_kcy  = kcy
#         self._last_seen = time.time() * 1000
#         return kcx, kcy, self.locked, best

# # ═══════════════════════════════════════════════════════════════════════════════
# # ESP32 UDP SENDER
# # ═══════════════════════════════════════════════════════════════════════════════

# class ESP32Commander:
#     """Sends 8-byte UDP packets [float pan][float tilt] to the ESP32."""
#     def __init__(self, esp_ip: str, port: int = ESP_UDP_PORT):
#         self.esp_ip = esp_ip
#         self.port   = port
#         self.sock   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

#     def send(self, pan_deg: int, tilt_deg: int):
#         pkt = struct.pack('<ff', float(pan_deg), float(tilt_deg))
#         try:
#             self.sock.sendto(pkt, (self.esp_ip, self.port))
#         except Exception as e:
#             print(f"[UDP] Send error: {e}")

#     def home(self):
#         self.send(PAN_HOME, TILT_HOME)

#     def close(self):
#         self.sock.close()

# # ═══════════════════════════════════════════════════════════════════════════════
# # MJPEG STREAM READER (pulls from ESP32 /stream endpoint)
# # ═══════════════════════════════════════════════════════════════════════════════

# class MJPEGReader:
#     """
#     Reads MJPEG stream from ESP32 in a background thread.
#     Exposes latest_frame (BGR numpy array) and latest_jpeg (raw bytes).
#     """
#     def __init__(self, url: str):
#         self.url          = url
#         self.latest_frame: Optional[bytes] = None   # raw JPEG bytes
#         self._lock        = threading.Lock()
#         self._running     = False
#         self._thread      = None

#     def start(self):
#         self._running = True
#         self._thread  = threading.Thread(target=self._read_loop, daemon=True)
#         self._thread.start()

#     def get_frame(self) -> Optional[bytes]:
#         with self._lock:
#             return self.latest_frame

#     def _read_loop(self):
#         while self._running:
#             try:
#                 print(f"[MJPEG] Connecting to {self.url}")
#                 req = urllib.request.urlopen(self.url, timeout=10)
#                 boundary = None
#                 buf = b''

#                 while self._running:
#                     chunk = req.read(4096)
#                     if not chunk:
#                         break
#                     buf += chunk

#                     # Detect JPEG frames by SOI/EOI markers
#                     start = buf.find(b'\xff\xd8')
#                     end   = buf.find(b'\xff\xd9')
#                     if start != -1 and end != -1 and end > start:
#                         jpeg = buf[start:end+2]
#                         with self._lock:
#                             self.latest_frame = jpeg
#                         buf = buf[end+2:]

#             except Exception as e:
#                 print(f"[MJPEG] Error: {e} — retrying in 3s")
#                 time.sleep(3)

#     def stop(self):
#         self._running = False

# # ═══════════════════════════════════════════════════════════════════════════════
# # ENGINE TCP PROTOCOL HELPERS
# # ═══════════════════════════════════════════════════════════════════════════════

# def recvall(sock: socket.socket, n: int) -> Optional[bytes]:
#     data = bytearray()
#     while len(data) < n:
#         pkt = sock.recv(n - len(data))
#         if not pkt:
#             return None
#         data.extend(pkt)
#     return bytes(data)


# def connect_engine() -> socket.socket:
#     while True:
#         try:
#             print(f"[ENGINE] Connecting to {ENGINE_IP}:{ENGINE_PORT}...")
#             s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
#             s.settimeout(5.0)
#             s.connect((ENGINE_IP, ENGINE_PORT))
#             s.settimeout(None)
#             print("[ENGINE] Connected!")
#             return s
#         except Exception as e:
#             print(f"[ENGINE] Failed ({e}) — retrying in 3s")
#             time.sleep(3)

# # ═══════════════════════════════════════════════════════════════════════════════
# # MAIN LOOP
# # ═══════════════════════════════════════════════════════════════════════════════

# def main():
#     stream_url = f"http://{args.esp}/stream"
#     print(f"[INFO] Stream URL  : {stream_url}")
#     print(f"[INFO] Engine      : {ENGINE_IP}:{ENGINE_PORT}")
#     print(f"[INFO] ESP UDP     : {args.esp}:{ESP_UDP_PORT}")
#     print("[INFO] Press Ctrl+C to quit\n")

#     # Start MJPEG reader
#     mjpeg = MJPEGReader(stream_url)
#     mjpeg.start()

#     # Give stream a moment to buffer
#     print("[INFO] Waiting for first frame...")
#     for _ in range(30):
#         if mjpeg.get_frame():
#             break
#         time.sleep(0.2)
#     if not mjpeg.get_frame():
#         print("[WARN] No frame yet — continuing anyway")

#     esp_cmd   = ESP32Commander(args.esp)
#     targeting = TargetingEngine()
#     servo_ctl = ServoController()
#     esp_cmd.home()

#     prev_time = time.time()
#     frame_count = 0

#     while True:   # reconnect loop
#         sock = connect_engine()

#         try:
#             while True:
#                 # ── Grab latest JPEG from ESP32 stream ──────────────────────
#                 raw_jpeg = mjpeg.get_frame()
#                 if raw_jpeg is None:
#                     time.sleep(0.01)
#                     continue

#                 t_start = time.time()

#                 # ── Decode + resize to TARGET_SIZE ──────────────────────────
#                 if CV2_AVAILABLE:
#                     np_arr = np.frombuffer(raw_jpeg, dtype=np.uint8)
#                     frame  = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
#                     if frame is None:
#                         continue
#                     frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
#                     if args.flip:
#                         frame_resized = cv2.flip(frame_resized, 0)
#                     _, enc = cv2.imencode('.jpg', frame_resized,
#                                           [cv2.IMWRITE_JPEG_QUALITY, 80])
#                     send_bytes = enc.tobytes()
#                 else:
#                     # Headless: send raw JPEG as-is
#                     send_bytes = raw_jpeg

#                 # ── Send to engine ───────────────────────────────────────────
#                 sock.sendall(struct.pack("<I", len(send_bytes)) + send_bytes)

#                 # ── Receive detection count ──────────────────────────────────
#                 count_raw = recvall(sock, 4)
#                 if not count_raw:
#                     print("[ENGINE] Disconnected")
#                     break
#                 obj_count = struct.unpack("<i", count_raw)[0]

#                 if obj_count < 0 or obj_count > 1000:
#                     print(f"[ENGINE] Bad count {obj_count}, skipping")
#                     continue

#                 # ── Receive bounding boxes ───────────────────────────────────
#                 dets = []
#                 if obj_count > 0:
#                     box_data = recvall(sock, obj_count * 24)
#                     if not box_data:
#                         break
#                     for i in range(obj_count):
#                         chunk = box_data[i*24:(i+1)*24]
#                         x, y, w, h, label, prob = struct.unpack("<ffffif", chunk)
#                         dets.append(Detection(x, y, w, h, label, prob))

#                 # ── Run targeting ────────────────────────────────────────────
#                 result = targeting.process(dets)

#                 if result is not None:
#                     kcx, kcy, locked, best_det = result

#                     # Angular error from frame centre
#                     h_err, v_err = pixel_error_to_angle(kcx, kcy)

#                     # Convert to absolute servo positions
#                     pan_abs, tilt_abs = servo_ctl.update(h_err, v_err)

#                     # Send to ESP32 over UDP
#                     esp_cmd.send(pan_abs, tilt_abs)

#                     # Console output
#                     lock_str = "LOCKED" if locked else "tracking"
#                     label_str = CLASS_NAMES.get(best_det.label, '?')
#                     print(f"[{lock_str:8s}] {label_str:8s} | "
#                           f"err=({h_err:+5.1f}°, {v_err:+5.1f}°) | "
#                           f"servo=({pan_abs:3d}°, {tilt_abs:3d}°) | "
#                           f"conf={best_det.prob:.0%}")
#                 else:
#                     # No target — slowly return to home
#                     servo_ctl.pan_abs  += (PAN_HOME  - servo_ctl.pan_abs)  * 0.05
#                     servo_ctl.tilt_abs += (TILT_HOME - servo_ctl.tilt_abs) * 0.05
#                     pan_h = int(round(servo_ctl.pan_abs))
#                     tilt_h = int(round(servo_ctl.tilt_abs))
#                     esp_cmd.send(pan_h, tilt_h)

#                 # ── Preview window (optional) ────────────────────────────────
#                 if args.show and CV2_AVAILABLE and result is not None:
#                     kcx, kcy, locked, best_det = result
#                     col = (0, 0, 255) if locked else (0, 255, 80)
#                     cv2.circle(frame_resized, (int(kcx), int(kcy)), 6, col, -1)
#                     cv2.line(frame_resized,
#                              (CX_FRAME-15, CY_FRAME), (CX_FRAME+15, CY_FRAME),
#                              (160,160,160), 1)
#                     cv2.line(frame_resized,
#                              (CX_FRAME, CY_FRAME-15), (CX_FRAME, CY_FRAME+15),
#                              (160,160,160), 1)
#                     d = best_det
#                     cv2.rectangle(frame_resized,
#                                   (int(d.x), int(d.y)),
#                                   (int(d.x+d.w), int(d.y+d.h)), col, 2)
#                     cv2.putText(frame_resized,
#                                 f"pan={int(servo_ctl.pan_abs)} tilt={int(servo_ctl.tilt_abs)}",
#                                 (5, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
#                                 (0,255,255), 1)
#                     cv2.imshow("PTZ Bridge", frame_resized)
#                     if cv2.waitKey(1) & 0xFF == ord('q'):
#                         raise KeyboardInterrupt

#                 # ── FPS ──────────────────────────────────────────────────────
#                 frame_count += 1
#                 now = time.time()
#                 if now - prev_time >= 5.0:
#                     fps = frame_count / (now - prev_time)
#                     lat = (now - t_start) * 1000
#                     print(f"[PERF] {fps:.1f} fps  |  latency {lat:.0f} ms")
#                     frame_count = 0
#                     prev_time   = now

#         except KeyboardInterrupt:
#             print("\n[EXIT] User quit")
#             esp_cmd.home()
#             esp_cmd.close()
#             mjpeg.stop()
#             if args.show and CV2_AVAILABLE:
#                 cv2.destroyAllWindows()
#             sys.exit(0)

#         except (ConnectionResetError, BrokenPipeError, struct.error) as e:
#             print(f"[ENGINE] Stream error: {e}")
#             sock.close()
#             time.sleep(2)


# if __name__ == "__main__":
#     main()


"""
PTZ BRIDGE  —  DEFENDER INTERMEDIATE CONTROLLER
=================================================
Sits BETWEEN the inference engine and the ESP32-CAM PTZ unit.

Architecture:
  ┌──────────────┐   TCP boxes   ┌─────────────┐   UDP angles  ┌──────────────┐
  │ Inference    │ ────────────► │  PTZ BRIDGE │ ────────────► │  ESP32-CAM   │
  │ Engine (Pi/  │               │  (this file)│               │  PTZ Firmware│
  │  WSL)        │               │             │               └──────────────┘
  └──────────────┘               │  • targeting│
        ▲                        │  • Kalman   │
        │  MJPEG stream          │  • angle→   │
  ┌─────┴────────┐               │    servo    │
  │ ESP32 /stream│               └─────────────┘
  └──────────────┘

Run this on your LAPTOP / PC.

Usage:
  python ptz_bridge.py --esp 192.168.1.x  [--wsl | --ip ENGINE_IP]

  --esp     IP of the ESP32-CAM on your LAN  (required)
  --wsl     engine is WSL  (127.0.0.1:8888)
  --ip      custom engine IP
  (default engine = Tailscale Pi at 100.122.74.118)

  --show    open a small preview window (OpenCV)
  --flip    vertically flip preview (not the stream)
"""

import argparse
import socket
import struct
import math
import time
import threading
import urllib.request
import sys
from typing import Optional, Tuple
from dataclasses import dataclass

try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    print("[WARN] OpenCV not found — running headless (no preview)")

# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

parser = argparse.ArgumentParser(description="DEFENDER PTZ Bridge")
parser.add_argument('--esp',  type=str, required=True, help="ESP32-CAM IP (e.g. 192.168.1.42)")
parser.add_argument('--wsl',  action='store_true',     help="Engine = WSL localhost")
parser.add_argument('--ip',   type=str,                help="Engine IP override")
parser.add_argument('--show', action='store_true',     help="Show preview window")
parser.add_argument('--flip', action='store_true',     help="Flip preview vertically")
args = parser.parse_args()

ENGINE_PORT = 8888
ESP_UDP_PORT = 5005
ESP_STREAM_PORT = 80
TARGET_SIZE = 416

if args.ip:
    ENGINE_IP = args.ip
elif args.wsl:
    ENGINE_IP = '127.0.0.1'
else:
    ENGINE_IP = '100.122.74.118'   # Tailscale Pi

print(f"[CONFIG] Engine    : {ENGINE_IP}:{ENGINE_PORT}")
print(f"[CONFIG] ESP32-CAM : {args.esp}  (stream + UDP:{ESP_UDP_PORT})")

# ═══════════════════════════════════════════════════════════════════════════════
# PAN-TILT CONFIG
# ═══════════════════════════════════════════════════════════════════════════════

# Servo home positions (degrees) — must match ESP32 firmware PAN_HOME / TILT_HOME
PAN_HOME   = 90
TILT_HOME  = 90

# Servo travel limits
PAN_MIN, PAN_MAX   = 20, 160
TILT_MIN, TILT_MAX = 40, 140

# Camera FOV — must match what the engine / targeting engine uses
HFOV_DEG = 62.2
VFOV_DEG = 48.8

# Sensitivity scale: 1.0 = full angular correction per frame
# Lower = smoother/slower tracking; higher = snappier
PAN_GAIN  = 0.35
TILT_GAIN = 0.35

# Dead-zone: angles smaller than this (deg) are ignored (prevents jitter)
DEADZONE_DEG = 0.8

# Lock-on / detection thresholds
LOCK_CONF_THRESHOLD = 0.45
LOCK_STABLE_FRAMES  = 8
LOCK_CENTER_TOL_PX  = 25
MAX_LOST_MS         = 600

# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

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

CLASS_NAMES = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}

# ═══════════════════════════════════════════════════════════════════════════════
# KALMAN TRACKER
# ═══════════════════════════════════════════════════════════════════════════════

class KalmanTracker:
    def __init__(self):
        if not CV2_AVAILABLE:
            self._cx = self._cy = None
            return
        self.kf = cv2.KalmanFilter(4, 2)
        self.kf.measurementMatrix   = np.array([[1,0,0,0],[0,1,0,0]], np.float32)
        self.kf.transitionMatrix    = np.array([[1,0,1,0],[0,1,0,1],
                                                [0,0,1,0],[0,0,0,1]], np.float32)
        self.kf.processNoiseCov     = np.eye(4, dtype=np.float32) * 0.03
        self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * 1.0
        self.initialized = False

    def update(self, cx: float, cy: float) -> Tuple[float, float]:
        if not CV2_AVAILABLE:
            return cx, cy
        if not self.initialized:
            self.kf.statePre = np.array([cx, cy, 0, 0], np.float32).reshape(4,1)
            self.initialized = True
        self.kf.correct(np.array([[np.float32(cx)],[np.float32(cy)]]))
        pred = self.kf.predict()
        return float(pred[0]), float(pred[1])

    def reset(self):
        if CV2_AVAILABLE:
            self.initialized = False

# ═══════════════════════════════════════════════════════════════════════════════
# ANGLE → SERVO CONVERTER
# ═══════════════════════════════════════════════════════════════════════════════

H_RAD_PER_PX = math.radians(HFOV_DEG) / TARGET_SIZE
V_RAD_PER_PX = math.radians(VFOV_DEG) / TARGET_SIZE
CX_FRAME = TARGET_SIZE // 2
CY_FRAME = TARGET_SIZE // 2

def pixel_error_to_angle(px: float, py: float) -> Tuple[float, float]:
    """
    Given the pixel coordinates of the target centre,
    returns (h_error_deg, v_error_deg) — angular offset from frame centre.
    Positive h = target is to the RIGHT  → pan CW (increase angle)
    Positive v = target is BELOW centre  → tilt down (decrease angle)
    """
    h_deg = math.degrees(math.atan((px - CX_FRAME) * H_RAD_PER_PX))
    v_deg = math.degrees(math.atan((py - CY_FRAME) * V_RAD_PER_PX))
    return h_deg, v_deg


class ServoController:
    """Converts angular errors into absolute servo positions."""
    def __init__(self):
        self.pan_abs  = float(PAN_HOME)
        self.tilt_abs = float(TILT_HOME)

    def update(self, h_error_deg: float, v_error_deg: float) -> Tuple[int, int]:
        """
        Apply proportional gain + dead-zone, return clamped servo positions.
        Pan  : positive error → target right  → pan angle increases
        Tilt : positive error → target down   → tilt angle decreases
               (servo geometry: increasing tilt angle = cam looks up on most brackets)
        """
        if abs(h_error_deg) > DEADZONE_DEG:
            self.pan_abs  += h_error_deg * PAN_GAIN
        if abs(v_error_deg) > DEADZONE_DEG:
            self.tilt_abs -= v_error_deg * TILT_GAIN   # invert for typical bracket

        self.pan_abs  = max(PAN_MIN,  min(PAN_MAX,  self.pan_abs))
        self.tilt_abs = max(TILT_MIN, min(TILT_MAX, self.tilt_abs))

        return int(round(self.pan_abs)), int(round(self.tilt_abs))

    def home(self):
        self.pan_abs  = float(PAN_HOME)
        self.tilt_abs = float(TILT_HOME)

# ═══════════════════════════════════════════════════════════════════════════════
# TARGETING STATE (lock-on logic — mirrors defender_client but no GUI)
# ═══════════════════════════════════════════════════════════════════════════════

class TargetingEngine:
    def __init__(self):
        self.kalman      = KalmanTracker()
        self.stable_count = 0
        self.locked       = False
        self._has_target  = False
        self._last_kcx    = CX_FRAME
        self._last_kcy    = CY_FRAME
        self._last_seen   = 0.0

    def process(self, dets):
        """Returns (kcx, kcy, locked) or None if no valid target."""
        candidates = [d for d in dets if d.prob >= LOCK_CONF_THRESHOLD]
        if not candidates:
            if self._has_target and (time.time()*1000 - self._last_seen) > MAX_LOST_MS:
                self._has_target = False
                self.kalman.reset()
                self.stable_count = 0
                self.locked = False
            return None

        best = max(candidates, key=lambda d: (d.prob, d.area))
        kcx, kcy = self.kalman.update(best.cx, best.cy)

        if not self._has_target:
            self._has_target = True
            self.stable_count = 0
            self.locked = False
        else:
            drift = math.hypot(kcx - self._last_kcx, kcy - self._last_kcy)
            if drift < LOCK_CENTER_TOL_PX:
                self.stable_count = min(self.stable_count + 1, LOCK_STABLE_FRAMES * 2)
            else:
                self.stable_count = max(0, self.stable_count - 2)
            self.locked = self.stable_count >= LOCK_STABLE_FRAMES

        self._last_kcx  = kcx
        self._last_kcy  = kcy
        self._last_seen = time.time() * 1000
        return kcx, kcy, self.locked, best

# ═══════════════════════════════════════════════════════════════════════════════
# ESP32 UDP SENDER
# ═══════════════════════════════════════════════════════════════════════════════

class ESP32Commander:
    """Sends 8-byte UDP packets [float pan][float tilt] to the ESP32."""
    def __init__(self, esp_ip: str, port: int = ESP_UDP_PORT):
        self.esp_ip = esp_ip
        self.port   = port
        self.sock   = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, pan_deg: int, tilt_deg: int):
        pkt = struct.pack('<ff', float(pan_deg), float(tilt_deg))
        try:
            self.sock.sendto(pkt, (self.esp_ip, self.port))
        except Exception as e:
            print(f"[UDP] Send error: {e}")

    def home(self):
        self.send(PAN_HOME, TILT_HOME)

    def close(self):
        self.sock.close()

# ═══════════════════════════════════════════════════════════════════════════════
# MJPEG STREAM READER (pulls from ESP32 /stream endpoint)
# ═══════════════════════════════════════════════════════════════════════════════

class MJPEGReader:
    """
    Reads MJPEG stream from ESP32 in a background thread.
    Exposes latest_frame (BGR numpy array) and latest_jpeg (raw bytes).
    """
    def __init__(self, url: str):
        self.url          = url
        self.latest_frame: Optional[bytes] = None   # raw JPEG bytes
        self._lock        = threading.Lock()
        self._running     = False
        self._thread      = None

    def start(self):
        self._running = True
        self._thread  = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def get_frame(self) -> Optional[bytes]:
        with self._lock:
            return self.latest_frame

    def _read_loop(self):
        while self._running:
            try:
                print(f"[MJPEG] Connecting to {self.url}")
                req = urllib.request.urlopen(self.url, timeout=10)
                boundary = None
                buf = b''

                while self._running:
                    chunk = req.read(4096)
                    if not chunk:
                        break
                    buf += chunk

                    # Detect JPEG frames by SOI/EOI markers
                    start = buf.find(b'\xff\xd8')
                    end   = buf.find(b'\xff\xd9')
                    if start != -1 and end != -1 and end > start:
                        jpeg = buf[start:end+2]
                        with self._lock:
                            self.latest_frame = jpeg
                        buf = buf[end+2:]

            except Exception as e:
                print(f"[MJPEG] Error: {e} — retrying in 3s")
                time.sleep(3)

    def stop(self):
        self._running = False

# ═══════════════════════════════════════════════════════════════════════════════
# ENGINE TCP PROTOCOL HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def recvall(sock: socket.socket, n: int) -> Optional[bytes]:
    data = bytearray()
    while len(data) < n:
        pkt = sock.recv(n - len(data))
        if not pkt:
            return None
        data.extend(pkt)
    return bytes(data)


def connect_engine() -> socket.socket:
    while True:
        try:
            print(f"[ENGINE] Connecting to {ENGINE_IP}:{ENGINE_PORT}...")
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(5.0)
            s.connect((ENGINE_IP, ENGINE_PORT))
            s.settimeout(None)
            print("[ENGINE] Connected!")
            return s
        except Exception as e:
            print(f"[ENGINE] Failed ({e}) — retrying in 3s")
            time.sleep(3)

# ═══════════════════════════════════════════════════════════════════════════════
# MAIN LOOP
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    stream_url = f"http://{args.esp}/stream"
    print(f"[INFO] Stream URL  : {stream_url}")
    print(f"[INFO] Engine      : {ENGINE_IP}:{ENGINE_PORT}")
    print(f"[INFO] ESP UDP     : {args.esp}:{ESP_UDP_PORT}")
    print("[INFO] Press Ctrl+C to quit\n")

    # Start MJPEG reader
    mjpeg = MJPEGReader(stream_url)
    mjpeg.start()

    # Give stream a moment to buffer
    print("[INFO] Waiting for first frame...")
    for _ in range(30):
        if mjpeg.get_frame():
            break
        time.sleep(0.2)
    if not mjpeg.get_frame():
        print("[WARN] No frame yet — continuing anyway")

    esp_cmd   = ESP32Commander(args.esp)
    targeting = TargetingEngine()
    servo_ctl = ServoController()
    esp_cmd.home()

    prev_time = time.time()
    frame_count = 0

    while True:   # reconnect loop
        sock = connect_engine()

        try:
            while True:
                # ── Grab latest JPEG from ESP32 stream ──────────────────────
                raw_jpeg = mjpeg.get_frame()
                if raw_jpeg is None:
                    time.sleep(0.01)
                    continue

                t_start = time.time()

                # ── Decode + resize to TARGET_SIZE ──────────────────────────
                if CV2_AVAILABLE:
                    np_arr = np.frombuffer(raw_jpeg, dtype=np.uint8)
                    frame  = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                    if frame is None:
                        continue
                    frame_resized = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
                    if args.flip:
                        frame_resized = cv2.flip(frame_resized, 0)
                    _, enc = cv2.imencode('.jpg', frame_resized,
                                          [cv2.IMWRITE_JPEG_QUALITY, 80])
                    send_bytes = enc.tobytes()
                else:
                    # Headless: send raw JPEG as-is
                    send_bytes = raw_jpeg

                # ── Send to engine ───────────────────────────────────────────
                sock.sendall(struct.pack("<I", len(send_bytes)) + send_bytes)

                # ── Receive detection count ──────────────────────────────────
                count_raw = recvall(sock, 4)
                if not count_raw:
                    print("[ENGINE] Disconnected")
                    break
                obj_count = struct.unpack("<i", count_raw)[0]

                if obj_count < 0 or obj_count > 1000:
                    print(f"[ENGINE] Bad count {obj_count}, skipping")
                    continue

                # ── Receive bounding boxes ───────────────────────────────────
                dets = []
                if obj_count > 0:
                    box_data = recvall(sock, obj_count * 24)
                    if not box_data:
                        break
                    for i in range(obj_count):
                        chunk = box_data[i*24:(i+1)*24]
                        x, y, w, h, label, prob = struct.unpack("<ffffif", chunk)
                        dets.append(Detection(x, y, w, h, label, prob))

                # ── Run targeting ────────────────────────────────────────────
                result = targeting.process(dets)

                if result is not None:
                    kcx, kcy, locked, best_det = result

                    # Angular error from frame centre
                    h_err, v_err = pixel_error_to_angle(kcx, kcy)

                    # Convert to absolute servo positions
                    pan_abs, tilt_abs = servo_ctl.update(h_err, v_err)

                    # Send to ESP32 over UDP
                    esp_cmd.send(pan_abs, tilt_abs)

                    # Console output
                    lock_str = "LOCKED" if locked else "tracking"
                    label_str = CLASS_NAMES.get(best_det.label, '?')
                    print(f"[{lock_str:8s}] {label_str:8s} | "
                          f"err=({h_err:+5.1f}°, {v_err:+5.1f}°) | "
                          f"servo=({pan_abs:3d}°, {tilt_abs:3d}°) | "
                          f"conf={best_det.prob:.0%}")
                else:
                    # No target — slowly return to home
                    servo_ctl.pan_abs  += (PAN_HOME  - servo_ctl.pan_abs)  * 0.05
                    servo_ctl.tilt_abs += (TILT_HOME - servo_ctl.tilt_abs) * 0.05
                    pan_h = int(round(servo_ctl.pan_abs))
                    tilt_h = int(round(servo_ctl.tilt_abs))
                    esp_cmd.send(pan_h, tilt_h)

                # ── Preview window (optional — only if --show passed) ────────
                if args.show and CV2_AVAILABLE:
                    display = frame_resized.copy()

                    # ── All raw detections (dim boxes) ───────────────────────
                    BOX_COLORS = [(255,255,0),(0,69,255),(0,215,255),(0,255,0)]
                    for d in dets:
                        col_d = BOX_COLORS[d.label % len(BOX_COLORS)]
                        cv2.rectangle(display,
                                      (int(d.x), int(d.y)),
                                      (int(d.x+d.w), int(d.y+d.h)),
                                      col_d, 1)
                        cv2.putText(display,
                                    f"{CLASS_NAMES.get(d.label,'?')} {d.prob:.0%}",
                                    (int(d.x), int(d.y) - 4),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.36, col_d, 1)

                    # ── Crosshair (always visible) ───────────────────────────
                    ch_col = (180, 180, 180)
                    cv2.line(display, (CX_FRAME-22, CY_FRAME),
                             (CX_FRAME+22, CY_FRAME), ch_col, 1)
                    cv2.line(display, (CX_FRAME, CY_FRAME-22),
                             (CX_FRAME, CY_FRAME+22), ch_col, 1)
                    cv2.circle(display, (CX_FRAME, CY_FRAME), 3, ch_col, 1)

                    # ── Active target overlay ────────────────────────────────
                    if result is not None:
                        kcx, kcy, locked, best_det = result
                        t_col = (0, 0, 255) if locked else (0, 255, 80)
                        thk   = 3 if locked else 2

                        d = best_det
                        bx, by = int(d.x), int(d.y)
                        bw2, bh2 = int(d.w), int(d.h)

                        # Bounding box
                        cv2.rectangle(display, (bx, by),
                                      (bx+bw2, by+bh2), t_col, thk)

                        # Corner brackets
                        brk = 14
                        for (rx, ry) in [(bx,by),(bx+bw2,by),
                                         (bx,by+bh2),(bx+bw2,by+bh2)]:
                            dx2 = brk if rx == bx else -brk
                            dy2 = brk if ry == by else -brk
                            cv2.line(display,(rx,ry),(rx+dx2,ry), t_col, 2)
                            cv2.line(display,(rx,ry),(rx,ry+dy2), t_col, 2)

                        # Kalman centre dot + line from crosshair
                        kcxi, kcyi = int(kcx), int(kcy)
                        cv2.circle(display, (kcxi, kcyi), 6, t_col, -1)
                        cv2.line(display, (CX_FRAME, CY_FRAME),
                                 (kcxi, kcyi), (80,80,80), 1, cv2.LINE_AA)

                        # Telemetry panel below bounding box
                        lock_str = ">>> LOCKED <<<" if locked \
                                   else f"ACQ {targeting.stable_count}/{LOCK_STABLE_FRAMES}"
                        h_err_d, v_err_d = pixel_error_to_angle(kcx, kcy)
                        lines = [
                            f"{CLASS_NAMES.get(best_det.label,'?')}  {best_det.prob:.0%}",
                            f"H err : {h_err_d:+.1f} deg",
                            f"V err : {v_err_d:+.1f} deg",
                            f"Pan   : {int(servo_ctl.pan_abs):3d} deg",
                            f"Tilt  : {int(servo_ctl.tilt_abs):3d} deg",
                            lock_str,
                        ]
                        ty = by + bh2 + 16
                        for ln in lines:
                            cv2.putText(display, ln, (bx, ty),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, t_col, 1)
                            ty += 15

                    # ── Top-left status panel (always) ───────────────────────
                    now_fps = time.time()
                    fps_now = 1.0 / max(now_fps - t_start, 1e-6)
                    lat_now = (now_fps - t_start) * 1000

                    status_str = "NO TARGET"
                    s_col = (100, 100, 100)
                    if result is not None:
                        _, _, locked2, _ = result
                        status_str = "LOCKED" if locked2 else "TRACKING"
                        s_col = (0, 0, 255) if locked2 else (0, 255, 80)

                    cv2.rectangle(display, (0, 0), (200, 72), (0, 0, 0), -1)
                    cv2.putText(display, f"FPS : {fps_now:.1f}",
                                (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,255), 1)
                    cv2.putText(display, f"LAT : {lat_now:.0f} ms",
                                (8, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200,200,200), 1)
                    cv2.putText(display, f"ENGINE: {ENGINE_IP}",
                                (8, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (120,120,120), 1)
                    cv2.putText(display, status_str,
                                (8, 66), cv2.FONT_HERSHEY_SIMPLEX, 0.5, s_col, 1)

                    cv2.imshow("DEFENDER PTZ", display)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        raise KeyboardInterrupt

                # ── FPS ──────────────────────────────────────────────────────
                frame_count += 1
                now = time.time()
                if now - prev_time >= 5.0:
                    fps = frame_count / (now - prev_time)
                    lat = (now - t_start) * 1000
                    print(f"[PERF] {fps:.1f} fps  |  latency {lat:.0f} ms")
                    frame_count = 0
                    prev_time   = now

        except KeyboardInterrupt:
            print("\n[EXIT] User quit")
            esp_cmd.home()
            esp_cmd.close()
            mjpeg.stop()
            if args.show and CV2_AVAILABLE:
                cv2.destroyAllWindows()
            sys.exit(0)

        except (ConnectionResetError, BrokenPipeError, struct.error) as e:
            print(f"[ENGINE] Stream error: {e}")
            sock.close()
            time.sleep(2)


if __name__ == "__main__":
    main()