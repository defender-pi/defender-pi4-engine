# # import cv2
# # import numpy as np
# # from collections import deque

# # # ===== PTZ PARAMETERS =====
# # servo_angle = 90
# # servo_speed = 0

# # Kp = 0.002          # position to speed conversion
# # max_speed = 2.0     # degrees per frame
# # acceleration = 0.2  # smoothing factor
# # dead_zone = 20

# # error_buffer = deque(maxlen=5)

# # cap = cv2.VideoCapture(0)

# # ret, prev_frame = cap.read()
# # prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
# # prev_gray = cv2.GaussianBlur(prev_gray, (21, 21), 0)

# # while True:
# #     ret, frame = cap.read()
# #     if not ret:
# #         break

# #     h, w = frame.shape[:2]
# #     frame_center_x = w // 2

# #     gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
# #     gray = cv2.GaussianBlur(gray, (21, 21), 0)

# #     diff = cv2.absdiff(prev_gray, gray)
# #     thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)[1]
# #     thresh = cv2.dilate(thresh, None, iterations=2)

# #     contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

# #     if contours:
# #         largest = max(contours, key=cv2.contourArea)

# #         if cv2.contourArea(largest) > 1500:
# #             x, y, ww, hh = cv2.boundingRect(largest)
# #             cx = x + ww // 2

# #             cv2.rectangle(frame, (x, y), (x+ww, y+hh), (0, 255, 0), 2)
# #             cv2.circle(frame, (cx, y+hh//2), 5, (0, 0, 255), -1)

# #             error = cx - frame_center_x
# #             error_buffer.append(error)
# #             avg_error = sum(error_buffer) / len(error_buffer)

# #             if abs(avg_error) < dead_zone:
# #                 target_speed = 0
# #             else:
# #                 target_speed = Kp * avg_error

# #             # Limit maximum speed
# #             target_speed = max(-max_speed, min(max_speed, target_speed))

# #             # Smooth acceleration
# #             servo_speed += acceleration * (target_speed - servo_speed)

# #     else:
# #         # If no object, slowly stop
# #         servo_speed *= 0.9

# #     servo_angle += servo_speed
# #     servo_angle = max(10, min(170, servo_angle))

# #     print(f"Angle: {servo_angle:.2f} | Speed: {servo_speed:.2f}")

# #     cv2.line(frame, (frame_center_x, 0), (frame_center_x, h), (255, 0, 0), 2)

# #     cv2.imshow("PTZ Style Tracking", frame)
# #     cv2.imshow("Threshold", thresh)

# #     prev_gray = gray

# #     if cv2.waitKey(1) & 0xFF == ord('q'):
# #         break

# # cap.release()
# # cv2.destroyAllWindows()


# # import cv2
# # import numpy as np
# # from collections import deque

# # # =============================
# # # PTZ CONTROL PARAMETERS
# # # =============================
# # servo_angle = 90
# # servo_speed = 0

# # Kp = 0.002
# # max_speed = 2.0
# # acceleration = 0.2
# # dead_zone = 25

# # error_buffer = deque(maxlen=5)

# # # =============================
# # # MOTION FILTER PARAMETERS
# # # =============================
# # MIN_AREA = 3000              # Ignore small wind noise
# # PERSISTENCE_FRAMES = 5       # Object must exist N frames

# # detection_counter = 0
# # object_locked = False

# # # =============================
# # # CAMERA
# # # =============================
# # cap = cv2.VideoCapture(0)

# # # Background subtractor (better than frame diff)
# # fgbg = cv2.createBackgroundSubtractorMOG2(
# #     history=500,
# #     varThreshold=25,
# #     detectShadows=True
# # )

# # while True:
# #     ret, frame = cap.read()
# #     if not ret:
# #         break

# #     h, w = frame.shape[:2]
# #     frame_center_x = w // 2

# #     fgmask = fgbg.apply(frame)

# #     # Remove shadows (gray = 127)
# #     _, fgmask = cv2.threshold(fgmask, 200, 255, cv2.THRESH_BINARY)

# #     # Clean noise
# #     kernel = np.ones((5, 5), np.uint8)
# #     fgmask = cv2.morphologyEx(fgmask, cv2.MORPH_OPEN, kernel)
# #     fgmask = cv2.dilate(fgmask, kernel, iterations=2)

# #     contours, _ = cv2.findContours(
# #         fgmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
# #     )

# #     valid_contours = [
# #         c for c in contours if cv2.contourArea(c) > MIN_AREA
# #     ]

# #     if valid_contours:
# #         largest = max(valid_contours, key=cv2.contourArea)

# #         detection_counter += 1

# #         if detection_counter >= PERSISTENCE_FRAMES:
# #             object_locked = True

# #         if object_locked:
# #             x, y, ww, hh = cv2.boundingRect(largest)
# #             cx = x + ww // 2

# #             cv2.rectangle(frame, (x, y), (x+ww, y+hh), (0, 255, 0), 2)
# #             cv2.circle(frame, (cx, y+hh//2), 5, (0, 0, 255), -1)

# #             error = cx - frame_center_x
# #             error_buffer.append(error)
# #             avg_error = sum(error_buffer) / len(error_buffer)

# #             if abs(avg_error) < dead_zone:
# #                 target_speed = 0
# #             else:
# #                 target_speed = Kp * avg_error

# #             target_speed = max(-max_speed, min(max_speed, target_speed))

# #             servo_speed += acceleration * (target_speed - servo_speed)

# #     else:
# #         detection_counter = 0
# #         object_locked = False
# #         servo_speed *= 0.9  # smooth stop

# #     servo_angle += servo_speed
# #     servo_angle = max(10, min(170, servo_angle))

# #     print(f"Angle: {servo_angle:.2f} | Speed: {servo_speed:.2f} | Locked: {object_locked}")

# #     # Draw center line
# #     cv2.line(frame, (frame_center_x, 0), (frame_center_x, h), (255, 0, 0), 2)

# #     cv2.imshow("Stable Motion Tracking", frame)
# #     cv2.imshow("Foreground Mask", fgmask)

# #     if cv2.waitKey(1) & 0xFF == ord('q'):
# #         break

# # cap.release()
# # cv2.destroyAllWindows()

# # import cv2
# # import numpy as np
# # from collections import deque

# # # =============================
# # # PTZ CONTROL PARAMETERS
# # # =============================
# # servo_angle = 90
# # servo_speed = 0

# # Kp = 0.002
# # max_speed = 2.0
# # acceleration = 0.2
# # dead_zone = 25

# # error_buffer = deque(maxlen=5)

# # # =============================
# # # MOTION FILTER PARAMETERS
# # # =============================
# # MIN_AREA = 3000
# # PERSISTENCE_FRAMES = 5

# # detection_counter = 0
# # object_locked = False

# # # For safe printing
# # avg_error = 0
# # frame_counter = 0

# # # =============================
# # # CAMERA
# # # =============================
# # cap = cv2.VideoCapture(0)

# # fgbg = cv2.createBackgroundSubtractorMOG2(
# #     history=500,
# #     varThreshold=25,
# #     detectShadows=True
# # )

# # while True:
# #     ret, frame = cap.read()
# #     if not ret:
# #         break

# #     h, w = frame.shape[:2]
# #     frame_center_x = w // 2

# #     fgmask = fgbg.apply(frame)

# #     # Remove shadows
# #     _, fgmask = cv2.threshold(fgmask, 200, 255, cv2.THRESH_BINARY)

# #     kernel = np.ones((5, 5), np.uint8)
# #     fgmask = cv2.morphologyEx(fgmask, cv2.MORPH_OPEN, kernel)
# #     fgmask = cv2.dilate(fgmask, kernel, iterations=2)

# #     contours, _ = cv2.findContours(
# #         fgmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
# #     )

# #     valid_contours = [
# #         c for c in contours if cv2.contourArea(c) > MIN_AREA
# #     ]

# #     if valid_contours:
# #         largest = max(valid_contours, key=cv2.contourArea)

# #         detection_counter += 1

# #         if detection_counter >= PERSISTENCE_FRAMES:
# #             object_locked = True

# #         if object_locked:
# #             x, y, ww, hh = cv2.boundingRect(largest)
# #             cx = x + ww // 2

# #             cv2.rectangle(frame, (x, y), (x+ww, y+hh), (0, 255, 0), 2)
# #             cv2.circle(frame, (cx, y+hh//2), 5, (0, 0, 255), -1)

# #             error = cx - frame_center_x
# #             error_buffer.append(error)

# #             avg_error = sum(error_buffer) / len(error_buffer)

# #             if abs(avg_error) < dead_zone:
# #                 target_speed = 0
# #             else:
# #                 target_speed = Kp * avg_error

# #             target_speed = max(-max_speed, min(max_speed, target_speed))

# #             servo_speed += acceleration * (target_speed - servo_speed)

# #     else:
# #         detection_counter = 0
# #         object_locked = False
# #         servo_speed *= 0.9
# #         avg_error = 0

# #     servo_angle += servo_speed
# #     servo_angle = max(10, min(170, servo_angle))

# #     # =============================
# #     # DEBUG PRINT (every 10 frames)
# #     # =============================
# #     frame_counter += 1
# #     if frame_counter % 10 == 0:
# #         print(
# #             f"Angle: {servo_angle:6.2f} | "
# #             f"Speed: {servo_speed:6.3f} | "
# #             f"Error(px): {avg_error:7.2f} | "
# #             f"Locked: {object_locked}"
# #         )

# #     cv2.line(frame, (frame_center_x, 0), (frame_center_x, h), (255, 0, 0), 2)

# #     cv2.imshow("Stable Motion Tracking", frame)
# #     cv2.imshow("Foreground Mask", fgmask)

# #     if cv2.waitKey(1) & 0xFF == ord('q'):
# #         break

# # cap.release()
# # cv2.destroyAllWindows()
# # tested ---------------------------------------------------------------------------------------------------
# # import cv2
# # import numpy as np
# # import serial
# # import time
# # from collections import deque

# # # =============================
# # # SERIAL CONNECTION
# # # =============================
# # ser = serial.Serial("COM5",115200,timeout=1)   # change COM port
# # time.sleep(2)

# # # =============================
# # # PTZ CONTROL PARAMETERS
# # # =============================
# # servo_angle = 90
# # servo_speed = 0

# # Kp = 0.002
# # max_speed = 2.0
# # acceleration = 0.2
# # dead_zone = 25

# # error_buffer = deque(maxlen=5)

# # # =============================
# # # MOTION FILTER PARAMETERS
# # # =============================
# # MIN_AREA = 3000
# # PERSISTENCE_FRAMES = 5

# # detection_counter = 0
# # object_locked = False

# # avg_error = 0
# # frame_counter = 0

# # # =============================
# # # CAMERA
# # # =============================
# # cap = cv2.VideoCapture(0)

# # fgbg = cv2.createBackgroundSubtractorMOG2(
# #     history=500,
# #     varThreshold=25,
# #     detectShadows=True
# # )

# # while True:

# #     ret, frame = cap.read()
# #     if not ret:
# #         break

# #     h, w = frame.shape[:2]
# #     frame_center_x = w // 2

# #     fgmask = fgbg.apply(frame)

# #     # remove shadows
# #     _, fgmask = cv2.threshold(fgmask,200,255,cv2.THRESH_BINARY)

# #     kernel = np.ones((5,5),np.uint8)
# #     fgmask = cv2.morphologyEx(fgmask,cv2.MORPH_OPEN,kernel)
# #     fgmask = cv2.dilate(fgmask,kernel,iterations=2)

# #     contours,_ = cv2.findContours(
# #         fgmask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE
# #     )

# #     valid_contours = [
# #         c for c in contours if cv2.contourArea(c) > MIN_AREA
# #     ]

# #     if valid_contours:

# #         largest = max(valid_contours,key=cv2.contourArea)

# #         detection_counter += 1

# #         if detection_counter >= PERSISTENCE_FRAMES:
# #             object_locked = True

# #         if object_locked:

# #             x,y,ww,hh = cv2.boundingRect(largest)
# #             cx = x + ww//2

# #             cv2.rectangle(frame,(x,y),(x+ww,y+hh),(0,255,0),2)
# #             cv2.circle(frame,(cx,y+hh//2),5,(0,0,255),-1)

# #             error = cx - frame_center_x
# #             error_buffer.append(error)

# #             avg_error = sum(error_buffer)/len(error_buffer)

# #             if abs(avg_error) < dead_zone:
# #                 target_speed = 0
# #             else:
# #                 target_speed = Kp * avg_error

# #             target_speed = max(-max_speed,min(max_speed,target_speed))

# #             servo_speed += acceleration * (target_speed-servo_speed)

# #     else:

# #         detection_counter = 0
# #         object_locked = False
# #         servo_speed *= 0.9
# #         avg_error = 0

# #     servo_angle += servo_speed
# #     servo_angle = max(10,min(170,servo_angle))

# #     # =============================
# #     # SEND ANGLE TO ESP32
# #     # =============================
# #     send_angle = int(servo_angle)

# #     try:
# #         ser.write((str(send_angle)+"\n").encode())
# #     except:
# #         pass

# #     # =============================
# #     # DEBUG PRINT
# #     # =============================
# #     frame_counter += 1

# #     if frame_counter % 10 == 0:

# #         print(
# #             f"Angle:{servo_angle:6.2f} "
# #             f"Speed:{servo_speed:6.3f} "
# #             f"Error:{avg_error:7.2f} "
# #             f"Locked:{object_locked}"
# #         )

# #     cv2.line(frame,(frame_center_x,0),(frame_center_x,h),(255,0,0),2)

# #     cv2.imshow("Tracking",frame)
# #     cv2.imshow("Foreground",fgmask)

# #     if cv2.waitKey(1) & 0xFF == ord("q"):
# #         break

# # cap.release()
# # cv2.destroyAllWindows()

# # import cv2
# # import numpy as np
# # import serial
# # import time
# # from collections import deque

# # # =============================
# # # SERIAL
# # # =============================
# # ser = serial.Serial("COM5",115200,timeout=1)
# # time.sleep(2)
# # ser.reset_input_buffer()

# # # =============================
# # # CONTROL PARAMETERS
# # # =============================
# # servo_angle = 90
# # servo_speed = 0

# # Kp = 0.006
# # max_speed = 5.0
# # acceleration = 0.45
# # dead_zone = 10

# # error_buffer = deque(maxlen=2)

# # # =============================
# # # MOTION FILTER
# # # =============================
# # MIN_AREA = 3000
# # PERSISTENCE_FRAMES = 5

# # detection_counter = 0
# # object_locked = False

# # frame_counter = 0
# # avg_error = 0

# # # =============================
# # # CAMERA
# # # =============================
# # cap = cv2.VideoCapture(0)

# # fgbg = cv2.createBackgroundSubtractorMOG2(
# #     history=500,
# #     varThreshold=25,
# #     detectShadows=True
# # )

# # while True:

# #     ret, frame = cap.read()
# #     if not ret:
# #         break

# #     h, w = frame.shape[:2]
# #     frame_center_x = w // 2

# #     fgmask = fgbg.apply(frame)

# #     _, fgmask = cv2.threshold(fgmask,200,255,cv2.THRESH_BINARY)

# #     kernel = np.ones((5,5),np.uint8)
# #     fgmask = cv2.morphologyEx(fgmask,cv2.MORPH_OPEN,kernel)
# #     fgmask = cv2.dilate(fgmask,kernel,iterations=2)

# #     contours,_ = cv2.findContours(
# #         fgmask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE
# #     )

# #     valid_contours = [
# #         c for c in contours if cv2.contourArea(c) > MIN_AREA
# #     ]

# #     if valid_contours:

# #         largest = max(valid_contours,key=cv2.contourArea)

# #         detection_counter += 1

# #         if detection_counter >= PERSISTENCE_FRAMES:
# #             object_locked = True

# #         if object_locked:

# #             x,y,ww,hh = cv2.boundingRect(largest)
# #             cx = x + ww//2

# #             cv2.rectangle(frame,(x,y),(x+ww,y+hh),(0,255,0),2)
# #             cv2.circle(frame,(cx,y+hh//2),5,(0,0,255),-1)

# #             # FIXED DIRECTION
# #             error = frame_center_x - cx

# #             error_buffer.append(error)

# #             avg_error = sum(error_buffer)/len(error_buffer)

# #             if abs(avg_error) < dead_zone:
# #                 target_speed = 0
# #             else:
# #                 target_speed = Kp * avg_error

# #             target_speed = max(-max_speed,min(max_speed,target_speed))

# #             servo_speed += acceleration * (target_speed-servo_speed)

# #     else:

# #         detection_counter = 0
# #         object_locked = False
# #         servo_speed *= 0.9
# #         avg_error = 0

# #     servo_angle += servo_speed * 1.8
# #     servo_angle = max(10,min(170,servo_angle))

# #     send_angle = int(servo_angle)

# #     try:
# #         ser.write((str(send_angle)+"\n").encode())
# #     except:
# #         pass

# #     frame_counter += 1

# #     if frame_counter % 10 == 0:
# #         print(
# #             f"Angle:{servo_angle:6.2f} | "
# #             f"Speed:{servo_speed:6.3f} | "
# #             f"Error(px):{avg_error:7.2f} | "
# #             f"Locked:{object_locked}"
# #         )

# #     cv2.line(frame,(frame_center_x,0),(frame_center_x,h),(255,0,0),2)

# #     cv2.imshow("Tracking",frame)
# #     cv2.imshow("Mask",fgmask)

# #     if cv2.waitKey(1) & 0xFF == ord("q"):
# #         break

# # cap.release()
# # cv2.destroyAllWindows()

# import cv2
# import serial
# import time

# # =============================
# # SERIAL
# # =============================
# ser = serial.Serial("COM5",115200)
# time.sleep(2)

# # =============================
# # SERVO SETTINGS
# # =============================
# servo_angle = 90

# Kp = 0.04
# dead_zone = 30
# smooth = 0.7

# # =============================
# # CAMERA
# # =============================
# cap = cv2.VideoCapture(0)

# # face detector
# face_cascade = cv2.CascadeClassifier(
#     cv2.data.haarcascades +
#     "haarcascade_frontalface_default.xml"
# )

# while True:

#     ret, frame = cap.read()
#     if not ret:
#         break

#     h, w = frame.shape[:2]
#     center_x = w // 2

#     gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)

#     faces = face_cascade.detectMultiScale(
#         gray,
#         scaleFactor=1.2,
#         minNeighbors=5,
#         minSize=(40,40)
#     )

#     if len(faces) > 0:

#         (x,y,fw,fh) = faces[0]

#         cx = x + fw//2

#         error = center_x - cx

#         if abs(error) > dead_zone:

#             correction = Kp * error

#             servo_angle = servo_angle * smooth + (servo_angle + correction) * (1-smooth)

#         servo_angle = max(10,min(170,servo_angle))

#         ser.write((str(int(servo_angle))+"\n").encode())

#         cv2.rectangle(frame,(x,y),(x+fw,y+fh),(0,255,0),2)
#         cv2.circle(frame,(cx,y+fh//2),5,(0,0,255),-1)

#     cv2.line(frame,(center_x,0),(center_x,h),(255,0,0),2)

#     cv2.imshow("Face Tracker",frame)

#     if cv2.waitKey(1) & 0xFF == ord("q"):
#         break

# cap.release()
# cv2.destroyAllWindows()

import cv2
import numpy as np
import serial
import time

ser = serial.Serial("COM5",115200)
time.sleep(2)

servo_angle = 90

gain = 0.8        # tracking sensitivity
dead_zone = 0.03  # normalized center tolerance

cap = cv2.VideoCapture(0)

fgbg = cv2.createBackgroundSubtractorMOG2(
    history=500,
    varThreshold=25,
    detectShadows=True
)

while True:

    ret, frame = cap.read()
    if not ret:
        break

    h, w = frame.shape[:2]
    center_x = w // 2

    fgmask = fgbg.apply(frame)

    _, fgmask = cv2.threshold(fgmask,200,255,cv2.THRESH_BINARY)

    kernel = np.ones((5,5),np.uint8)
    fgmask = cv2.morphologyEx(fgmask,cv2.MORPH_OPEN,kernel)
    fgmask = cv2.dilate(fgmask,kernel,iterations=2)

    contours,_ = cv2.findContours(
        fgmask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE
    )

    valid = [c for c in contours if cv2.contourArea(c) > 3000]

    if valid:

        largest = max(valid,key=cv2.contourArea)

        x,y,wc,hc = cv2.boundingRect(largest)
        cx = x + wc//2

        cv2.rectangle(frame,(x,y),(x+wc,y+hc),(0,255,0),2)
        cv2.circle(frame,(cx,y+hc//2),5,(0,0,255),-1)

        error = (cx - center_x) / center_x

        if abs(error) > dead_zone:

            servo_angle += gain * error * 10

        servo_angle = max(10,min(170,servo_angle))

        ser.write((str(int(servo_angle))+"\n").encode())

    cv2.line(frame,(center_x,0),(center_x,h),(255,0,0),2)

    cv2.imshow("Tracking",frame)
    cv2.imshow("Mask",fgmask)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()

