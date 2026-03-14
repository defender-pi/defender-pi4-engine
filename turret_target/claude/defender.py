

# """
# DEFENDER BRIDGE  —  UNIFIED LAPTOP CONTROLLER  v3
# ===================================================
# Runs entirely on your LAPTOP / PC.

# Physical setup
# --------------
#   Laptop webcam  : fixed in laptop lid, never moves, captures video
#   Servo bracket  : same desk, ~10-30 cm to the RIGHT of webcam
#                    carries an LED spotlight (SG90 pan + tilt)
#   ESP32 dev module: receives servo angles over Serial (USB) or WiFi UDP
#   Pi 4           : on LAN / Tailscale, runs YOLO inference

# Communication modes
# -------------------
#   DEFAULT  →  Serial over USB  (--port COM6)
#   WIFI     →  UDP over WiFi    (--esp 192.168.x.x)

#   Serial mode is the default for bench testing — no WiFi needed.
#   Swap to WiFi mode for field use by passing --esp instead of --port.

# Data flow
# ---------
#   webcam → resize 416×416 → TCP → Pi inference engine
#                                  ← bounding boxes (animal classes only)
#   boxes → Kalman → parallax-corrected angle → smooth-step → ESP32
#   boxes → HUD draw → cv2.imshow on laptop

# Pi side code is NOT touched.

# Usage
# -----
#   # Serial mode (default, bench test)
#   python defender_bridge.py --port COM6

#   # WiFi UDP mode
#   python defender_bridge.py --esp 192.168.x.x

#   # WiFi + specific Pi IP
#   python defender_bridge.py --esp 192.168.x.x --ip 100.x.x.x

#   # WiFi + Pi on WSL
#   python defender_bridge.py --esp 192.168.x.x --wsl

#   # Other options (work in both modes)
#   python defender_bridge.py --port COM6 --cam 1
#   python defender_bridge.py --port COM6 --noshow
#   python defender_bridge.py --port COM6 --flip

# Dependencies
# ------------
#   pip install opencv-python numpy pyserial
# """

# import argparse
# import socket
# import struct
# import math
# import time
# import threading
# import sys
# from typing import Optional, Tuple, List
# from dataclasses import dataclass

# import cv2
# import numpy as np

# # ═══════════════════════════════════════════════════════════════════════════════
# # CLI
# # ═══════════════════════════════════════════════════════════════════════════════

# parser = argparse.ArgumentParser(description="DEFENDER Unified Bridge v3")

# # ── Communication mode (mutually exclusive) ───────────────────────────────────
# mode_grp = parser.add_mutually_exclusive_group()
# mode_grp.add_argument('--port', type=str, default='COM6',
#                        help="Serial port for USB mode (default COM6) [DEFAULT MODE]")
# mode_grp.add_argument('--esp',  type=str,
#                        help="ESP32 IP address for WiFi UDP mode")

# # ── Pi engine ─────────────────────────────────────────────────────────────────
# parser.add_argument('--wsl',    action='store_true', help="Pi engine on WSL localhost")
# parser.add_argument('--ip',     type=str,            help="Pi engine IP override")

# # ── Camera / display ──────────────────────────────────────────────────────────
# parser.add_argument('--cam',    type=int, default=0, help="Webcam index (default 0)")
# parser.add_argument('--noshow', action='store_true', help="Disable HUD window")
# parser.add_argument('--flip',   action='store_true', help="Flip webcam vertically")

# # ── Serial options ────────────────────────────────────────────────────────────
# parser.add_argument('--baud',   type=int, default=115200, help="Serial baud rate (default 115200)")

# args = parser.parse_args()

# # Determine mode
# WIFI_MODE   = args.esp is not None
# SERIAL_MODE = not WIFI_MODE

# # Pi engine IP
# ENGINE_PORT = 8888
# if args.ip:
#     ENGINE_IP = args.ip
# elif args.wsl:
#     ENGINE_IP = '127.0.0.1'
# else:
#     ENGINE_IP = '100.122.74.118'

# UDP_SERVO_PORT = 5005
# UDP_BEEP_PORT  = 5006

# print(f"[CONFIG] Mode       : {'WiFi UDP' if WIFI_MODE else 'Serial USB'}")
# if WIFI_MODE:
#     print(f"[CONFIG] ESP32      : {args.esp}  servo:{UDP_SERVO_PORT}  beep:{UDP_BEEP_PORT}")
# else:
#     print(f"[CONFIG] Serial     : {args.port}  baud:{args.baud}")
# print(f"[CONFIG] Engine     : {ENGINE_IP}:{ENGINE_PORT}")
# print(f"[CONFIG] Webcam idx : {args.cam}")


# # ═══════════════════════════════════════════════════════════════════════════════
# # ╔═════════════════════════════════════════════════════════════════════════════╗
# # ║  ALL TUNABLE PARAMETERS                                                    ║
# # ╚═════════════════════════════════════════════════════════════════════════════╝
# # ═══════════════════════════════════════════════════════════════════════════════

# TARGET_SIZE = 416

# # ── Webcam FOV ────────────────────────────────────────────────────────────────
# HFOV_DEG = 62.2
# VFOV_DEG = 48.8

# # ── Parallax baseline (metres) — MEASURE WITH RULER ──────────────────────────
# B_H = 0.20   # horizontal: positive = bracket RIGHT of webcam
# B_V = 0.00   # vertical:   positive = bracket BELOW webcam

# # ── Servo limits ─────────────────────────────────────────────────────────────
# PAN_HOME,  TILT_HOME  = 90.0, 90.0
# PAN_MIN,   PAN_MAX    = 20.0, 160.0
# TILT_MIN,  TILT_MAX   = 40.0, 140.0

# # ── Tracking gain ─────────────────────────────────────────────────────────────
# PAN_GAIN  = 0.35
# TILT_GAIN = 0.35

# # ── Dead-zone (degrees) ───────────────────────────────────────────────────────
# DEADZONE_DEG = 1.0

# # ── Smooth-step streaming ─────────────────────────────────────────────────────
# #   Bridge walks current→target at SERVO_STEP_DEG per tick at SERVO_STEP_HZ.
# #   Serial mode: angles sent as 9-byte binary packet (same as ESP32 test firmware)
# #   WiFi mode:   angles sent as 8-byte UDP float pair
# SERVO_STEP_DEG = 2.5
# SERVO_STEP_HZ  = 40

# # ── Home-return speed when no target ─────────────────────────────────────────
# HOME_RETURN_ALPHA = 0.03

# # ── Lock-on logic ─────────────────────────────────────────────────────────────
# LOCK_CONF_THRESHOLD = 0.45
# LOCK_STABLE_FRAMES  = 8
# LOCK_CENTER_TOL_PX  = 25
# MAX_LOST_MS         = 600

# # ── LED / beep ────────────────────────────────────────────────────────────────
# BEEP_ON_LOCK   = True
# BEEP_REPEAT_S  = 8.0
# LED_ALWAYS_ON  = True

# # ── Distance estimation ───────────────────────────────────────────────────────
# FOCAL_LENGTH_PX = 600.0
# REAL_WIDTHS_M = {0: 2.5, 1: 3.0, 2: 1.8, 3: 1.4}

# CLASS_NAMES = {0: "Buffalo", 1: "Elephant", 2: "Rhino", 3: "Zebra"}
# BOX_COLORS  = [(255,255,0), (0,69,255), (0,215,255), (0,255,0)]

# # ── Kalman noise ──────────────────────────────────────────────────────────────
# PROCESS_NOISE     = 0.03
# MEASUREMENT_NOISE = 1.0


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


# # ═══════════════════════════════════════════════════════════════════════════════
# # KALMAN TRACKER
# # ═══════════════════════════════════════════════════════════════════════════════

# class KalmanTracker:
#     def __init__(self):
#         self.kf = cv2.KalmanFilter(4, 2)
#         self.kf.measurementMatrix   = np.array([[1,0,0,0],[0,1,0,0]], np.float32)
#         self.kf.transitionMatrix    = np.array([[1,0,1,0],[0,1,0,1],
#                                                 [0,0,1,0],[0,0,0,1]], np.float32)
#         self.kf.processNoiseCov     = np.eye(4, dtype=np.float32) * PROCESS_NOISE
#         self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * MEASUREMENT_NOISE
#         self.initialized            = False

#     def update(self, cx: float, cy: float) -> Tuple[float, float]:
#         if not self.initialized:
#             self.kf.statePre = np.array([cx, cy, 0, 0], np.float32).reshape(4, 1)
#             self.initialized = True
#         self.kf.correct(np.array([[np.float32(cx)], [np.float32(cy)]]))
#         pred = self.kf.predict()
#         return float(pred[0]), float(pred[1])

#     def reset(self):
#         self.initialized = False


# # ═══════════════════════════════════════════════════════════════════════════════
# # ANGLE CALCULATION  (parallax-corrected)
# # ═══════════════════════════════════════════════════════════════════════════════

# _H_RAD_PER_PX = math.radians(HFOV_DEG) / TARGET_SIZE
# _V_RAD_PER_PX = math.radians(VFOV_DEG) / TARGET_SIZE
# CX_FRAME = TARGET_SIZE / 2.0
# CY_FRAME = TARGET_SIZE / 2.0


# def estimate_distance(det: Detection) -> float:
#     real_w = REAL_WIDTHS_M.get(det.label, 2.0)
#     if det.w < 2:
#         return 3.0
#     return round(max(0.3, min(50.0, (real_w * FOCAL_LENGTH_PX) / det.w)), 2)


# def camera_to_bracket_angles(px: float, py: float,
#                               dist_m: float) -> Tuple[float, float]:
#     theta_h = math.atan((px - CX_FRAME) * _H_RAD_PER_PX)
#     theta_v = math.atan((py - CY_FRAME) * _V_RAD_PER_PX)
#     X = dist_m * math.tan(theta_h)
#     Y = dist_m * math.tan(theta_v)
#     X_b = X - B_H
#     Y_b = Y - B_V
#     return (round(math.degrees(math.atan2(X_b, dist_m)), 3),
#             round(math.degrees(math.atan2(Y_b, dist_m)), 3))


# def camera_raw_angles(px: float, py: float) -> Tuple[float, float]:
#     h = math.degrees(math.atan((px - CX_FRAME) * _H_RAD_PER_PX))
#     v = math.degrees(math.atan((py - CY_FRAME) * _V_RAD_PER_PX))
#     return round(h, 2), round(v, 2)


# # ═══════════════════════════════════════════════════════════════════════════════
# # SERVO CONTROLLER  (smooth-step, thread-safe)
# # ═══════════════════════════════════════════════════════════════════════════════

# class ServoController:
#     def __init__(self):
#         self._target_pan   = PAN_HOME
#         self._target_tilt  = TILT_HOME
#         self._current_pan  = PAN_HOME
#         self._current_tilt = TILT_HOME
#         self._lock = threading.Lock()

#     def set_target(self, pan: float, tilt: float):
#         with self._lock:
#             self._target_pan  = max(PAN_MIN,  min(PAN_MAX,  pan))
#             self._target_tilt = max(TILT_MIN, min(TILT_MAX, tilt))

#     def home(self):
#         self.set_target(PAN_HOME, TILT_HOME)

#     @staticmethod
#     def _step_val(cur: float, tgt: float) -> float:
#         diff = tgt - cur
#         if abs(diff) <= SERVO_STEP_DEG:
#             return tgt
#         return cur + math.copysign(SERVO_STEP_DEG, diff)

#     def step(self) -> Tuple[float, float]:
#         with self._lock:
#             tp, tt = self._target_pan, self._target_tilt
#             cp, ct = self._current_pan, self._current_tilt
#         np_ = self._step_val(cp, tp)
#         nt  = self._step_val(ct, tt)
#         with self._lock:
#             self._current_pan  = np_
#             self._current_tilt = nt
#         return np_, nt

#     def get_target(self) -> Tuple[float, float]:
#         with self._lock:
#             return self._target_pan, self._target_tilt

#     def get_current(self) -> Tuple[float, float]:
#         with self._lock:
#             return self._current_pan, self._current_tilt


# # ═══════════════════════════════════════════════════════════════════════════════
# # TARGETING ENGINE
# # ═══════════════════════════════════════════════════════════════════════════════

# class TargetingEngine:
#     def __init__(self, servo: ServoController):
#         self.servo        = servo
#         self.kalman       = KalmanTracker()
#         self.stable_count = 0
#         self.locked       = False
#         self._has_target  = False
#         self._last_kcx    = CX_FRAME
#         self._last_kcy    = CY_FRAME
#         self._last_seen   = 0.0
#         self.det          = None
#         self.kcx          = CX_FRAME
#         self.kcy          = CY_FRAME
#         self.dist_m       = 0.0
#         self.pan_err      = 0.0
#         self.tilt_err     = 0.0
#         self._pan_abs     = PAN_HOME
#         self._tilt_abs    = TILT_HOME

#     def process(self, dets: List[Detection]) -> bool:
#         candidates = [d for d in dets if d.prob >= LOCK_CONF_THRESHOLD]

#         if not candidates:
#             if self._has_target:
#                 if (time.time() - self._last_seen) * 1000 > MAX_LOST_MS:
#                     self._has_target  = False
#                     self.kalman.reset()
#                     self.stable_count = 0
#                     self.locked       = False
#                     self.det          = None
#             self._pan_abs  += (PAN_HOME - self._pan_abs)  * HOME_RETURN_ALPHA
#             self._tilt_abs += (TILT_HOME - self._tilt_abs) * HOME_RETURN_ALPHA
#             self.servo.set_target(self._pan_abs, self._tilt_abs)
#             return False

#         best = max(candidates, key=lambda d: (d.prob, d.area))
#         kcx, kcy = self.kalman.update(best.cx, best.cy)
#         dist = estimate_distance(best)
#         pan_err, tilt_err = camera_to_bracket_angles(kcx, kcy, dist)

#         now = time.time()
#         if not self._has_target:
#             self._has_target  = True
#             self.stable_count = 0
#             self.locked       = False
#         else:
#             drift = math.hypot(kcx - self._last_kcx, kcy - self._last_kcy)
#             if drift < LOCK_CENTER_TOL_PX:
#                 self.stable_count = min(self.stable_count + 1, LOCK_STABLE_FRAMES * 2)
#             else:
#                 self.stable_count = max(0, self.stable_count - 2)
#             self.locked = (self.stable_count >= LOCK_STABLE_FRAMES)

#         if abs(pan_err) > DEADZONE_DEG:
#             self._pan_abs += pan_err * PAN_GAIN
#         if abs(tilt_err) > DEADZONE_DEG:
#             self._tilt_abs -= tilt_err * TILT_GAIN

#         self._pan_abs  = max(PAN_MIN,  min(PAN_MAX,  self._pan_abs))
#         self._tilt_abs = max(TILT_MIN, min(TILT_MAX, self._tilt_abs))
#         self.servo.set_target(self._pan_abs, self._tilt_abs)

#         self.det         = best
#         self.kcx         = kcx
#         self.kcy         = kcy
#         self.dist_m      = dist
#         self.pan_err     = pan_err
#         self.tilt_err    = tilt_err
#         self._last_kcx   = kcx
#         self._last_kcy   = kcy
#         self._last_seen  = now
#         return True


# # ═══════════════════════════════════════════════════════════════════════════════
# # ESP32 COMMANDER  — Serial or UDP depending on mode
# # ═══════════════════════════════════════════════════════════════════════════════

# class ESP32Commander:
#     """
#     Unified commander — same interface regardless of transport.

#     Serial mode  (SERIAL_MODE=True):
#       Servo packet : 9 bytes  [float32 pan][float32 tilt][uint8 beep]  little-endian
#       LED / beep embedded in the same packet via the beep byte.
#       No separate LED command needed — beep byte acts as combined trigger.

#     WiFi UDP mode (WIFI_MODE=True):
#       Servo packet : 8 bytes  [float32 pan][float32 tilt]  little-endian  port 5005
#       Beep  packet : 1 byte   0x01                                         port 5006
#       LED   packet : 2 bytes  0x02 0x01=on / 0x00=off                     port 5006
#     """

#     def __init__(self):
#         self._beep_pending = False   # for serial mode: set alongside next angle send

#         if SERIAL_MODE:
#             import serial as _serial
#             self._ser = _serial.Serial(args.port, args.baud, timeout=0.05)
#             time.sleep(1.5)
#             self._ser.read_all()   # flush boot messages
#             print(f"[SERIAL] {args.port} opened at {args.baud} baud")
#         else:
#             self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
#             print(f"[UDP] socket ready → {args.esp}")

#     def send_angles(self, pan: float, tilt: float):
#         if SERIAL_MODE:
#             beep = 1 if self._beep_pending else 0
#             self._beep_pending = False
#             try:
#                 self._ser.write(struct.pack('<ffB', float(pan), float(tilt), beep))
#             except Exception as e:
#                 print(f"[SERIAL] write error: {e}")
#         else:
#             try:
#                 self._sock.sendto(struct.pack('<ff', float(pan), float(tilt)),
#                                   (args.esp, UDP_SERVO_PORT))
#             except OSError as e:
#                 print(f"[UDP-SERVO] {e}")

#     def send_beep(self):
#         if SERIAL_MODE:
#             # In serial mode beep is carried in the next angle packet
#             self._beep_pending = True
#         else:
#             try:
#                 self._sock.sendto(b'\x01', (args.esp, UDP_BEEP_PORT))
#             except OSError as e:
#                 print(f"[UDP-BEEP] {e}")

#     def send_led(self, on: bool):
#         if SERIAL_MODE:
#             pass   # serial ESP32 firmware controls LED separately via GPIO
#         else:
#             try:
#                 self._sock.sendto(b'\x02\x01' if on else b'\x02\x00',
#                                   (args.esp, UDP_BEEP_PORT))
#             except OSError as e:
#                 print(f"[UDP-LED] {e}")

#     def close(self):
#         if SERIAL_MODE:
#             try:
#                 self._ser.close()
#             except Exception:
#                 pass
#         else:
#             try:
#                 self._sock.close()
#             except Exception:
#                 pass


# # ═══════════════════════════════════════════════════════════════════════════════
# # SERVO STREAM THREAD
# # ═══════════════════════════════════════════════════════════════════════════════

# def servo_stream_loop(servo: ServoController,
#                       cmd: ESP32Commander,
#                       stop_evt: threading.Event):
#     """
#     Runs at SERVO_STEP_HZ independent of inference FPS.
#     Steps current → target, sends to ESP32 via whichever transport is active.
#     """
#     interval = 1.0 / SERVO_STEP_HZ
#     while not stop_evt.is_set():
#         t0 = time.perf_counter()
#         pan, tilt = servo.step()
#         cmd.send_angles(pan, tilt)
#         rem = interval - (time.perf_counter() - t0)
#         if rem > 0:
#             time.sleep(rem)


# # ═══════════════════════════════════════════════════════════════════════════════
# # HUD DRAW
# # ═══════════════════════════════════════════════════════════════════════════════

# LOCK_COL  = (0, 0, 255)
# TRACK_COL = (0, 255, 80)
# _CXi = int(CX_FRAME)
# _CYi = int(CY_FRAME)


# def draw_hud(frame: np.ndarray,
#              dets: List[Detection],
#              eng: TargetingEngine,
#              servo: ServoController,
#              fps: float,
#              lat_ms: float):

#     for d in dets:
#         col = BOX_COLORS[d.label % len(BOX_COLORS)]
#         cv2.rectangle(frame,
#                       (int(d.x), int(d.y)),
#                       (int(d.x + d.w), int(d.y + d.h)), col, 1)
#         cv2.putText(frame,
#                     f"{CLASS_NAMES.get(d.label, '?')} {d.prob:.0%}",
#                     (int(d.x), max(4, int(d.y) - 4)),
#                     cv2.FONT_HERSHEY_SIMPLEX, 0.36, col, 1)

#     cv2.line(frame, (_CXi - 22, _CYi), (_CXi + 22, _CYi), (160, 160, 160), 1)
#     cv2.line(frame, (_CXi, _CYi - 22), (_CXi, _CYi + 22), (160, 160, 160), 1)
#     cv2.circle(frame, (_CXi, _CYi), 3, (160, 160, 160), 1)

#     if eng.det is not None:
#         d   = eng.det
#         col = LOCK_COL if eng.locked else TRACK_COL
#         thk = 3 if eng.locked else 2
#         bx, by = int(d.x), int(d.y)
#         bw, bh = int(d.w), int(d.h)

#         cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), col, thk)

#         for rx, ry in [(bx,by),(bx+bw,by),(bx,by+bh),(bx+bw,by+bh)]:
#             dx = 14 if rx == bx else -14
#             dy = 14 if ry == by else -14
#             cv2.line(frame, (rx,ry), (rx+dx, ry), col, 2)
#             cv2.line(frame, (rx,ry), (rx, ry+dy), col, 2)

#         kcxi, kcyi = int(eng.kcx), int(eng.kcy)
#         cv2.circle(frame, (kcxi, kcyi), 6, col, -1)
#         cv2.line(frame, (_CXi, _CYi), (kcxi, kcyi), (80,80,80), 1, cv2.LINE_AA)
#         cv2.arrowedLine(frame, (_CXi, _CYi), (kcxi, _CYi),
#                         (80,200,255), 1, tipLength=0.2)
#         cv2.arrowedLine(frame, (kcxi, _CYi), (kcxi, kcyi),
#                         (80,200,255), 1, tipLength=0.2)

#         pan_t, tilt_t = servo.get_target()
#         pan_c, tilt_c = servo.get_current()
#         cam_h, cam_v  = camera_raw_angles(eng.kcx, eng.kcy)
#         lock_str = ">>> LOCKED <<<" if eng.locked \
#                    else f"ACQ {eng.stable_count}/{LOCK_STABLE_FRAMES}"
#         lines = [
#             f"{CLASS_NAMES.get(d.label,'?')}  {d.prob:.0%}",
#             f"Dist      : {eng.dist_m:.2f} m",
#             f"Cam angle : H={cam_h:+.1f}  V={cam_v:+.1f} deg",
#             f"Brkt corr : H={eng.pan_err:+.1f}  V={eng.tilt_err:+.1f} deg",
#             f"Pan  tgt={pan_t:.1f}  now={pan_c:.1f}",
#             f"Tilt tgt={tilt_t:.1f}  now={tilt_c:.1f}",
#             lock_str,
#         ]
#         ty = by + bh + 16
#         for ln in lines:
#             cv2.putText(frame, ln, (bx, ty),
#                         cv2.FONT_HERSHEY_SIMPLEX, 0.38, col, 1)
#             ty += 14

#     pan_c, tilt_c = servo.get_current()
#     if eng.det is not None:
#         status = "LOCKED"   if eng.locked else "TRACKING"
#         s_col  = LOCK_COL   if eng.locked else TRACK_COL
#     else:
#         status = "SCANNING"
#         s_col  = (130, 130, 130)

#     mode_str = "SERIAL" if SERIAL_MODE else "WIFI"
#     cv2.rectangle(frame, (0,0), (248, 112), (0,0,0), -1)
#     cv2.putText(frame, f"FPS : {fps:.1f}",
#                 (8, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0,255,255), 1)
#     cv2.putText(frame, f"LAT : {lat_ms:.0f} ms",
#                 (8, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200,200,200), 1)
#     cv2.putText(frame, f"SRV : P={pan_c:.0f}  T={tilt_c:.0f}",
#                 (8, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180,180,180), 1)
#     cv2.putText(frame, f"B_H={B_H:.2f}m  B_V={B_V:.2f}m",
#                 (8, 64), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (100,100,100), 1)
#     cv2.putText(frame, f"ENG: {ENGINE_IP}",
#                 (8, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.34, (80,80,80), 1)
#     cv2.putText(frame, f"ESP: {mode_str}",
#                 (8, 96), cv2.FONT_HERSHEY_SIMPLEX, 0.34, (80,80,80), 1)
#     cv2.putText(frame, status,
#                 (8, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.44, s_col, 1)


# # ═══════════════════════════════════════════════════════════════════════════════
# # PI ENGINE TCP HELPERS
# # ═══════════════════════════════════════════════════════════════════════════════

# def recvall(sock: socket.socket, n: int) -> Optional[bytes]:
#     buf = bytearray()
#     while len(buf) < n:
#         chunk = sock.recv(n - len(buf))
#         if not chunk:
#             return None
#         buf.extend(chunk)
#     return bytes(buf)


# def connect_engine() -> socket.socket:
#     while True:
#         try:
#             print(f"[ENGINE] Connecting {ENGINE_IP}:{ENGINE_PORT} ...")
#             s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
#             s.settimeout(5.0)
#             s.connect((ENGINE_IP, ENGINE_PORT))
#             s.settimeout(None)
#             print("[ENGINE] Connected")
#             return s
#         except Exception as e:
#             print(f"[ENGINE] {e} — retry in 3 s")
#             time.sleep(3)


# # ═══════════════════════════════════════════════════════════════════════════════
# # MAIN
# # ═══════════════════════════════════════════════════════════════════════════════

# def main():
#     cap = cv2.VideoCapture(args.cam)
#     if not cap.isOpened():
#         print(f"[ERROR] Cannot open webcam index {args.cam}")
#         sys.exit(1)
#     nw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
#     nh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
#     print(f"[CAM] Webcam {args.cam} opened — {nw}×{nh}")
#     time.sleep(0.4)

#     servo   = ServoController()
#     esp_cmd = ESP32Commander()
#     eng     = TargetingEngine(servo)

#     esp_cmd.send_angles(PAN_HOME, TILT_HOME)

#     stop_evt = threading.Event()
#     threading.Thread(
#         target=servo_stream_loop,
#         args=(servo, esp_cmd, stop_evt),
#         daemon=True, name="servo-stream"
#     ).start()

#     print(f"[SERVO] {SERVO_STEP_HZ} Hz  {SERVO_STEP_DEG} deg/step")
#     print(f"[PARA]  B_H={B_H} m  B_V={B_V} m")
#     print("[INFO]  Press 'q' or Ctrl+C to quit\n")

#     prev_t    = time.time()
#     fps_disp  = 0.0
#     frame_cnt = 0
#     last_beep = 0.0
#     was_locked = False
#     led_state  = False

#     while True:
#         sock = connect_engine()

#         try:
#             while True:
#                 ret, frame = cap.read()
#                 if not ret or frame is None:
#                     time.sleep(0.01)
#                     continue

#                 t_start = time.time()
#                 frame_r = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))
#                 if args.flip:
#                     frame_r = cv2.flip(frame_r, 0)

#                 _, enc = cv2.imencode('.jpg', frame_r,
#                                       [cv2.IMWRITE_JPEG_QUALITY, 80])
#                 raw = enc.tobytes()
#                 sock.sendall(struct.pack("<I", len(raw)) + raw)

#                 hdr = recvall(sock, 4)
#                 if not hdr:
#                     print("[ENGINE] Disconnected")
#                     break
#                 obj_count = struct.unpack("<i", hdr)[0]
#                 if not (0 <= obj_count <= 1000):
#                     print(f"[ENGINE] Bad count {obj_count}, skipping")
#                     continue

#                 dets: List[Detection] = []
#                 if obj_count > 0:
#                     box_data = recvall(sock, obj_count * 24)
#                     if not box_data:
#                         break
#                     for i in range(obj_count):
#                         chunk = box_data[i*24:(i+1)*24]
#                         x, y, w, h, lbl, prob = struct.unpack("<ffffif", chunk)
#                         dets.append(Detection(x, y, w, h, lbl, prob))

#                 has_target = eng.process(dets)

#                 now = time.time()

#                 want_led = has_target if LED_ALWAYS_ON else eng.locked
#                 if want_led != led_state:
#                     esp_cmd.send_led(want_led)
#                     led_state = want_led

#                 if BEEP_ON_LOCK and eng.locked and not was_locked:
#                     if (now - last_beep) >= BEEP_REPEAT_S:
#                         esp_cmd.send_beep()
#                         last_beep = now
#                         print("[BEEP] Lock achieved")
#                 was_locked = eng.locked

#                 frame_cnt += 1
#                 elapsed = now - prev_t
#                 if elapsed >= 2.0:
#                     fps_disp  = frame_cnt / elapsed
#                     frame_cnt = 0
#                     prev_t    = now

#                 lat_ms = (now - t_start) * 1000

#                 if frame_cnt == 1:
#                     pan_c, tilt_c = servo.get_current()
#                     if eng.det:
#                         lbl = CLASS_NAMES.get(eng.det.label, '?')
#                         sta = "LOCKED" if eng.locked else "tracking"
#                         cam_h, _ = camera_raw_angles(eng.kcx, eng.kcy)
#                         print(f"[{sta:8s}] {lbl:8s} | dist={eng.dist_m:.1f}m | "
#                               f"cam_H={cam_h:+.1f}° brkt_H={eng.pan_err:+.1f}° | "
#                               f"P={pan_c:.0f} T={tilt_c:.0f} | "
#                               f"{fps_disp:.1f}fps {lat_ms:.0f}ms")
#                     else:
#                         print(f"[SCANNING ] P={pan_c:.0f} T={tilt_c:.0f} | "
#                               f"{fps_disp:.1f}fps {lat_ms:.0f}ms")

#                 if not args.noshow:
#                     draw_hud(frame_r, dets, eng, servo, fps_disp, lat_ms)
#                     cv2.imshow("DEFENDER BRIDGE", frame_r)
#                     if cv2.waitKey(1) & 0xFF == ord('q'):
#                         raise KeyboardInterrupt

#         except KeyboardInterrupt:
#             print("\n[EXIT] Homing servos...")
#             stop_evt.set()
#             esp_cmd.send_led(False)
#             esp_cmd.send_angles(PAN_HOME, TILT_HOME)
#             time.sleep(0.4)
#             esp_cmd.close()
#             cap.release()
#             if not args.noshow:
#                 cv2.destroyAllWindows()
#             sys.exit(0)

#         except (ConnectionResetError, BrokenPipeError, struct.error) as e:
#             print(f"[ENGINE] {e} — reconnecting in 2 s")
#             try:
#                 sock.close()
#             except Exception:
#                 pass
#             time.sleep(2)


# if __name__ == "__main__":
#     main()


import argparse
import socket
import struct
import math
import time
import threading
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np


# ───────────────── CLI ─────────────────

parser = argparse.ArgumentParser()

mode = parser.add_mutually_exclusive_group()
mode.add_argument("--port", default="COM6")
mode.add_argument("--esp")

parser.add_argument("--ip")
parser.add_argument("--wsl", action="store_true")
parser.add_argument("--cam", type=int, default=0)

args = parser.parse_args()

SERIAL_MODE = args.esp is None

ENGINE_PORT = 8888

if args.ip:
    ENGINE_IP = args.ip
elif args.wsl:
    ENGINE_IP = "127.0.0.1"
else:
    ENGINE_IP = "100.122.74.118"


# ───────────────── CAMERA ─────────────────

FRAME = 416

HFOV = 62.2
VFOV = 48.8

CX = FRAME / 2
CY = FRAME / 2

H_RAD_PER_PX = math.radians(HFOV) / FRAME
V_RAD_PER_PX = math.radians(VFOV) / FRAME


# ───────────────── SERVO LIMITS (UPDATED) ─────────────────

PAN_HOME  = 90
TILT_HOME = 90

PAN_MIN  = 10      # was 20  → extended to 10
PAN_MAX  = 170     # was 160 → extended to 170

TILT_MIN = 45      # was 40  → raised to 45
TILT_MAX = 135     # was 140 → lowered to 135


# ───────────────── STABILITY TUNING ─────────────────

ANGLE_BUFFER = 5        # samples for per-frame buffer (existing)
MAX_TRACK_H  = 15
MAX_TRACK_V  = 12
SERVO_RATE   = 15
SERVO_STEP   = 2.5

# ── NEW STABILIZATION CONSTANTS ──────────────────────────

# How often to push a new command to the servo (seconds)
CMD_INTERVAL      = 0.5

# EMA alpha: lower = smoother but more lag  (0.0–1.0)
# 0.25 means new average contributes 25 %, history 75 %
EMA_ALPHA         = 0.25

# Scale factor applied to the angle error before PID
# < 1.0  → damped response (less aggressive)
# > 1.0  → amplified response
ANGLE_SCALE       = 0.80

# Dynamic dead-zone: base tolerance (degrees) near home position.
# Grows linearly as servo moves away from home.
DEADZONE_BASE     = 1.5   # degrees – always ignored near centre
DEADZONE_SCALE    = 0.04  # extra degrees per degree away from home

# Jump rejection: max allowed Δangle between consecutive 0.5s commands.
# Larger jumps are treated as noise and ignored.
MAX_CMD_JUMP      = 8.0   # degrees

# Velocity damping – if the EMA-smoothed angle is still inside the
# dynamic dead zone, decay the PID integral to avoid wind-up.
INTEGRAL_DECAY    = 0.85


# ───────────────── PID CONTROLLER (unchanged) ─────────────────

class PID:

    def __init__(self, kp, ki, kd):

        self.kp = kp
        self.ki = ki
        self.kd = kd

        self.integral = 0
        self.prev     = 0

    def update(self, error):

        self.integral += error
        derivative     = error - self.prev
        self.prev      = error

        return (
            self.kp * error +
            self.ki * self.integral +
            self.kd * derivative
        )

    def decay_integral(self):
        """Call when inside dead-zone to prevent wind-up."""
        self.integral *= INTEGRAL_DECAY


# ───────────────── KALMAN FILTER (unchanged) ─────────────────

class Kalman:

    def __init__(self):

        self.kf = cv2.KalmanFilter(4, 2)

        self.kf.measurementMatrix = np.array(
            [[1,0,0,0],
             [0,1,0,0]], np.float32)

        self.kf.transitionMatrix = np.array(
            [[1,0,1,0],
             [0,1,0,1],
             [0,0,1,0],
             [0,0,0,1]], np.float32)

        self.kf.processNoiseCov = np.eye(4) * 0.03

    def update(self, x, y):

        measurement = np.array([[np.float32(x)],
                                 [np.float32(y)]])

        self.kf.correct(measurement)
        pred = self.kf.predict()

        return float(pred[0]), float(pred[1])


# ───────────────── DETECTION (unchanged) ─────────────────

@dataclass
class Detection:
    x: float
    y: float
    w: float
    h: float
    label: int
    prob: float

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def area(self):
        return self.w * self.h


# ───────────────── SERVO CONTROLLER (updated limits only) ─────────────────

class Servo:

    def __init__(self):

        self.pan  = PAN_HOME
        self.tilt = TILT_HOME

        self.target_pan  = PAN_HOME
        self.target_tilt = TILT_HOME

        self.lock = threading.Lock()

    def set_target(self, p, t):

        with self.lock:
            self.target_pan  = max(PAN_MIN,  min(PAN_MAX,  p))
            self.target_tilt = max(TILT_MIN, min(TILT_MAX, t))

    def step(self):

        with self.lock:
            tp = self.target_pan
            tt = self.target_tilt
            cp = self.pan
            ct = self.tilt

        def _step(cur, tgt):
            diff = tgt - cur
            if abs(diff) <= SERVO_STEP:
                return tgt
            return cur + math.copysign(SERVO_STEP, diff)

        cp = _step(cp, tp)
        ct = _step(ct, tt)

        with self.lock:
            self.pan  = cp
            self.tilt = ct

        return cp, ct


# ───────────────── ANGLE CONVERSION (unchanged) ─────────────────

def pixel_to_angle(px, py):

    h = math.degrees(math.atan((px - CX) * H_RAD_PER_PX))
    v = math.degrees(math.atan((py - CY) * V_RAD_PER_PX))

    return h, v


# ───────────────── STABILIZED COMMAND ACCUMULATOR (NEW) ────────────

class StabilizedAccumulator:
    """
    Collects raw angle errors every frame.
    Every CMD_INTERVAL seconds it:
      1. Computes the mean of all samples in the window  (time-average)
      2. Applies an EMA on that mean                     (trend-smooth)
      3. Applies dynamic dead-zone check                 (noise gate)
      4. Applies jump rejection                          (outlier gate)
      5. Returns the final scaled command delta, or None if gated out
    """

    def __init__(self):

        self.pan_samples  = []
        self.tilt_samples = []

        self.ema_pan  = 0.0
        self.ema_tilt = 0.0

        self.last_cmd_pan  = 0.0   # last accepted command delta
        self.last_cmd_tilt = 0.0

        self.window_start = time.time()

    def push(self, pan_err, tilt_err):
        """Call once per detection frame."""
        self.pan_samples.append(pan_err)
        self.tilt_samples.append(tilt_err)

    def flush(self, current_pan_abs, current_tilt_abs):
        """
        Call on a timer (every CMD_INTERVAL seconds).
        Returns (pan_delta, tilt_delta) or None if gated.
        current_pan_abs / current_tilt_abs: current servo absolute positions
        for dynamic dead-zone sizing.
        """

        if not self.pan_samples:
            return None

        # 1 ── Time-window mean
        mean_pan  = sum(self.pan_samples)  / len(self.pan_samples)
        mean_tilt = sum(self.tilt_samples) / len(self.tilt_samples)

        self.pan_samples.clear()
        self.tilt_samples.clear()

        # 2 ── EMA smoothing over successive 0.5 s windows
        self.ema_pan  = EMA_ALPHA * mean_pan  + (1 - EMA_ALPHA) * self.ema_pan
        self.ema_tilt = EMA_ALPHA * mean_tilt + (1 - EMA_ALPHA) * self.ema_tilt

        # 3 ── Dynamic dead-zone (grows the further we are from home)
        pan_dist_from_home  = abs(current_pan_abs  - PAN_HOME)
        tilt_dist_from_home = abs(current_tilt_abs - TILT_HOME)

        dz_pan  = DEADZONE_BASE + DEADZONE_SCALE * pan_dist_from_home
        dz_tilt = DEADZONE_BASE + DEADZONE_SCALE * tilt_dist_from_home

        pan_active  = abs(self.ema_pan)  > dz_pan
        tilt_active = abs(self.ema_tilt) > dz_tilt

        if not pan_active and not tilt_active:
            return None   # fully inside dead-zone – no command

        cmd_pan  = self.ema_pan  if pan_active  else 0.0
        cmd_tilt = self.ema_tilt if tilt_active else 0.0

        # 4 ── Jump rejection (compare to last accepted command)
        if abs(cmd_pan  - self.last_cmd_pan)  > MAX_CMD_JUMP:
            cmd_pan  = self.last_cmd_pan       # ignore spike

        if abs(cmd_tilt - self.last_cmd_tilt) > MAX_CMD_JUMP:
            cmd_tilt = self.last_cmd_tilt

        self.last_cmd_pan  = cmd_pan
        self.last_cmd_tilt = cmd_tilt

        # 5 ── Scaling factor applied here (before PID, after gating)
        return cmd_pan * ANGLE_SCALE, cmd_tilt * ANGLE_SCALE


# ───────────────── TARGET ENGINE (updated with accumulator) ──────────

class TargetEngine:

    def __init__(self, servo):

        self.servo = servo

        self.kalman = Kalman()

        self.pan_pid  = PID(0.6, 0.02, 0.25)
        self.tilt_pid = PID(0.6, 0.02, 0.25)

        # ── existing per-frame buffer (kept intact) ──
        self.pan_buf  = deque(maxlen=ANGLE_BUFFER)
        self.tilt_buf = deque(maxlen=ANGLE_BUFFER)

        self.last_pan  = 0.0
        self.last_tilt = 0.0

        # ── new 0.5 s accumulator ──
        self.accum      = StabilizedAccumulator()
        self.last_flush = time.time()

        # current absolute servo targets (tracked here for dead-zone calc)
        self.pan_abs  = float(PAN_HOME)
        self.tilt_abs = float(TILT_HOME)

    def process(self, dets):

        now = time.time()

        # ── No detection → home and reset accumulator ──
        if not dets:
            self.servo.set_target(PAN_HOME, TILT_HOME)
            self.pan_abs  = PAN_HOME
            self.tilt_abs = TILT_HOME
            self.accum.pan_samples.clear()
            self.accum.tilt_samples.clear()
            return

        best = max(dets, key=lambda d: (d.prob, d.area))

        # ── Kalman-filtered pixel position ──
        kx, ky = self.kalman.update(best.cx, best.cy)

        # ── Convert to angle error ──
        pan_err, tilt_err = pixel_to_angle(kx, ky)

        # ── Per-frame buffer (existing) ──
        self.pan_buf.append(pan_err)
        self.tilt_buf.append(tilt_err)

        # ── Push into 0.5 s accumulator ──
        self.accum.push(pan_err, tilt_err)

        # ── Only issue a command every CMD_INTERVAL seconds ──
        if now - self.last_flush < CMD_INTERVAL:
            return

        self.last_flush = now

        # ── Flush accumulator → gated, scaled delta ──
        result = self.accum.flush(self.pan_abs, self.tilt_abs)

        if result is None:
            # Inside dead-zone – decay PID integrals to prevent wind-up
            self.pan_pid.decay_integral()
            self.tilt_pid.decay_integral()
            return

        cmd_pan, cmd_tilt = result

        # ── Clamp to max angular speed per 0.5 s window ──
        cmd_pan  = max(-MAX_TRACK_H, min(MAX_TRACK_H,  cmd_pan))
        cmd_tilt = max(-MAX_TRACK_V, min(MAX_TRACK_V, cmd_tilt))

        # ── PID on the already-smoothed, scaled error ──
        pan_out  = self.pan_pid.update(cmd_pan)
        tilt_out = self.tilt_pid.update(cmd_tilt)

        # ── Accumulate into absolute position ──
        self.pan_abs  += pan_out
        self.tilt_abs -= tilt_out

        # ── Hard clamp to physical limits ──
        self.pan_abs  = max(PAN_MIN,  min(PAN_MAX,  self.pan_abs))
        self.tilt_abs = max(TILT_MIN, min(TILT_MAX, self.tilt_abs))

        self.servo.set_target(self.pan_abs, self.tilt_abs)


# ───────────────── ESP COMM (unchanged) ─────────────────

class ESP:

    def __init__(self):

        if SERIAL_MODE:
            import serial
            self.ser = serial.Serial(args.port, 115200)
        else:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, p, t):

        if SERIAL_MODE:
            self.ser.write(struct.pack("<ff", p, t))
        else:
            self.sock.sendto(struct.pack("<ff", p, t), (args.esp, 5005))


# ───────────────── NETWORK (unchanged) ─────────────────

def recvall(sock, n):

    buf = bytearray()

    while len(buf) < n:
        pkt = sock.recv(n - len(buf))
        if not pkt:
            return None
        buf.extend(pkt)

    return bytes(buf)


def connect_engine():

    while True:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((ENGINE_IP, ENGINE_PORT))
            return s
        except:
            time.sleep(2)


# ───────────────── SERVO THREAD (unchanged) ─────────────────

def servo_thread(servo, esp, stop):

    interval = 1 / SERVO_RATE

    while not stop.is_set():

        start = time.time()

        p, t = servo.step()
        esp.send(p, t)

        dt = time.time() - start
        if dt < interval:
            time.sleep(interval - dt)


# ───────────────── MAIN (unchanged) ─────────────────

def main():

    cap = cv2.VideoCapture(args.cam)

    servo  = Servo()
    esp    = ESP()
    engine = TargetEngine(servo)
    stop   = threading.Event()

    threading.Thread(
        target=servo_thread,
        args=(servo, esp, stop),
        daemon=True
    ).start()

    while True:

        sock = connect_engine()

        try:

            while True:

                ret, frame = cap.read()
                if not ret:
                    continue

                frame = cv2.resize(frame, (FRAME, FRAME))
                _, enc = cv2.imencode(".jpg", frame)
                data = enc.tobytes()

                sock.sendall(struct.pack("<I", len(data)) + data)

                hdr = recvall(sock, 4)
                if not hdr:
                    break

                count = struct.unpack("<i", hdr)[0]

                dets = []

                if count > 0:

                    box_data = recvall(sock, count * 24)

                    for i in range(count):
                        chunk = box_data[i * 24:(i + 1) * 24]
                        x, y, w, h, label, prob = struct.unpack("<ffffif", chunk)
                        dets.append(Detection(x, y, w, h, label, prob))

                engine.process(dets)

                cv2.imshow("DEFENDER", frame)

                if cv2.waitKey(1) == 27:
                    return

        except:
            sock.close()


if __name__ == "__main__":
    main()