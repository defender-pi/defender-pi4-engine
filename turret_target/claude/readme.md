# DEFENDER SYSTEM — README

Wildlife detection and LED spotlight tracking system.
Fixed laptop webcam → Pi inference → laptop bridge → ESP32 servo bracket.

---

## System Overview

```
Laptop webcam (fixed)
      │
      │  JPEG frames  416×416
      ▼
defender_bridge.py  ──────────────────────────►  Pi 4  (YOLO inference)
      │                                           └── bounding boxes ──┘
      │  parallax-corrected pan/tilt angles
      │  UDP :5005  (WiFi, no USB)
      ▼
ESP32 dev module
  ├── Pan  servo  SG90  →  GPIO 12
  ├── Tilt servo  SG90  →  GPIO 13
  ├── LED spotlight      →  GPIO 15
  └── Passive buzzer     →  GPIO 14
```

Pi side code is **not modified**.
All WiFi — no USB cable between any devices after flashing.

---

## Files

| File | Runs on | Purpose |
|---|---|---|
| `defender_bridge.py` | Laptop / PC | Captures webcam, talks to Pi, calculates angles, drives ESP32 |
| `esp32_defender_servo.txt` | ESP32 dev module | Servo + LED + buzzer firmware (rename to `.ino` before opening in Arduino IDE) |

---

---

## File 1 — `defender_bridge.py`

### What it does

1. Opens laptop webcam (fixed, never moves)
2. Resizes each frame to 416×416, sends JPEG to Pi over TCP
3. Receives bounding boxes back — animal classes only (Buffalo, Elephant, Rhino, Zebra)
4. Runs Kalman filter on best detection centre point
5. Estimates distance using pinhole camera model
6. Applies **parallax correction** — converts camera angle to the different angle the bracket must point to illuminate the same target
7. Runs proportional controller → absolute pan/tilt target angles
8. Background thread smooth-steps current angle toward target at `SERVO_STEP_HZ`, sends UDP to ESP32 — this is what gives the CP-Plus PTZ camera glide
9. Sends LED on/off and beep trigger over UDP on lock-on
10. Draws OpenCV HUD with bounding boxes, angles, distance, FPS, latency

### Requirements

```bash
pip install opencv-python numpy
```

### Usage

```bash
# Default (Tailscale Pi at 100.122.74.118)
python defender_bridge.py --esp 192.168.x.x

# Pi on local LAN
python defender_bridge.py --esp 192.168.x.x --ip 192.168.x.x

# Pi on WSL (same machine)
python defender_bridge.py --esp 192.168.x.x --wsl

# Webcam index is not 0
python defender_bridge.py --esp 192.168.x.x --cam 1

# Headless (no OpenCV window)
python defender_bridge.py --esp 192.168.x.x --noshow

# Flip webcam vertically
python defender_bridge.py --esp 192.168.x.x --flip
```

Press **`q`** in the HUD window or **Ctrl+C** to quit. Servos home automatically on exit.

### Calibration — do this before first run

#### 1. Measure the parallax baseline (most important)

Measure with a ruler:

- `B_H` — horizontal distance in **metres** from the webcam lens centre to the servo bracket pivot centre.
  - Positive if bracket is to the **right** of the webcam (most setups)
  - Negative if bracket is to the **left**
  - Example: 20 cm to the right → `B_H = 0.20`

- `B_V` — vertical distance in **metres** from webcam lens to bracket pivot.
  - Positive if bracket is **below** the webcam
  - Usually 0.00 to 0.05 on a flat desk

Edit these two lines near the top of the file:

```python
B_H = 0.20   # ← change to your measurement
B_V = 0.00   # ← change to your measurement
```

Wrong values = spotlight always misses by a fixed angle offset.

#### 2. Verify webcam FOV

Default values work for most laptop webcams. To calibrate precisely:
- Place an object of known width `W` metres at known distance `D` metres in front of the webcam
- Measure its bounding box pixel width `px_w` in the 416px frame
- `HFOV = 2 × degrees( atan( W / (2×D) × 416 / px_w ) )`

Edit:
```python
HFOV_DEG = 62.2   # ← your measured value
VFOV_DEG = 48.8
```

#### 3. Calibrate distance estimation (optional but improves accuracy)

Place an animal of known shoulder width `W` metres at known distance `D` metres.
Measure bounding box pixel width `px_w` in the 416px frame:

```
FOCAL_LENGTH_PX = (px_w × D) / W
```

Edit:
```python
FOCAL_LENGTH_PX = 600.0   # ← your calibrated value
```

### Tunable parameters (top of file)

| Parameter | Default | Effect |
|---|---|---|
| `SERVO_STEP_DEG` | `2.5` | Degrees moved per smooth-step tick. Lower = slower glide. Higher = faster. |
| `SERVO_STEP_HZ` | `40` | UDP packets per second to ESP32. 40–50 is ideal for SG90. |
| `HOME_RETURN_ALPHA` | `0.03` | Speed of return to home when no target. 0.02 = slow drift, 0.1 = fast. |
| `PAN_GAIN` | `0.35` | Tracking aggressiveness. 1.0 = full correction per frame (overshoots). |
| `TILT_GAIN` | `0.35` | Same for tilt axis. |
| `DEADZONE_DEG` | `1.0` | Ignore angular errors smaller than this. Prevents jitter on locked target. |
| `LOCK_CONF_THRESHOLD` | `0.45` | Minimum detection confidence to begin tracking. |
| `LOCK_STABLE_FRAMES` | `8` | Consecutive stable frames before LOCKED state. |
| `MAX_LOST_MS` | `600` | Milliseconds with no detection before dropping track. |
| `LED_ALWAYS_ON` | `True` | `True` = LED on as soon as any animal detected. `False` = only when LOCKED. |
| `BEEP_ON_LOCK` | `True` | Fire buzzer on first achieving LOCKED state. |
| `BEEP_REPEAT_S` | `8.0` | Minimum seconds between repeated beeps on same lock. |

### HUD display explained

```
FPS : 18.4
LAT : 47 ms          ← round-trip time to Pi and back
SRV : P=94  T=88     ← current physical servo positions (degrees)
B_H=0.20m  B_V=0.00m ← your baseline calibration values
ENG: 100.122.74.118
TRACKING             ← SCANNING / TRACKING / LOCKED
```

On the target box:
```
Elephant  82%
Dist      : 1.84 m
Cam angle : H=+8.4  V=+2.1 deg    ← raw angle in camera frame
Brkt corr : H=-2.6  V=+2.1 deg    ← parallax-corrected bracket angle
Pan  tgt=92.1  now=89.4            ← target vs current servo position
Tilt tgt=88.7  now=89.1
ACQ 5/8                            ← acquisition progress toward LOCKED
```

---

---

## File 2 — `esp32_defender_servo.txt`

> Rename to `esp32_defender_servo.ino` before opening in Arduino IDE.

### What it does

Runs two FreeRTOS tasks:

- **Core 0 — servo task** (priority 2, every 20 ms): reads target angles, steps current position toward target by `SMOOTH_STEP_DEG` per tick, writes to servos, controls LED, fires buzzer
- **Core 1 — UDP task** (priority 1, polls every 5 ms): listens on port 5005 for 8-byte float pan/tilt packets, port 5006 for LED and beep control bytes

`loop()` only runs a WiFi watchdog — all real work is in tasks.

### Wiring

| Signal | GPIO | Notes |
|---|---|---|
| Pan servo signal | 12 | 3.3 V signal is fine for SG90 |
| Tilt servo signal | 13 | |
| Passive buzzer (+) | 14 | LEDC PWM, 2200 Hz tone |
| LED (gate/base) | 15 | Drive via NPN transistor or MOSFET — do not connect LED directly |
| Servo VCC | external 5 V | **NOT** ESP32 3.3 V — servos will brown-out the chip |
| Servo GND | common GND | Join ESP32 GND, servo GND, buzzer GND |

### Arduino IDE setup

1. Board Manager → search `esp32` → install **esp32 by Espressif Systems**
2. Library Manager → search `ESP32Servo` → install **ESP32Servo by Kevin Harrington**
3. Board: **ESP32 Dev Module**
4. Port: whichever COM port your board appears on

### Configuration (top of the .ino file)

```cpp
const char* WIFI_SSID     = "YOUR_WIFI_SSID";      // ← change
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";   // ← change
```

Servo limits must match the bridge:

```cpp
#define PAN_HOME    90.0f
#define TILT_HOME   90.0f
#define PAN_MIN     10.0f
#define PAN_MAX    170.0f
#define TILT_MIN    30.0f
#define TILT_MAX   150.0f
```

Smoothness tuning:

```cpp
#define SMOOTH_STEP_DEG   2.0f   // degrees per task tick
                                  // 1.0 = slow glide   5.0 = fast
                                  // 180.0 = instant (disable ESP32 smoothing)

#define SERVO_PERIOD_MS   20     // task period — 20 ms = 50 Hz
```

### UDP protocol

All packets come from `defender_bridge.py` over WiFi. No USB after flashing.

| Port | Bytes | Meaning |
|---|---|---|
| 5005 | 8 | `[float32 pan_deg][float32 tilt_deg]` little-endian |
| 5006 | 1 | `0x01` = beep trigger |
| 5006 | 2 | `0x02 0x01` = LED on |
| 5006 | 2 | `0x02 0x00` = LED off |

### Boot sequence

On power-up the ESP32:
1. Homes both servos to 90°, 90°
2. Connects to WiFi
3. Fires two short beeps + two LED flashes as confirmation
4. Prints IP address to Serial Monitor (115200 baud)
5. Starts listening for UDP

If you see the two beeps and flashes, it is on the network and ready. Copy the IP from Serial Monitor and use it as `--esp` argument to the bridge.

---

## Double smoothing

Both files apply smoothing independently:

```
Bridge: steps target angle at SERVO_STEP_HZ (40 Hz, 2.5 deg/step)
ESP32:  steps received angle at 50 Hz (2.0 deg/step)
```

This gives the silky PTZ-camera feel even if Pi inference is slow (5–10 fps).
To disable ESP32-side smoothing and rely only on the bridge, set `SMOOTH_STEP_DEG 180` in the `.ino`.

---

## Parallax correction — why it matters

The webcam and servo bracket are physically separated by `B_H` metres.
At close range (1–3 m) this causes a significant angular mismatch:

| Distance | B_H = 0.20 m | Error without correction |
|---|---|---|
| 1.0 m | 20% of distance | ~11.3° |
| 1.5 m | 13% of distance | ~7.6° |
| 2.0 m | 10% of distance | ~5.7° |
| 3.0 m | 7% of distance | ~3.8° |

The bridge applies: `θ_bracket = atan2( D×tan(θ_cam) − B_H,  D )`

The HUD shows both the raw camera angle and the corrected bracket angle side by side so you can verify the correction is working.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Spotlight always misses left/right by fixed amount | `B_H` wrong | Measure and update `B_H` |
| Servo snaps/jerks instead of gliding | `SERVO_STEP_DEG` too large | Reduce to 1.5–2.0 |
| Servo lags far behind target | `SERVO_STEP_DEG` too small or `SERVO_STEP_HZ` too low | Increase either |
| Servos twitch with no target | `DEADZONE_DEG` too small | Increase to 1.5–2.0 |
| Lock never achieved | `LOCK_STABLE_FRAMES` too high or target moving too fast | Reduce to 5–6 |
| ESP32 not receiving UDP | Bridge `--esp` IP wrong, or ESP32 on different subnet | Check IP in Serial Monitor, check both on same WiFi |
| Brown-out resets on servo move | Servos powered from ESP32 3.3 V | Use external 5 V supply for servo VCC |
| No beep on boot | Passive buzzer needed, not active | Replace with passive buzzer, or swap `ledcWriteTone` for `digitalWrite` if using active |