# # """
# # SERIAL TEST SENDER
# # ==================
# # Replaces UDP in the bridge for USB testing.
# # Sends the same 9-byte packet the ESP32 expects:
# #   [float32 pan][float32 tilt][uint8 beep]

# # Run:
# #   python serial_test_sender.py --port COM6
# #   python serial_test_sender.py --port COM6 --pan 120 --tilt 60 --beep

# # Or interactive mode (no args) — type angles manually.
# # """

# # import argparse
# # import struct
# # import time
# # import serial

# # parser = argparse.ArgumentParser()
# # parser.add_argument('--port', type=str, default='COM6',  help='Serial port (default COM6)')
# # parser.add_argument('--baud', type=int, default=115200,  help='Baud rate (default 115200)')
# # parser.add_argument('--pan',  type=float, default=None,  help='Pan angle to send once and exit')
# # parser.add_argument('--tilt', type=float, default=None,  help='Tilt angle to send once and exit')
# # parser.add_argument('--beep', action='store_true',       help='Set beep flag')
# # args = parser.parse_args()

# # def send(ser, pan, tilt, beep=0):
# #     pkt = struct.pack('<ffB', float(pan), float(tilt), int(bool(beep)))
# #     ser.write(pkt)
# #     time.sleep(0.05)
# #     resp = ser.read_all().decode(errors='ignore').strip()
# #     if resp:
# #         print(f"  ESP32: {resp}")

# # print(f"[SERIAL] opening {args.port} at {args.baud} baud...")
# # ser = serial.Serial(args.port, args.baud, timeout=1)
# # time.sleep(1.5)   # let ESP32 boot
# # print(f"[SERIAL] connected\n")

# # # Flush any boot messages
# # ser.read_all()

# # if args.pan is not None and args.tilt is not None:
# #     # One-shot mode
# #     print(f"Sending PAN={args.pan}  TILT={args.tilt}  BEEP={int(args.beep)}")
# #     send(ser, args.pan, args.tilt, args.beep)
# #     ser.close()
# # else:
# #     # Interactive mode
# #     print("Interactive mode — enter:  pan tilt  (e.g.  120 60)")
# #     print("Add 'b' for beep:          120 60 b")
# #     print("Type 'home' to home servos, 'q' to quit\n")

# #     while True:
# #         try:
# #             raw = input("pan tilt [b] > ").strip().lower()
# #             if raw == 'q':
# #                 break
# #             if raw == 'home':
# #                 send(ser, 90, 90)
# #                 print("  homed")
# #                 continue

# #             parts = raw.split()
# #             if len(parts) < 2:
# #                 print("  need at least two numbers")
# #                 continue

# #             pan  = float(parts[0])
# #             tilt = float(parts[1])
# #             beep = len(parts) > 2 and parts[2] == 'b'
# #             send(ser, pan, tilt, beep)

# #         except ValueError:
# #             print("  invalid input")
# #         except KeyboardInterrupt:
# #             break

# #     send(ser, 90, 90)   # home on exit
# #     ser.close()
# #     print("bye")

# """
# SCAN SENDER
# ===========
# Sends pan/tilt angles over Serial step by step,
# mimicking the same sweep the ESP32 does in scan mode.
# Use this to test servo movement without needing the full bridge.

# Run:
#   python scan_sender.py --port COM6
#   python scan_sender.py --port COM6 --step 2 --delay 30
#   python scan_sender.py --port COM6 --pan-only
#   python scan_sender.py --port COM6 --tilt-only
# """

# import argparse
# import struct
# import time
# import serial

# parser = argparse.ArgumentParser(description="Scan mode serial sender")
# parser.add_argument('--port',      type=str,   default='COM6', help='Serial port')
# parser.add_argument('--baud',      type=int,   default=115200, help='Baud rate')
# parser.add_argument('--step',      type=float, default=1.0,    help='Degrees per step (default 1)')
# parser.add_argument('--delay',     type=float, default=20.0,   help='ms between steps (default 20)')
# parser.add_argument('--pan-min',   type=float, default=10.0,   help='Pan minimum (default 10)')
# parser.add_argument('--pan-max',   type=float, default=170.0,  help='Pan maximum (default 170)')
# parser.add_argument('--tilt-min',  type=float, default=10.0,   help='Tilt minimum (default 10)')
# parser.add_argument('--tilt-max',  type=float, default=170.0,  help='Tilt maximum (default 170)')
# parser.add_argument('--pan-only',  action='store_true',        help='Only sweep pan, hold tilt at 90')
# parser.add_argument('--tilt-only', action='store_true',        help='Only sweep tilt, hold pan at 90')
# args = parser.parse_args()

# def send(ser, pan, tilt, beep=0):
#     pkt = struct.pack('<ffB', float(pan), float(tilt), int(beep))
#     ser.write(pkt)

# # ── Open port ────────────────────────────────────────────────────────────────
# print(f"[SERIAL] opening {args.port} at {args.baud} baud...")
# ser = serial.Serial(args.port, args.baud, timeout=0.1)
# time.sleep(1.5)
# ser.read_all()   # flush boot messages
# print(f"[SERIAL] connected")
# print(f"[SCAN]   step={args.step}°  delay={args.delay}ms  "
#       f"pan={args.pan_min}-{args.pan_max}  tilt={args.tilt_min}-{args.tilt_max}")
# print(f"[INFO]   Ctrl+C to stop and home servos\n")

# # ── Scan state ────────────────────────────────────────────────────────────────
# pan      = 90.0
# tilt     = 90.0
# pan_dir  =  1
# tilt_dir =  1
# tilt_ctr =  0
# step_count = 0

# try:
#     while True:
#         # ── Advance pan ───────────────────────────────────────────────────────
#         if not args.tilt_only:
#             pan += pan_dir * args.step
#             if pan >= args.pan_max: pan = args.pan_max; pan_dir = -1
#             if pan <= args.pan_min: pan = args.pan_min; pan_dir =  1
#         else:
#             pan = 90.0

#         # ── Advance tilt at half pan speed ────────────────────────────────────
#         if not args.pan_only:
#             tilt_ctr += 1
#             if tilt_ctr % 2 == 0:
#                 tilt += tilt_dir * args.step
#                 if tilt >= args.tilt_max: tilt = args.tilt_max; tilt_dir = -1
#                 if tilt <= args.tilt_min: tilt = args.tilt_min; tilt_dir =  1
#         else:
#             tilt = 90.0

#         send(ser, pan, tilt)

#         # ── Print every 10 steps so terminal isn't flooded ───────────────────
#         step_count += 1
#         if step_count % 10 == 0:
#             direction = "→" if pan_dir == 1 else "←"
#             tilt_sym  = "↓" if tilt_dir == 1 else "↑"
#             print(f"  PAN {pan:6.1f}° {direction}   TILT {tilt:6.1f}° {tilt_sym}   step {step_count}")

#         # ── Read any echo from ESP32 ──────────────────────────────────────────
#         resp = ser.read_all().decode(errors='ignore').strip()
#         if resp:
#             print(f"  ESP32: {resp}")

#         time.sleep(args.delay / 1000.0)

# except KeyboardInterrupt:
#     print("\n[STOP] homing servos...")
#     send(ser, 90, 90)
#     time.sleep(0.2)
#     ser.close()
#     print("[DONE]")

"""
SMOOTH SENDER
=============
Sends target angles to the ESP32 over Serial.
ESP32 handles all the smooth movement internally.
This sender just fires the destination — not the path.

Run:
  python smooth_sender.py --port COM6

Commands (type and press Enter):
  90 90          → pan=90  tilt=90
  160 40         → pan=160 tilt=40  (ESP32 glides there smoothly)
  160 40 b       → same + beep
  home           → back to 90 90
  scan           → cycle through corners automatically
  q              → quit and home
"""

import argparse
import struct
import time
import serial

parser = argparse.ArgumentParser()
parser.add_argument('--port', type=str, default='COM6')
parser.add_argument('--baud', type=int, default=115200)
args = parser.parse_args()

def send(ser, pan, tilt, beep=0):
    pan  = max(20, min(160, pan))
    tilt = max(40, min(140, tilt))
    ser.write(struct.pack('<ffB', float(pan), float(tilt), int(beep)))
    time.sleep(0.05)
    resp = ser.read_all().decode(errors='ignore').strip()
    if resp:
        for line in resp.splitlines():
            print(f"  ESP32: {line}")

print(f"[SERIAL] opening {args.port}...")
ser = serial.Serial(args.port, args.baud, timeout=0.1)
time.sleep(1.5)
ser.read_all()
print("[SERIAL] connected\n")
print("Commands:  pan tilt        e.g.  160 40")
print("           pan tilt b      e.g.  160 40 b  (with beep)")
print("           home            → 90 90")
print("           scan            → sweep corners")
print("           q               → quit\n")

CORNERS = [
    (20,  40),   # top-left
    (160, 40),   # top-right
    (160, 140),  # bottom-right
    (20,  140),  # bottom-left
]

while True:
    try:
        raw = input("pan tilt > ").strip().lower()

        if raw == 'q':
            break

        elif raw == 'home':
            send(ser, 90, 90)
            print("  → homed to 90 90")

        elif raw == 'scan':
            print("  scanning corners — press Ctrl+C to stop")
            try:
                while True:
                    for pan, tilt in CORNERS:
                        send(ser, pan, tilt)
                        print(f"  → corner {pan} {tilt}")
                        time.sleep(2.0)   # wait for servo to arrive
            except KeyboardInterrupt:
                print("  scan stopped")

        else:
            parts = raw.split()
            if len(parts) < 2:
                print("  need: pan tilt  (e.g. 120 90)")
                continue
            pan  = float(parts[0])
            tilt = float(parts[1])
            beep = len(parts) > 2 and parts[2] == 'b'
            send(ser, pan, tilt, beep)
            print(f"  → sent target pan={pan}  tilt={tilt}  beep={int(beep)}")

    except ValueError:
        print("  invalid — enter two numbers e.g.  120 90")
    except KeyboardInterrupt:
        break

print("\n[EXIT] homing...")
send(ser, 90, 90)
time.sleep(0.5)
ser.close()
print("[DONE]")