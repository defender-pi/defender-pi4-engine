# # # import argparse
# # # import socket
# # # import struct
# # # import cv2
# # # import math
# # # import time
# # # from dataclasses import dataclass

# # # # =============================
# # # # CLI
# # # # =============================

# # # parser = argparse.ArgumentParser()
# # # parser.add_argument("--esp", required=True)
# # # parser.add_argument("--ip", type=str)
# # # parser.add_argument("--wsl", action="store_true")
# # # args = parser.parse_args()

# # # ENGINE_PORT = 8888

# # # if args.ip:
# # #     ENGINE_IP = args.ip
# # # elif args.wsl:
# # #     ENGINE_IP = "127.0.0.1"
# # # else:
# # #     ENGINE_IP = "100.122.74.118"

# # # ESP_IP = args.esp
# # # ESP_PORT = 5005

# # # # =============================
# # # # CAMERA PARAMETERS
# # # # =============================

# # # FRAME_SIZE = 416

# # # HFOV = 62.2
# # # VFOV = 48.8

# # # DEG_PER_PX_H = HFOV / FRAME_SIZE
# # # DEG_PER_PX_V = VFOV / FRAME_SIZE

# # # PAN_HOME = 90
# # # TILT_HOME = 90

# # # # =============================
# # # # SERVO PLANNER
# # # # =============================

# # # class ServoPlanner:

# # #     def __init__(self):

# # #         self.pan = 90
# # #         self.tilt = 90

# # #         self.pan_speed = 0
# # #         self.tilt_speed = 0

# # #         self.Kp = 0.35
# # #         self.accel = 0.25
# # #         self.max_speed = 4
# # #         self.dead_zone = 1.0

# # #     def update(self, pan_target, tilt_target):

# # #         # PAN
# # #         error = pan_target - self.pan

# # #         if abs(error) > self.dead_zone:

# # #             target_speed = self.Kp * error
# # #             target_speed = max(-self.max_speed, min(self.max_speed, target_speed))

# # #             self.pan_speed += self.accel * (target_speed - self.pan_speed)

# # #         else:
# # #             self.pan_speed *= 0.8

# # #         self.pan += self.pan_speed

# # #         # TILT
# # #         error = tilt_target - self.tilt

# # #         if abs(error) > self.dead_zone:

# # #             target_speed = self.Kp * error
# # #             target_speed = max(-self.max_speed, min(self.max_speed, target_speed))

# # #             self.tilt_speed += self.accel * (target_speed - self.tilt_speed)

# # #         else:
# # #             self.tilt_speed *= 0.8

# # #         self.tilt += self.tilt_speed

# # #         return self.pan, self.tilt

# # # # =============================
# # # # UDP CONTROLLER
# # # # =============================

# # # class ESP32Controller:

# # #     def __init__(self, ip):

# # #         self.addr = (ip, ESP_PORT)
# # #         self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# # #     def send(self, pan, tilt, beep=0):

# # #         pkt = struct.pack("<ffB", pan, tilt, beep)

# # #         self.sock.sendto(pkt, self.addr)

# # # # =============================
# # # # NETWORK HELPERS
# # # # =============================

# # # def recvall(sock, n):

# # #     data = bytearray()

# # #     while len(data) < n:

# # #         pkt = sock.recv(n - len(data))

# # #         if not pkt:
# # #             return None

# # #         data.extend(pkt)

# # #     return bytes(data)

# # # # =============================
# # # # ANGLE CONVERSION
# # # # =============================

# # # def pixel_to_angle(cx, cy):

# # #     err_x = cx - FRAME_SIZE/2
# # #     err_y = cy - FRAME_SIZE/2

# # #     h = err_x * DEG_PER_PX_H
# # #     v = err_y * DEG_PER_PX_V

# # #     return h, v

# # # # =============================
# # # # DATA STRUCTURE
# # # # =============================

# # # @dataclass
# # # class Detection:
# # #     x: float
# # #     y: float
# # #     w: float
# # #     h: float
# # #     label: int
# # #     prob: float

# # #     @property
# # #     def cx(self):
# # #         return self.x + self.w/2

# # #     @property
# # #     def cy(self):
# # #         return self.y + self.h/2

# # #     @property
# # #     def area(self):
# # #         return self.w * self.h

# # # # =============================
# # # # ENGINE CONNECT
# # # # =============================

# # # def connect_engine():

# # #     while True:

# # #         try:

# # #             s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

# # #             s.connect((ENGINE_IP, ENGINE_PORT))

# # #             print("Connected to inference engine")

# # #             return s

# # #         except:

# # #             print("Retrying engine connection...")

# # #             time.sleep(3)

# # # # =============================
# # # # MAIN
# # # # =============================

# # # def main():

# # #     cap = cv2.VideoCapture(0)

# # #     planner = ServoPlanner()

# # #     esp = ESP32Controller(ESP_IP)

# # #     prev = time.time()

# # #     while True:

# # #         sock = connect_engine()

# # #         try:

# # #             while True:

# # #                 ret, frame = cap.read()

# # #                 if not ret:
# # #                     continue

# # #                 start = time.time()

# # #                 frame = cv2.resize(frame, (FRAME_SIZE, FRAME_SIZE))

# # #                 _, enc = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY,80])

# # #                 data = enc.tobytes()

# # #                 sock.sendall(struct.pack("<I", len(data)) + data)

# # #                 count_raw = recvall(sock,4)

# # #                 if not count_raw:
# # #                     break

# # #                 obj_count = struct.unpack("<i",count_raw)[0]

# # #                 dets = []

# # #                 if obj_count > 0:

# # #                     box_data = recvall(sock, obj_count*24)

# # #                     for i in range(obj_count):

# # #                         chunk = box_data[i*24:(i+1)*24]

# # #                         x,y,w,h,label,prob = struct.unpack("<ffffif",chunk)

# # #                         dets.append(Detection(x,y,w,h,label,prob))

# # #                 best = None

# # #                 if dets:
# # #                     best = max(dets, key=lambda d:(d.prob,d.area))

# # #                 if best:

# # #                     cx = best.cx
# # #                     cy = best.cy

# # #                     h_angle, v_angle = pixel_to_angle(cx,cy)

# # #                     pan_target = PAN_HOME + h_angle
# # #                     tilt_target = TILT_HOME - v_angle

# # #                 else:

# # #                     pan_target = PAN_HOME
# # #                     tilt_target = TILT_HOME

# # #                 pan, tilt = planner.update(pan_target, tilt_target)

# # #                 esp.send(pan, tilt)

# # #                 # HUD

# # #                 if best:

# # #                     x = int(best.x)
# # #                     y = int(best.y)
# # #                     w = int(best.w)
# # #                     h = int(best.h)

# # #                     cv2.rectangle(frame,(x,y),(x+w,y+h),(0,255,0),2)

# # #                     cx=int(best.cx)
# # #                     cy=int(best.cy)

# # #                     cv2.circle(frame,(cx,cy),5,(0,0,255),-1)

# # #                 cv2.line(frame,(FRAME_SIZE//2,0),(FRAME_SIZE//2,FRAME_SIZE),(255,0,0),2)

# # #                 now = time.time()

# # #                 fps = 1/(now-prev)

# # #                 prev = now

# # #                 latency = (now-start)*1000

# # #                 cv2.putText(frame,f"FPS:{fps:.1f}",(10,20),
# # #                             cv2.FONT_HERSHEY_SIMPLEX,0.6,(0,255,255),1)

# # #                 cv2.putText(frame,f"LAT:{latency:.0f}ms",(10,40),
# # #                             cv2.FONT_HERSHEY_SIMPLEX,0.6,(0,255,255),1)

# # #                 cv2.imshow("DEFENDER BRIDGE",frame)

# # #                 if cv2.waitKey(1)==27:
# # #                     return

# # #         except:

# # #             sock.close()

# # #             time.sleep(2)

# # # if __name__ == "__main__":
# # #     main()
# ----------------------------------------------------------------------------------------------------------
"""
DEFENDER BRIDGE — STABILIZED VERSION
Servo stabilization added:
 - Frame averaging buffer
 - Command rate limit
 - Update interval gating
"""

import argparse
import socket
import struct
import math
import time
import threading
import sys
from typing import Optional, Tuple, List
from dataclasses import dataclass
from collections import deque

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

WIFI_MODE = args.esp is not None
SERIAL_MODE = not WIFI_MODE

ENGINE_PORT = 8888

if args.ip:
    ENGINE_IP = args.ip
elif args.wsl:
    ENGINE_IP = "127.0.0.1"
else:
    ENGINE_IP = "100.122.74.118"


# ───────────────── PARAMETERS ─────────────────

TARGET_SIZE = 416

HFOV_DEG = 62.2
VFOV_DEG = 48.8

PAN_HOME = 90
TILT_HOME = 90

PAN_MIN = 20
PAN_MAX = 160
TILT_MIN = 40
TILT_MAX = 140

PAN_GAIN = 0.35
TILT_GAIN = 0.35

DEADZONE_DEG = 1.8

SERVO_STEP_DEG = 2.5
SERVO_STEP_HZ = 15

LOCK_CONF_THRESHOLD = 0.45

FOCAL_LENGTH_PX = 600.0

REAL_WIDTHS_M = {0: 2.5, 1: 3.0, 2: 1.8, 3: 1.4}

CX_FRAME = TARGET_SIZE / 2
CY_FRAME = TARGET_SIZE / 2

H_RAD_PER_PX = math.radians(HFOV_DEG) / TARGET_SIZE
V_RAD_PER_PX = math.radians(VFOV_DEG) / TARGET_SIZE


# ───────────────── DATA ─────────────────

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


# ───────────────── SERVO CONTROLLER ─────────────────

class ServoController:

    def __init__(self):

        self.target_pan = PAN_HOME
        self.target_tilt = TILT_HOME

        self.current_pan = PAN_HOME
        self.current_tilt = TILT_HOME

        self.lock = threading.Lock()

    def set_target(self, pan, tilt):

        with self.lock:
            self.target_pan = max(PAN_MIN, min(PAN_MAX, pan))
            self.target_tilt = max(TILT_MIN, min(TILT_MAX, tilt))

    def step(self):

        with self.lock:
            tp = self.target_pan
            tt = self.target_tilt
            cp = self.current_pan
            ct = self.current_tilt

        def step_val(cur, tgt):

            diff = tgt - cur

            if abs(diff) <= SERVO_STEP_DEG:
                return tgt

            return cur + math.copysign(SERVO_STEP_DEG, diff)

        cp = step_val(cp, tp)
        ct = step_val(ct, tt)

        with self.lock:
            self.current_pan = cp
            self.current_tilt = ct

        return cp, ct


# ───────────────── SERVO STREAM THREAD ─────────────────

def servo_stream_loop(servo, sender, stop):

    interval = 1.0 / SERVO_STEP_HZ

    while not stop.is_set():

        t0 = time.time()

        pan, tilt = servo.step()

        sender.send_angles(pan, tilt)

        dt = time.time() - t0

        if dt < interval:
            time.sleep(interval - dt)


# ───────────────── ANGLE CALCULATION ─────────────────

def estimate_distance(det):

    real_w = REAL_WIDTHS_M.get(det.label, 2.0)

    if det.w < 2:
        return 5

    return (real_w * FOCAL_LENGTH_PX) / det.w


def pixel_to_angle(px, py):

    h = math.degrees(math.atan((px - CX_FRAME) * H_RAD_PER_PX))
    v = math.degrees(math.atan((py - CY_FRAME) * V_RAD_PER_PX))

    return h, v


# ───────────────── TARGETING ENGINE ─────────────────

class TargetingEngine:

    def __init__(self, servo):

        self.servo = servo

        self.pan_abs = PAN_HOME
        self.tilt_abs = TILT_HOME

        self.pan_buffer = deque(maxlen=5)
        self.tilt_buffer = deque(maxlen=5)

        self.last_update = 0

    def process(self, dets):

        candidates = [d for d in dets if d.prob >= LOCK_CONF_THRESHOLD]

        if not candidates:

            self.servo.set_target(PAN_HOME, TILT_HOME)

            return

        best = max(candidates, key=lambda d: (d.prob, d.area))

        dist = estimate_distance(best)

        pan_err, tilt_err = pixel_to_angle(best.cx, best.cy)

        self.pan_buffer.append(pan_err)
        self.tilt_buffer.append(tilt_err)

        now = time.time()

        if now - self.last_update < 0.2:
            return

        if len(self.pan_buffer) < 5:
            return

        avg_pan = sum(self.pan_buffer) / len(self.pan_buffer)
        avg_tilt = sum(self.tilt_buffer) / len(self.tilt_buffer)

        if abs(avg_pan) > DEADZONE_DEG:
            self.pan_abs += avg_pan * PAN_GAIN

        if abs(avg_tilt) > DEADZONE_DEG:
            self.tilt_abs -= avg_tilt * TILT_GAIN

        self.pan_abs = max(PAN_MIN, min(PAN_MAX, self.pan_abs))
        self.tilt_abs = max(TILT_MIN, min(TILT_MAX, self.tilt_abs))

        self.servo.set_target(self.pan_abs, self.tilt_abs)

        self.last_update = now


# ───────────────── ESP COMMANDER ─────────────────

class ESPCommander:

    def __init__(self):

        if SERIAL_MODE:

            import serial

            self.ser = serial.Serial(args.port, 115200)

        else:

            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send_angles(self, pan, tilt):

        if SERIAL_MODE:

            self.ser.write(struct.pack("<ff", pan, tilt))

        else:

            self.sock.sendto(
                struct.pack("<ff", pan, tilt),
                (args.esp, 5005)
            )


# ───────────────── NETWORK ─────────────────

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

            time.sleep(3)


# ───────────────── MAIN ─────────────────

def main():

    cap = cv2.VideoCapture(args.cam)

    servo = ServoController()

    esp = ESPCommander()

    engine = TargetingEngine(servo)

    stop = threading.Event()

    threading.Thread(
        target=servo_stream_loop,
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

                frame = cv2.resize(frame, (TARGET_SIZE, TARGET_SIZE))

                _, enc = cv2.imencode(".jpg", frame)

                data = enc.tobytes()

                sock.sendall(struct.pack("<I", len(data)) + data)

                count_raw = recvall(sock, 4)

                if not count_raw:
                    break

                count = struct.unpack("<i", count_raw)[0]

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
# -------------------------------------------------------------------------
# import argparse
# import socket
# import struct
# import math
# import time
# import threading
# from collections import deque
# from dataclasses import dataclass

# import cv2
# import numpy as np


# # ───────────────── CLI ─────────────────

# parser = argparse.ArgumentParser()

# mode = parser.add_mutually_exclusive_group()
# mode.add_argument("--port", default="COM6")
# mode.add_argument("--esp")

# parser.add_argument("--ip")
# parser.add_argument("--wsl", action="store_true")
# parser.add_argument("--cam", type=int, default=0)

# args = parser.parse_args()

# SERIAL_MODE = args.esp is None

# ENGINE_PORT = 8888

# if args.ip:
#     ENGINE_IP = args.ip
# elif args.wsl:
#     ENGINE_IP = "127.0.0.1"
# else:
#     ENGINE_IP = "100.122.74.118"


# # ───────────────── CAMERA ─────────────────

# FRAME = 416

# HFOV = 62.2
# VFOV = 48.8

# CX = FRAME / 2
# CY = FRAME / 2

# H_RAD_PER_PX = math.radians(HFOV) / FRAME
# V_RAD_PER_PX = math.radians(VFOV) / FRAME


# # ───────────────── SERVO LIMITS ─────────────────

# PAN_HOME = 90
# TILT_HOME = 90

# PAN_MIN = 20
# PAN_MAX = 160

# TILT_MIN = 40
# TILT_MAX = 140


# # ───────────────── STABILITY ─────────────────

# ANGLE_BUFFER = 5

# MAX_TRACK_H = 15
# MAX_TRACK_V = 12

# MAX_JUMP = 6

# SERVO_RATE = 15
# SERVO_STEP = 2.5


# # ───────────────── PID CONTROLLER ─────────────────

# class PID:

#     def __init__(self, kp, ki, kd):

#         self.kp = kp
#         self.ki = ki
#         self.kd = kd

#         self.integral = 0
#         self.prev = 0

#     def update(self, error):

#         self.integral += error

#         derivative = error - self.prev

#         self.prev = error

#         return (
#             self.kp * error +
#             self.ki * self.integral +
#             self.kd * derivative
#         )


# # ───────────────── KALMAN FILTER ─────────────────

# class Kalman:

#     def __init__(self):

#         self.kf = cv2.KalmanFilter(4, 2)

#         self.kf.measurementMatrix = np.array(
#             [[1,0,0,0],
#              [0,1,0,0]], np.float32)

#         self.kf.transitionMatrix = np.array(
#             [[1,0,1,0],
#              [0,1,0,1],
#              [0,0,1,0],
#              [0,0,0,1]], np.float32)

#         self.kf.processNoiseCov = np.eye(4)*0.03

#     def update(self, x, y):

#         measurement = np.array([[np.float32(x)],
#                                 [np.float32(y)]])

#         self.kf.correct(measurement)

#         pred = self.kf.predict()

#         return float(pred[0]), float(pred[1])


# # ───────────────── DETECTION ─────────────────

# @dataclass
# class Detection:
#     x: float
#     y: float
#     w: float
#     h: float
#     label: int
#     prob: float

#     @property
#     def cx(self):
#         return self.x + self.w/2

#     @property
#     def cy(self):
#         return self.y + self.h/2

#     @property
#     def area(self):
#         return self.w*self.h


# # ───────────────── SERVO CONTROLLER ─────────────────

# class Servo:

#     def __init__(self):

#         self.pan = PAN_HOME
#         self.tilt = TILT_HOME

#         self.target_pan = PAN_HOME
#         self.target_tilt = TILT_HOME

#         self.lock = threading.Lock()

#     def set_target(self, p, t):

#         with self.lock:

#             self.target_pan = max(PAN_MIN, min(PAN_MAX, p))
#             self.target_tilt = max(TILT_MIN, min(TILT_MAX, t))

#     def step(self):

#         with self.lock:

#             tp = self.target_pan
#             tt = self.target_tilt
#             cp = self.pan
#             ct = self.tilt

#         def step(cur, tgt):

#             diff = tgt - cur

#             if abs(diff) <= SERVO_STEP:
#                 return tgt

#             return cur + math.copysign(SERVO_STEP, diff)

#         cp = step(cp, tp)
#         ct = step(ct, tt)

#         with self.lock:

#             self.pan = cp
#             self.tilt = ct

#         return cp, ct


# # ───────────────── ANGLE CONVERSION ─────────────────

# def pixel_to_angle(px, py):

#     h = math.degrees(math.atan((px-CX)*H_RAD_PER_PX))
#     v = math.degrees(math.atan((py-CY)*V_RAD_PER_PX))

#     return h,v


# # ───────────────── TARGET ENGINE ─────────────────

# class TargetEngine:

#     def __init__(self, servo):

#         self.servo = servo

#         self.kalman = Kalman()

#         self.pan_pid = PID(0.6,0.02,0.25)
#         self.tilt_pid = PID(0.6,0.02,0.25)

#         self.pan_buf = deque(maxlen=ANGLE_BUFFER)
#         self.tilt_buf = deque(maxlen=ANGLE_BUFFER)

#         self.last_pan = 0
#         self.last_tilt = 0

#     def process(self, dets):

#         if not dets:

#             self.servo.set_target(PAN_HOME, TILT_HOME)
#             return

#         best = max(dets,key=lambda d:(d.prob,d.area))

#         kx,ky = self.kalman.update(best.cx,best.cy)

#         pan_err, tilt_err = pixel_to_angle(kx,ky)

#         self.pan_buf.append(pan_err)
#         self.tilt_buf.append(tilt_err)

#         if len(self.pan_buf) < ANGLE_BUFFER:
#             return

#         pan = sum(self.pan_buf)/len(self.pan_buf)
#         tilt = sum(self.tilt_buf)/len(self.tilt_buf)

#         pan = max(-MAX_TRACK_H,min(MAX_TRACK_H,pan))
#         tilt = max(-MAX_TRACK_V,min(MAX_TRACK_V,tilt))

#         if abs(pan-self.last_pan)>MAX_JUMP:
#             pan=self.last_pan

#         if abs(tilt-self.last_tilt)>MAX_JUMP:
#             tilt=self.last_tilt

#         self.last_pan=pan
#         self.last_tilt=tilt

#         pan_out = self.pan_pid.update(pan)
#         tilt_out = self.tilt_pid.update(tilt)

#         pan_target = PAN_HOME + pan_out
#         tilt_target = TILT_HOME - tilt_out

#         self.servo.set_target(pan_target,tilt_target)


# # ───────────────── ESP COMM ─────────────────

# class ESP:

#     def __init__(self):

#         if SERIAL_MODE:

#             import serial
#             self.ser = serial.Serial(args.port,115200)

#         else:

#             self.sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)

#     def send(self,p,t):

#         if SERIAL_MODE:

#             self.ser.write(struct.pack("<ff",p,t))

#         else:

#             self.sock.sendto(struct.pack("<ff",p,t),(args.esp,5005))


# # ───────────────── NETWORK ─────────────────

# def recvall(sock,n):

#     buf=bytearray()

#     while len(buf)<n:

#         pkt=sock.recv(n-len(buf))

#         if not pkt:
#             return None

#         buf.extend(pkt)

#     return bytes(buf)


# def connect_engine():

#     while True:

#         try:

#             s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
#             s.connect((ENGINE_IP,ENGINE_PORT))
#             return s

#         except:
#             time.sleep(2)


# # ───────────────── SERVO THREAD ─────────────────

# def servo_thread(servo,esp,stop):

#     interval=1/SERVO_RATE

#     while not stop.is_set():

#         start=time.time()

#         p,t=servo.step()

#         esp.send(p,t)

#         dt=time.time()-start

#         if dt<interval:
#             time.sleep(interval-dt)


# # ───────────────── MAIN ─────────────────

# def main():

#     cap=cv2.VideoCapture(args.cam)

#     servo=Servo()

#     esp=ESP()

#     engine=TargetEngine(servo)

#     stop=threading.Event()

#     threading.Thread(
#         target=servo_thread,
#         args=(servo,esp,stop),
#         daemon=True
#     ).start()

#     while True:

#         sock=connect_engine()

#         try:

#             while True:

#                 ret,frame=cap.read()

#                 if not ret:
#                     continue

#                 frame=cv2.resize(frame,(FRAME,FRAME))

#                 _,enc=cv2.imencode(".jpg",frame)

#                 data=enc.tobytes()

#                 sock.sendall(struct.pack("<I",len(data))+data)

#                 hdr=recvall(sock,4)

#                 if not hdr:
#                     break

#                 count=struct.unpack("<i",hdr)[0]

#                 dets=[]

#                 if count>0:

#                     box_data=recvall(sock,count*24)

#                     for i in range(count):

#                         chunk=box_data[i*24:(i+1)*24]

#                         x,y,w,h,label,prob=struct.unpack("<ffffif",chunk)

#                         dets.append(Detection(x,y,w,h,label,prob))

#                 engine.process(dets)

#                 cv2.imshow("DEFENDER",frame)

#                 if cv2.waitKey(1)==27:
#                     return

#         except:

#             sock.close()


# if __name__=="__main__":
#     main()







#----------------------------------------------------------------------------------------
# """
# DEFENDER BRIDGE — STABILIZED UNIFIED VERSION
# --------------------------------------------

# Adds stabilization without replacing architecture:

# • Servo update every 0.5 s
# • Frame angle averaging
# • Scaling factor
# • Servo limits enforced
# • Smooth stepping retained
# """

# import argparse
# import socket
# import struct
# import math
# import time
# import threading
# from collections import deque
# from dataclasses import dataclass

# import cv2
# import numpy as np


# # ───────────────── CLI ─────────────────

# parser = argparse.ArgumentParser()

# mode = parser.add_mutually_exclusive_group()
# mode.add_argument("--port", default="COM6")
# mode.add_argument("--esp")

# parser.add_argument("--ip")
# parser.add_argument("--wsl", action="store_true")
# parser.add_argument("--cam", type=int, default=0)

# args = parser.parse_args()

# SERIAL_MODE = args.esp is None

# ENGINE_PORT = 8888

# if args.ip:
#     ENGINE_IP = args.ip
# elif args.wsl:
#     ENGINE_IP = "127.0.0.1"
# else:
#     ENGINE_IP = "100.122.74.118"


# # ───────────────── CAMERA ─────────────────

# FRAME = 416

# HFOV = 62.2
# VFOV = 48.8

# CX = FRAME / 2
# CY = FRAME / 2

# H_RAD_PER_PX = math.radians(HFOV) / FRAME
# V_RAD_PER_PX = math.radians(VFOV) / FRAME


# # ───────────────── SERVO LIMITS ─────────────────

# PAN_HOME = 90
# TILT_HOME = 90

# PAN_MIN = 10
# PAN_MAX = 170

# TILT_MIN = 45
# TILT_MAX = 135


# # ───────────────── STABILIZATION PARAMETERS ─────────────────

# SERVO_UPDATE_INTERVAL = 0.5
# ANGLE_SCALE = 0.8

# MAX_TRACK_H = 18
# MAX_TRACK_V = 15

# SERVO_STEP = 2.5
# SERVO_RATE = 15


# # ───────────────── DATA STRUCTURE ─────────────────

# @dataclass
# class Detection:
#     x: float
#     y: float
#     w: float
#     h: float
#     label: int
#     prob: float

#     @property
#     def cx(self):
#         return self.x + self.w/2

#     @property
#     def cy(self):
#         return self.y + self.h/2

#     @property
#     def area(self):
#         return self.w*self.h


# # ───────────────── KALMAN FILTER ─────────────────

# class Kalman:

#     def __init__(self):

#         self.kf = cv2.KalmanFilter(4,2)

#         self.kf.measurementMatrix = np.array(
#             [[1,0,0,0],
#              [0,1,0,0]], np.float32)

#         self.kf.transitionMatrix = np.array(
#             [[1,0,1,0],
#              [0,1,0,1],
#              [0,0,1,0],
#              [0,0,0,1]], np.float32)

#         self.kf.processNoiseCov = np.eye(4)*0.03

#     def update(self,x,y):

#         m = np.array([[np.float32(x)],
#                       [np.float32(y)]])

#         self.kf.correct(m)

#         p = self.kf.predict()

#         return float(p[0]), float(p[1])


# # ───────────────── SERVO CONTROLLER ─────────────────

# class Servo:

#     def __init__(self):

#         self.target_pan = PAN_HOME
#         self.target_tilt = TILT_HOME

#         self.pan = PAN_HOME
#         self.tilt = TILT_HOME

#         self.lock = threading.Lock()

#     def set_target(self,p,t):

#         with self.lock:

#             self.target_pan = max(PAN_MIN,min(PAN_MAX,p))
#             self.target_tilt = max(TILT_MIN,min(TILT_MAX,t))

#     def step(self):

#         with self.lock:

#             tp = self.target_pan
#             tt = self.target_tilt

#             cp = self.pan
#             ct = self.tilt

#         def move(cur,tgt):

#             diff = tgt-cur

#             if abs(diff)<=SERVO_STEP:
#                 return tgt

#             return cur + math.copysign(SERVO_STEP,diff)

#         cp = move(cp,tp)
#         ct = move(ct,tt)

#         with self.lock:

#             self.pan = cp
#             self.tilt = ct

#         return cp,ct


# # ───────────────── ANGLE CONVERSION ─────────────────

# def pixel_to_angle(px,py):

#     h = math.degrees(math.atan((px-CX)*H_RAD_PER_PX))
#     v = math.degrees(math.atan((py-CY)*V_RAD_PER_PX))

#     return h,v


# # ───────────────── TARGET ENGINE ─────────────────

# class TargetEngine:

#     def __init__(self,servo):

#         self.servo = servo

#         self.kalman = Kalman()

#         self.pan_samples = []
#         self.tilt_samples = []

#         self.last_update = time.time()

#     def process(self,dets):

#         if not dets:

#             self.servo.set_target(PAN_HOME,TILT_HOME)
#             return

#         best = max(dets,key=lambda d:(d.prob,d.area))

#         kx,ky = self.kalman.update(best.cx,best.cy)

#         pan_err, tilt_err = pixel_to_angle(kx,ky)

#         pan_err = max(-MAX_TRACK_H,min(MAX_TRACK_H,pan_err))
#         tilt_err = max(-MAX_TRACK_V,min(MAX_TRACK_V,tilt_err))

#         self.pan_samples.append(pan_err)
#         self.tilt_samples.append(tilt_err)

#         now = time.time()

#         if now - self.last_update < SERVO_UPDATE_INTERVAL:
#             return

#         if len(self.pan_samples)==0:
#             return

#         avg_pan = sum(self.pan_samples)/len(self.pan_samples)
#         avg_tilt = sum(self.tilt_samples)/len(self.tilt_samples)

#         avg_pan *= ANGLE_SCALE
#         avg_tilt *= ANGLE_SCALE

#         pan_target = PAN_HOME + avg_pan
#         tilt_target = TILT_HOME - avg_tilt

#         self.servo.set_target(pan_target,tilt_target)

#         self.pan_samples.clear()
#         self.tilt_samples.clear()

#         self.last_update = now


# # ───────────────── ESP COMMUNICATION ─────────────────

# class ESP:

#     def __init__(self):

#         if SERIAL_MODE:

#             import serial
#             self.ser = serial.Serial(args.port,115200)

#         else:

#             self.sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)

#     def send(self,p,t):

#         if SERIAL_MODE:

#             self.ser.write(struct.pack("<ff",p,t))

#         else:

#             self.sock.sendto(
#                 struct.pack("<ff",p,t),
#                 (args.esp,5005)
#             )


# # ───────────────── NETWORK ─────────────────

# def recvall(sock,n):

#     buf=bytearray()

#     while len(buf)<n:

#         pkt=sock.recv(n-len(buf))

#         if not pkt:
#             return None

#         buf.extend(pkt)

#     return bytes(buf)


# def connect_engine():

#     while True:

#         try:

#             s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)

#             s.connect((ENGINE_IP,ENGINE_PORT))

#             return s

#         except:

#             time.sleep(2)


# # ───────────────── SERVO THREAD ─────────────────

# def servo_thread(servo,esp,stop):

#     interval = 1/SERVO_RATE

#     while not stop.is_set():

#         start = time.time()

#         p,t = servo.step()

#         esp.send(p,t)

#         dt = time.time()-start

#         if dt < interval:
#             time.sleep(interval-dt)


# # ───────────────── MAIN ─────────────────

# def main():

#     cap = cv2.VideoCapture(args.cam)

#     servo = Servo()

#     esp = ESP()

#     engine = TargetEngine(servo)

#     stop = threading.Event()

#     threading.Thread(
#         target=servo_thread,
#         args=(servo,esp,stop),
#         daemon=True
#     ).start()

#     while True:

#         sock = connect_engine()

#         try:

#             while True:

#                 ret,frame = cap.read()

#                 if not ret:
#                     continue

#                 frame = cv2.resize(frame,(FRAME,FRAME))

#                 _,enc = cv2.imencode(".jpg",frame)

#                 data = enc.tobytes()

#                 sock.sendall(struct.pack("<I",len(data))+data)

#                 hdr = recvall(sock,4)

#                 if not hdr:
#                     break

#                 count = struct.unpack("<i",hdr)[0]

#                 dets = []

#                 if count>0:

#                     box_data = recvall(sock,count*24)

#                     for i in range(count):

#                         chunk = box_data[i*24:(i+1)*24]

#                         x,y,w,h,label,prob = struct.unpack("<ffffif",chunk)

#                         dets.append(Detection(x,y,w,h,label,prob))

#                 engine.process(dets)

#                 cv2.imshow("DEFENDER",frame)

#                 if cv2.waitKey(1)==27:
#                     return

#         except:

#             sock.close()


# if __name__=="__main__":
#     main()