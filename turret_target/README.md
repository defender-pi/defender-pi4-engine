# Turret Target Control System

ESP32/Arduino firmware and Python utilities for controlling pan-tilt-zoom (PTZ) servo systems in the DEFENDER wildlife tracking project.

---

## 📋 Overview

This folder contains the complete servo/turret control stack:
- **ESP32/Arduino Sketches** - Servo driver & UDP receiver firmware
- **Python Utilities** - Angle calculation & servo control scripts
- **Testing Tools** - Serial communication testing & diagnostics

---

## 📁 Folder Structure

```
turret_target/
├── arduino/                    # Arduino sketches & angle utilities
│   ├── Angles.py              # Angle calculation utility (Python)
│   ├── app.py                 # Simple test application
│   ├── code.ino               # Generic Arduino servo code
│   └── __pycache__/
│
├── serial_test/               # Serial communication testing
│   ├── esp32.ino             # ESP32 diagnostic firmware
│   └── serial_test.py        # Serial port testing tool
│
└── README.md                  # This file
```

---

## 🎯 Hardware Setup

### Components Required
- **ESP32 Dev Board** (e.g., DOIT DevKit v1)
- **2x SG90 Servo Motors** (180° rotation)
- **5V Power Supply** (2A minimum)
- **Micro USB Cable** (programming)
- **Jumper Wires**

### Pin Configuration

| Component | GPIO | Function |
|-----------|------|----------|
| **Pan Servo** (X-axis) | GPIO 12 | Horizontal movement |
| **Tilt Servo** (Y-axis) | GPIO 13 | Vertical movement |
| **LED Spotlight** | GPIO 15 | Illumination |
| **Buzzer** | GPIO 14 | Audio feedback |
| **GND** | GND | Common ground |
| **5V** | 5V Rail | Power (via external PSU) |

### Wiring Diagram
```
ESP32                    Servo Motor (SG90)
═════════════════════════════════════════
GPIO 12 ─────PWM────────► Orange (signal)
5V ────────────────────► Red (power)
GND ────────────────────► Brown (ground)

GPIO 13 ─────PWM────────► Orange (signal)
5V ────────────────────► Red (power)
GND ────────────────────► Brown (ground)

GPIO 15 ─────PWM────────► LED+ (5V rated)
GND ────────────────────► LED−

GPIO 14 ─────PWM────────► Buzzer+ 
GND ────────────────────► Buzzer−
```

---

## 🚀 Quick Start

### 1. Flash ESP32 Firmware

**Option A: Arduino IDE (Recommended)**
```
1. Download Arduino IDE: https://www.arduino.cc/en/software
2. Add ESP32 board support:
   - File → Preferences
   - Additional Boards Manager URLs:
     https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   - Tools → Board Manager → Search "ESP32" → Install
   
3. Select Board: Tools → Board → ESP32 Dev Module
4. Open: turret_target/arduino/code.ino
5. Connect ESP32 via USB
6. Tools → Upload Port → Select COM port
7. Tools → Upload
```

**Option B: Using serial_test/esp32.ino (Diagnostic Firmware)**
```
If you want to test serial communication first:
1. Open: turret_target/serial_test/esp32.ino
2. Upload same as above
3. Use serial_test.py to test connectivity
```

### 2. Connect to Laptop

From the main DEFENDER controller (ptz_bridge.py):
```bash
python ptz_bridge.py --esp 192.168.1.100
```

### 3. Test Servo Movement

```python
# Test movementfrom turret_target/arduino/Angles import calculate_angles

# Simulate bounding box
pan, tilt = calculate_angles(320, 240, 640, 480)
print(f"Pan: {pan}°, Tilt: {tilt}°")
```

---

## 🎛️ Servo Control Details

### Pan Servo (X-Axis)
- **Range:** 0° (full left) to 180° (full right)
- **Center:** 90°
- **Function:** Horizontal target tracking
- **Speed:** ~60°/second

### Tilt Servo (Y-Axis)
- **Range:** 45° (full down) to 135° (full up)
- **Center:** 90° (level)
- **Function:** Vertical target tracking
- **Speed:** ~60°/second

### Pulse Width Modulation (PWM)
```
Angle = 0°   → Pulse: 500 μs
Angle = 90°  → Pulse: 1500 μs (neutral)
Angle = 180° → Pulse: 2500 μs

Formula: pulse_width = 1000 + (angle * 5.55)
```

---

## 💻 Python Control

### Using Angles.py

```python
from arduino.Angles import calculate_angles

# Bounding box from YOLO detection
# (x_center, y_center, frame_width, frame_height)
pan_angle, tilt_angle = calculate_angles(
    bbox_x=320,           # X center of detection
    bbox_y=240,           # Y center of detection
    frame_width=640,      # Frame width
    frame_height=480      # Frame height
)

# Result: (pan_angle, tilt_angle) as integers 0-180
print(f"Pan: {pan_angle}°, Tilt: {tilt_angle}°")
```

### Testing with app.py

```python
# Simple test application
python turret_target/arduino/app.py

# Prompts for angle values and tests servo movement
```

### Direct UDP Control

To send angles to ESP32 directly:

```python
import socket
import struct

# ESP32 connection
esp32_ip = "192.168.1.100"
esp32_port = 5005

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Send pan=120°, tilt=80°, LED=ON
pan_angle = 120
tilt_angle = 80
led_state = 1

message = struct.pack('<HHB', pan_angle, tilt_angle, led_state)
sock.sendto(message, (esp32_ip, esp32_port))
sock.close()
```

---

## 🌐 UDP Protocol

**Port:** 5005  
**Format:** Binary (struct)

### Message Format
```python
# Sending angles from laptop to ESP32
import struct
message = struct.pack('<HHB', pan_angle, tilt_angle, led_state)
# H = unsigned short (2 bytes) × 2 for angles
# B = unsigned byte (1 byte) for LED state

# Send via UDP
socket.sendto(message, (ESP32_IP, 5005))
```

### Example UDP Packet
```
Pan: 120° → 0x78 0x00
Tilt: 80° → 0x50 0x00
LED: ON → 0x01

Packet: [0x78 0x00 0x50 0x00 0x01]
```

---

## 🧪 Testing

### Serial Test
```bash
# Connect ESP32 via USB
python turret_target/serial_test/serial_test.py

# Select COM port and test at different angles
```

### Network Test
```bash
# Test UDP connectivity
python -c "
import socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.sendto(b'PING', ('192.168.1.100', 5005))
print('UDP sent to ESP32')
"
```

---

## ⚙️ Configuration

### ESP32 Firmware Settings

Edit in `arduino/code.ino` or `serial_test/esp32.ino`:
```cpp
#define PAN_PIN 12          // GPIO for pan servo
#define TILT_PIN 13         // GPIO for tilt servo
#define LED_PIN 15          // GPIO for LED
#define BUZZER_PIN 14       // GPIO for buzzer

#define PWM_FREQ 50         // 50 Hz for servos
#define PWM_RESOLUTION 16   // 16-bit resolution

#define UDP_PORT 5005       // Listen port
#define WIFI_SSID "WiFi"    // Your WiFi SSID
#define WIFI_PASS "pass"    // Your WiFi password
```

### Python Configuration

Edit when using Angles.py:
```python
# Default camera parameters (Pi Camera V2)
HFOV = 62.2        # Horizontal field of view
VFOV = 48.8        # Vertical field of view
FRAME_W = 640      # Frame width
FRAME_H = 480      # Frame height
```

---

## 🐛 Troubleshooting

### ESP32 Not Uploading
- Check COM port in Device Manager
- Install CH340 driver: https://sparks.gogo.co.nz/ch340.html
- Try different USB cable
- Select correct board: Tools → Board → ESP32 Dev Module

### Servos Not Moving
- Check power supply (need 5V, 2A minimum)
- Verify pin connections
- Test with: `analogWrite(PIN, 150)` ~90°
- Check GPIO isn't already in use

### UDP Not Connecting
- Ping ESP32: `ping 192.168.1.100`
- Check firewall rules
- Verify ESP32 connected to WiFi: Check serial monitor
- Use `netstat -an | findstr 5005` to check port listening

### Servo Jerky Movement
- Reduce update frequency
- Use Kalman filter smoothing
- Check power supply stability
- Verify servo quality (SG90 can be unreliable)

---

## 🔄 Improvements & Customization

### Add Speed Control
```cpp
// In esp32.ino
int servo_speed = 5;  // degrees per loop
if (target_pan > current_pan) {
    current_pan += servo_speed;
} else if (target_pan < current_pan) {
    current_pan -= servo_speed;
}
```

### Add Feedback
```cpp
// Potentiometer feedback
int feedback_pin = A0;
int current_position = analogRead(feedback_pin);
```

### Add Safety Limits
```python
# In defender.py
pan_limit = (0, 180)
tilt_limit = (45, 135)

def move_to(self, pan, tilt):
    pan = max(self.pan_limit[0], min(self.pan_limit[1], pan))
    tilt = max(self.tilt_limit[0], min(self.tilt_limit[1], tilt))
```

---

## 📚 References

- **ESP32 Documentation:** https://docs.espressif.com/projects/esp-idf/
- **SG90 Servo Datasheet:** http://www.electronicoscachimbos.com/
- **Arduino Core for ESP32:** https://github.com/espressif/arduino-esp32
- **PWM Guide:** https://learn.adafruit.com/adafruit-16-channel-pwm-servo-driver

---

## 📝 File Descriptions

| File | Purpose |
|------|---------|
| `arduino/Angles.py` | Angle calculation from bounding box (camera geometry) |
| `arduino/app.py` | Simple test application for angle calculation |
| `arduino/code.ino` | Generic Arduino servo control sketch |
| `serial_test/esp32.ino` | Diagnostic ESP32 firmware for testing |
| `serial_test/serial_test.py` | Serial port testing & communication diagnostics |

---

## 📂 Component Integration

### arduino/ Folder
- **Angles.py:** Pure calculation module (no I/O)
  ```python
  pan, tilt = calculate_angles(x, y, w, h)
  ```
- **app.py:** Interactive test tool
  ```bash
  python app.py
  ```
- **code.ino:** Generic Arduino board support (reference)

### serial_test/ Folder
- **esp32.ino:** Diagnostic firmware for testing
  - Useful for verifying GPIO connectivity
  - Serial echo testing
- **serial_test.py:** Test serial communication
  ```bash
  python serial_test.py
  ```

---

**Last Updated:** March 2026 | **Status:** Production Ready ✅
