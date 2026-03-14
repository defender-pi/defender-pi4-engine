DEFENDER AI TARGETING SYSTEM

AI-assisted wildlife deterrent targeting system using YOLO inference, laptop webcam, and ESP32-controlled pan-tilt servos.

This system detects animals using a Raspberry Pi inference engine, computes their direction relative to a fixed camera, and then moves a pan-tilt actuator (SG90 servos) using an ESP32.

The camera itself does not move.
The servos aim a deterrent device (light, buzzer, ultrasonic, etc.) toward the detected animal.

System Architecture
Laptop Webcam
      │
      │ capture frames
      ▼
Laptop Bridge Program
      │
      │ TCP
      ▼
Raspberry Pi (YOLO inference)
      │
      │ bounding boxes
      ▼
Laptop Bridge Program
      │
      │ compute direction
      ▼
Servo Planner
      │
      │ UDP commands
      ▼
ESP32
      │
      ▼
Pan-Tilt SG90 Servos
Components
Laptop

Runs the bridge program.

Responsibilities:

Capture webcam frames

Send frames to Pi inference engine

Receive bounding boxes

Compute target direction

Smooth servo motion

Send servo commands to ESP32

Display visual HUD

Raspberry Pi

Runs the YOLO inference engine.

Responsibilities:

Receive frames

Perform object detection

Return bounding boxes

This code is not modified by this project.

ESP32 Dev Module

Runs the servo control firmware.

Responsibilities:

Connect to WiFi

Listen for UDP packets

Move pan-tilt servos

Activate buzzer if needed

Hardware Requirements

ESP32 Dev Module

2 × SG90 Servo Motors

Optional Buzzer

Laptop with webcam

Raspberry Pi running inference engine

WiFi router

ESP32 Pin Configuration
PAN SERVO   GPIO 12
TILT SERVO  GPIO 13
BUZZER      GPIO 27

Servo limits:

PAN  : 20° – 160°
TILT : 40° – 140°

Home position:

PAN  = 90°
TILT = 90°
Network Configuration

All devices must be on the same WiFi network.

Example:

Laptop        192.168.1.10
ESP32         192.168.1.55
Raspberry Pi  192.168.1.30

Communication:

Laptop → Pi      TCP port 8888
Laptop → ESP32   UDP port 5005
Communication Protocol
Laptop → ESP32 (UDP)

Packet structure:

float pan_angle
float tilt_angle
uint8 beep

Total packet size:

9 bytes

Example command:

pan = 102.5°
tilt = 84.0°
beep = 1
Angle Calculation

Target direction is computed from the bounding box center.

Horizontal angle:

θ = (cx - frame_center) × (HFOV / frame_width)

Camera parameters:

Resolution : 416 × 416
HFOV       : 62.2°
VFOV       : 48.8°
Servo Motion Planner

To prevent jitter, servos move using a velocity-based smoothing algorithm.

Example:

current = 90°
target  = 120°

movement:

90 → 92 → 95 → 98 → 102 → 106 → ...

Control model:

error = target - current
speed = Kp × error
speed += accel × (target_speed - speed)
current += speed

Typical parameters:

Kp = 0.35
accel = 0.25
max_speed = 4° per frame
dead_zone = 1°
Python Bridge Program

File:

defender_bridge.py

Responsibilities:

Webcam capture

Frame transmission to Pi

Detection processing

Pixel → angle conversion

Servo planning

UDP control

HUD display

Running the Bridge

Example:

python defender_bridge.py --esp 192.168.1.55

Options:

--esp   ESP32 IP address
--ip    manual inference engine IP
--wsl   use localhost inference engine

Example with manual engine IP:

python defender_bridge.py --esp 192.168.1.55 --ip 192.168.1.30
ESP32 Firmware

File:

esp32_servo_driver.ino

Responsibilities:

Connect to WiFi

Listen for UDP packets

Move servos

Activate buzzer

Upload using Arduino IDE.

Expected Performance

Typical processing latency:

Webcam capture       ~10 ms
Send frame to Pi     ~15 ms
YOLO inference       ~40 ms
Return detection     ~15 ms
Servo update          ~5 ms

Total system latency:

≈ 80 ms

This is sufficient for tracking animals or humans.

HUD Display

The bridge program shows:

Bounding boxes

Crosshair center

FPS

Latency

Servo angles

Example display:

FPS : 18
Latency : 72 ms
Pan : 83°
Tilt : 92°
Safety Notes

SG90 servos should not exceed mechanical limits.

Ensure external 5V power supply for servos.

Do not power servos directly from ESP32 5V pin.

Recommended wiring:

External 5V → Servo VCC
GND shared with ESP32
Signal → ESP32 GPIO
Future Improvements

Possible upgrades:

Kalman prediction for fast targets

Multi-target tracking (SORT algorithm)

Distance estimation using stereo or ultrasonic sensor

Auto scanning when no target detected

Event recording and cloud alerts

Project Purpose

This system is designed as an AI-assisted wildlife deterrent platform that can:

detect animals

determine their direction

aim deterrent devices toward them

without requiring a moving camera.