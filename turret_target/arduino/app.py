# # import cv2
# # import serial
# # import numpy as np
# # from ultralytics import YOLO
# # import Angles

# # # Load YOLO model
# # model = YOLO("yolov8n.pt")

# # # Camera
# # camera = cv2.VideoCapture(0)
# # camera.set(3,416)
# # camera.set(3,416)

# # # Serial
# # serialcomm = serial.Serial('COM6',9600)
# # serialcomm.timeout = 1

# # frame_center_x = 316
# # frame_center_y = 316

# # # target animals
# # target_classes = ["dog"]

# # while True:

# #     success, img = camera.read()
# #     img = cv2.flip(img, 1)
# #     results = model(img, stream=True)

# #     target_found = False

# #     for r in results:
# #         boxes = r.boxes

# #         for box in boxes:

# #             cls = int(box.cls[0])
# #             conf = float(box.conf[0])

# #             name = model.names[cls]

# #             if name in target_classes and conf > 0.5:

# #                 x1,y1,x2,y2 = map(int, box.xyxy[0])

# #                 w = x2-x1
# #                 h = y2-y1

# #                 cx = x1 + w//2
# #                 cy = y1 + h//2

# #                 # Estimate distance from bbox height
# #                 Z_real = 8000 / h

# #                 X_real = (cx - frame_center_x) * (6.3/h)
# #                 Y_real = (cy - frame_center_y) * (6.3/h)

# #                 angles = Angles.turret(X_real, Y_real, Z_real)
# #                 angles.offsets(0,0,0)
# #                 angles.getAngles()

# #                 servo_x = int(angles.getTheta_x())
# #                 servo_y = int(angles.getTheta_y())

# #                 motorX = "%" + "X" + str(servo_x) + "#"
# #                 motorY = "%" + "Y" + str(servo_y) + "#"

# #                 serialcomm.write(motorX.encode())
# #                 serialcomm.write(motorY.encode())

# #                 # draw tracking
# #                 cv2.rectangle(img,(x1,y1),(x2,y2),(0,255,0),2)
# #                 cv2.circle(img,(cx,cy),5,(0,0,255),-1)

# #                 cv2.putText(img,name,(x1,y1-10),
# #                             cv2.FONT_HERSHEY_SIMPLEX,0.8,(0,255,0),2)

# #                 target_found = True
# #                 break

# #         if target_found:
# #             break

# #     cv2.circle(img,(frame_center_x,frame_center_y),4,(255,0,0),2)

# #     cv2.imshow("Animal Tracking Turret",img)

# #     if cv2.waitKey(1) == 27:
# #         break

# # ---------------------WORKING TEST CODE ABOVE ----------------------------------------------


# import cv2
# import serial
# import requests
# import Angles
# import argparse

# # ---------------- ARGUMENTS ----------------

# parser = argparse.ArgumentParser()

# parser.add_argument("--wsl", action="store_true",
#                     help="Use localhost engine")

# parser.add_argument("--ip", type=str,
#                     help="Override engine IP")

# args = parser.parse_args()

# PORT = 5000

# # ---------------- ENGINE SELECTION ----------------

# if args.ip:
#     TARGET_IP = args.ip
#     print(f"[*] ENGINE MODE: Custom IP -> {TARGET_IP}:{PORT}")

# elif args.wsl:
#     TARGET_IP = "127.0.0.1"
#     print(f"[*] ENGINE MODE: WSL Local -> {TARGET_IP}:{PORT}")

# else:
#     TARGET_IP = "100.122.74.118"
#     print(f"[*] ENGINE MODE: Raspberry Pi -> {TARGET_IP}:{PORT}")

# BASE_URL = f"http://{TARGET_IP}:{PORT}"

# STREAM_URL = BASE_URL + "/stream"
# DATA_URL = BASE_URL + "/data"

# # ---------------- SERIAL ----------------

# serialcomm = serial.Serial("COM6",9600)
# serialcomm.timeout = 1

# # ---------------- CAMERA STREAM ----------------

# camera = cv2.VideoCapture(STREAM_URL)

# FRAME_W = 416
# FRAME_H = 416

# frame_center_x = FRAME_W // 2
# frame_center_y = FRAME_H // 2

# # ---------------- CLASS MAP ----------------

# classes = ["buffalo","elephant","rhino","zebra"]
# target_classes = ["elephant"]

# # ---------------- SERVO SMOOTHING ----------------

# smooth_factor = 0.2
# servo_x_prev = 90
# servo_y_prev = 90

# # ---------------- TARGET MEMORY ----------------

# last_target = None
# lost_frames = 0
# MAX_LOST = 5

# # ---------------- MAIN LOOP ----------------

# while True:

#     success, img = camera.read()

#     if not success:
#         continue

#     target_found = False

#     try:
#         data = requests.get(DATA_URL, timeout=0.1).json()
#     except:
#         data = None

#     if data and "boxes" in data:

#         for obj in data["boxes"]:

#             label = obj["label"]
#             conf = obj["prob"]

#             if conf < 0.5:
#                 continue

#             name = classes[label]

#             if name not in target_classes:
#                 continue

#             x = obj["x"]
#             y = obj["y"]
#             w = obj["w"]
#             h = obj["h"]

#             if h <= 0:
#                 continue

#             x1 = int(x)
#             y1 = int(y)
#             x2 = int(x + w)
#             y2 = int(y + h)

#             cx = x1 + w//2
#             cy = y1 + h//2

#             # distance estimate
#             Z_real = 8000 / h

#             X_real = (cx - frame_center_x) * (6.3/h)
#             Y_real = (cy - frame_center_y) * (6.3/h)

#             angles = Angles.turret(X_real,Y_real,Z_real)
#             angles.offsets(0,0,0)
#             angles.getAngles()

#             servo_x = int(angles.getTheta_x())
#             servo_y = int(angles.getTheta_y())

#             # ---------- SMOOTHING ----------

#             servo_x = int(servo_x_prev*(1-smooth_factor) + servo_x*smooth_factor)
#             servo_y = int(servo_y_prev*(1-smooth_factor) + servo_y*smooth_factor)

#             servo_x_prev = servo_x
#             servo_y_prev = servo_y

#             # ---------- SERIAL ----------

#             motorX = "%X" + str(servo_x) + "#"
#             motorY = "%Y" + str(servo_y) + "#"

#             serialcomm.write(motorX.encode())
#             serialcomm.write(motorY.encode())

#             # ---------- VISUAL ----------

#             cv2.rectangle(img,(x1,y1),(x2,y2),(0,255,0),2)
#             cv2.circle(img,(cx,cy),5,(0,0,255),-1)

#             cv2.putText(img,
#                         f"{name} {conf:.2f}",
#                         (x1,y1-10),
#                         cv2.FONT_HERSHEY_SIMPLEX,
#                         0.7,
#                         (0,255,0),
#                         2)

#             last_target = (cx,cy)
#             lost_frames = 0
#             target_found = True

#             break

#     # ---------- TARGET MEMORY ----------

#     if not target_found and last_target is not None:

#         lost_frames += 1

#         if lost_frames < MAX_LOST:

#             cx,cy = last_target

#             cv2.circle(img,(cx,cy),5,(0,255,255),-1)
#             cv2.putText(img,"tracking memory",
#                         (cx+10,cy),
#                         cv2.FONT_HERSHEY_SIMPLEX,
#                         0.5,
#                         (0,255,255),
#                         1)

#         else:
#             last_target = None

#     # center crosshair
#     cv2.circle(img,(frame_center_x,frame_center_y),4,(255,0,0),2)

#     cv2.imshow("Animal Tracking Turret",img)

#     if cv2.waitKey(1) == 27:
#         break

# camera.release()
# cv2.destroyAllWindows()

import cv2
import serial
import requests
import Angles
import argparse

# ---------------- ARGUMENTS ----------------

parser = argparse.ArgumentParser()
parser.add_argument("--wsl", action="store_true")
parser.add_argument("--ip", type=str)

args = parser.parse_args()

PORT = 5000

# ---------------- AIMING SCALE ----------------

GAIN_X = 2.5   # horizontal sensitivity
GAIN_Y = 2.0   # vertical sensitivity

ANGLE_GAIN = 2 # POST ANGLE CALCULATION 

# ---------------- ENGINE SELECT ----------------

if args.ip:
    TARGET_IP = args.ip
    print(f"[ENGINE] OK  -> Custom IP {TARGET_IP}:{PORT}")

elif args.wsl:
    TARGET_IP = "127.0.0.1"
    print(f"[ENGINE] OK  -> WSL Local {TARGET_IP}:{PORT}")

else:
    TARGET_IP = "100.122.74.118"
    print(f"[ENGINE] OK  -> Raspberry Pi {TARGET_IP}:{PORT}")

BASE_URL = f"http://{TARGET_IP}:{PORT}"

STREAM_URL = BASE_URL + "/stream"
DATA_URL = BASE_URL + "/data"

# ---------------- SERIAL ----------------

try:
    serialcomm = serial.Serial("COM6",9600,timeout=1)
    print("[SERIAL] OK  -> COM6 opened")
except Exception as e:
    print("[SERIAL] FAIL ->",e)
    exit()

# ---------------- STREAM ----------------

camera = cv2.VideoCapture(STREAM_URL)

if camera.isOpened():
    print("[STREAM] OK  -> Video stream connected")
else:
    print("[STREAM] FAIL -> Stream connection failed")
    exit()

FRAME_W = 416
FRAME_H = 416

frame_center_x = FRAME_W // 2
frame_center_y = FRAME_H // 2

# ---------------- CLASS MAP ----------------

classes = ["buffalo","elephant","rhino","zebra"]
target_classes = classes

# ---------------- SMOOTHING ----------------

smooth_factor = 0.2
servo_x_prev = 90
servo_y_prev = 90

# ---------------- UTILITY ----------------

def clamp(val, minimum, maximum):
    return max(minimum, min(val, maximum))



# ---------------- MAIN LOOP ----------------

while True:

    success, img = camera.read()
    

    if not success or img is None:
        print("[FRAME] FAIL -> Frame capture failed")
        continue

    # img = cv2.flip(img, 1)
    print("[FRAME] OK")

    # ---------------- FETCH DATA ----------------

    try:
        response = requests.get(DATA_URL,timeout=0.1)
        data = response.json()
        print("[DATA FETCH] OK")
    except:
        print("[DATA FETCH] FAIL")
        continue

    # ---------------- PARSE JSON ----------------

    if "boxes" not in data:
        print("[JSON PARSE] FAIL -> 'boxes' missing")
        continue

    print("[JSON PARSE] OK")

    detection_found = False

    # ---------------- PROCESS DETECTIONS ----------------

    for obj in data["boxes"]:

        try:

            label = int(obj["label"])
            conf = float(obj["prob"])

        except:
            continue

        if conf < 0.5:
            continue

        if label >= len(classes):
            continue

        name = classes[label]

        if name not in target_classes:
            continue

        detection_found = True
        print(f"[TARGET] OK -> {name} {conf:.2f}")

        try:

            x = float(obj["x"])
            y = float(obj["y"])
            w = float(obj["w"])
            h = float(obj["h"])

        except:
            print("[BBOX] FAIL -> invalid values")
            continue

        if h <= 0:
            print("[BBOX] FAIL -> invalid height")
            continue

        x1 = int(x)
        y1 = int(y)
        x2 = int(x + w)
        y2 = int(y + h)

        cx = int(x + w/2)
        cy = int(y + h/2)

        # ---------------- ANGLE CALCULATION ----------------

        try:

            # Z_real = 8000 / h
            # X_real = (cx-frame_center_x)*(6.3/h)
            # Y_real = (cy-frame_center_y)*(6.3/h)

            Z_real = 8000 / h

            dx = cx - frame_center_x
            dy = cy - frame_center_y

            X_real = dx * (6.3/h) * GAIN_X
            Y_real = dy * (6.3/h) * GAIN_Y

            angles = Angles.turret(X_real,Y_real,Z_real)
            angles.offsets(0,0,0)
            angles.getAngles()

            # servo_x = int(angles.getTheta_x())
            # servo_y = int(angles.getTheta_y())
            

            servo_x = int(90 + (angles.getTheta_x() - 90) * ANGLE_GAIN)
            servo_y = int(90 + (angles.getTheta_y() - 90) * ANGLE_GAIN)

            print(f"[ANGLE] OK -> X:{servo_x} Y:{servo_y}")

        except Exception as e:
            print("[ANGLE] FAIL ->",e)
            continue

        # ---------------- SMOOTH ----------------

        servo_x = int(servo_x_prev*(1-smooth_factor) + servo_x*smooth_factor)
        servo_y = int(servo_y_prev*(1-smooth_factor) + servo_y*smooth_factor)

        servo_x_prev = servo_x
        servo_y_prev = servo_y

        # servo safety clamp
        servo_x = clamp(servo_x,0,180)
        servo_y = clamp(servo_y,0,180)

        print(f"[SMOOTH] OK -> X:{servo_x} Y:{servo_y}")

        # ---------------- SERIAL SEND ----------------

        try:

            motorX = f"%X{servo_x}#"
            motorY = f"%Y{servo_y}#"

            serialcomm.write(motorX.encode())
            serialcomm.write(motorY.encode())

            print(f"[SERIAL SEND] OK -> {motorX} {motorY}")

        except Exception as e:
            print("[SERIAL SEND] FAIL ->",e)

        # ---------------- VISUAL ----------------

        cv2.rectangle(img,(x1,y1),(x2,y2),(0,255,0),2)

        cv2.circle(img,(int(cx),int(cy)),5,(0,0,255),-1)

        cv2.putText(img,name,(x1,y1-10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0,255,0),
                    2)

        break

    if not detection_found:
        print("[TARGET] NONE")

    # draw frame center
    cv2.circle(img,(frame_center_x,frame_center_y),4,(255,0,0),2)

    cv2.imshow("Animal Tracking Turret",img)

    if cv2.waitKey(1)==27:
        break

camera.release()
cv2.destroyAllWindows()