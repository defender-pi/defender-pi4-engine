# DEFENDER: AI-Powered Wildlife Detection & Automated Turret System

A comprehensive real-time object detection system for African wildlife with automated pan-tilt-zoom (PTZ) targeting capabilities. This project combines YOLOv8/v11 deep learning models with NCNN optimization, Raspberry Pi inference, and ESP32-based servo control for automated threat detection and targeting.

---

## 📋 Table of Contents

- [Project Overview](#project-overview)
- [System Architecture](#system-architecture)
- [Key Components](#key-components)
- [Folder Structure](#folder-structure)
- [Quick Start](#quick-start)
- [WSL 2 Instrumentation and Testing](#wsl-2-instrumentation-and-testing)
- [Model Versions](#model-versions)
- [Tech Stack](#tech-stack)

---

## 🎯 Project Overview

**DEFENDER** is an intelligent wildlife monitoring and tracking system designed to:
- Detect African wildlife (Buffalo, Elephant, Rhino, Zebra) in real-time
- Track detected animals using Kalman filtering
- Calculate distance and angle to target from camera feed
- Control automated servo-based turrets for PTZ (pan-tilt-zoom) positioning
- Stream video with overlaid detection data
- Benchmark performance across different model formats (PyTorch, ONNX, NCNN)

**Use Cases:**
- Wildlife conservation and monitoring
- Automated perimeter security
- Research and data collection
- Real-time threat assessment

---

## 🏗️ System Architecture

```
┌─────────────────────┐
│   Laptop / PC       │
│  - Live Camera      │
│  - PTZ Bridge       │
│  - Main Controller  │
└─────────┬───────────┘
          │ JPEG frames (TCP)
          │ Angles (UDP)
          ▼
┌─────────────────────┐
│   Raspberry Pi 4    │
│  - NCNN Inference   │
│  - YOLOv8/v11       │
│  - Model Detection  │
└─────────┬───────────┘
          │ Bounding Boxes (TCP)
          │ Detection Data
          ▼
┌─────────────────────┐
│   ESP32 Dev Module  │
│  - Pan Servo (GPIO 12)
│  - Tilt Servo (GPIO 13)
│  - LED Spotlight    │
│  - Buzzer           │
└─────────────────────┘
```

**Data Flow:**
1. Laptop captures frames from webcam
2. Frames sent to Pi for inference
3. Pi detects objects using NCNN models
4. Bounding boxes returned to laptop
5. PTZ Bridge calculates pan/tilt angles
6. Angles sent to ESP32 via UDP
7. ESP32 controls servos to track target

---

## 📁 Folder Structure

### Main Directories

| Folder | Purpose |
|--------|---------|
| **`Yolo26_v3/`** | ✅ **PRIMARY** - Production inference server (NCNN optimized) |
| **`turret_target/`** | ESP32/Arduino servo control & PTZ firmware |
| **`model26-african+coco/`** | Fine-tuned NCNN model for African wildlife |
| **`v26nano/`** | YOLOv26 Nano model files (PyTorch, ONNX, NCNN) |
| **`v11nano/`** | YOLOv11 Nano model files (reference/legacy) |
| **`yolo_benchmark/`** | Performance comparison framework (PyTorch vs ONNX vs NCNN) |
| **`ncnn/`** | NCNN framework source (core inference library) |

### Important Files

| File | Purpose |
|------|---------|
| **`turret_target/arduino/app.py`** | PTZ controller using Flask stream/data and serial output |
| **`turret_target/arduino/Angles.py`** | Pan/tilt angle helper |
| **`run_on_windows_to_test/live-cam.py`** | Webcam capture and TCP camera client |
| **`Yolo26_v3/defender_server.py`** | Flask MJPEG stream and detection JSON API |
| **`v26nano/v26.pt`** | YOLOv26 Nano PyTorch model |
| **`v11nano/v11.pt`** | YOLOv11 Nano reference model |

---

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- OpenCV (`pip install opencv-python`)
- NumPy
- Raspberry Pi 4 with NCNN installed
- ESP32 dev board with servo drivers

### 1. Setup the Camera Client (Laptop/PC)

```bash
# Install dependencies
pip install opencv-python numpy flask flask-cors

# Run against a WSL engine
python run_on_windows_to_test/live-cam.py --wsl

# Or run against a custom engine IP
python run_on_windows_to_test/live-cam.py --ip <engine-ip>
```

### 2. Deploy the C++ Engine (Raspberry Pi or WSL)

```bash
cd Yolo26_v3
mkdir -p build
cmake -S . -B build -Dncnn_DIR=<path-to-ncnn-cmake-config>
cmake --build build --target YoloV8
./build/YoloV8
```

### 3. Optional: Configure the ESP32

Upload `turret_target/arduino/code.ino` to your Arduino-compatible servo
controller.

### 4. Run Full System

```bash
# Terminal 1: Pi inference engine
cd Yolo26_v3/build
./YoloV8

# Terminal 2: Camera client
python run_on_windows_to_test/live-cam.py --ip <engine-ip>
```

---

## 📊 Model Versions

### YOLOv26 (Latest)
- **Location:** `Yolo26_v3/` (PRODUCTION)
- **Status:** ✅ Stable & Optimized
- **Features:**
  - Faster inference than v11
  - Better accuracy on African wildlife
  - NCNN fully optimized
  - Tailscale integration ready
  - RAM disk optimization

### YOLOv11
- **Location:** `Yolo11_v1_performance/`, `Yolo11_v1_production/`
- **Status:** ⚠️ Older version (reference)

### Custom Models
- **Location:** `custom_model-26-african/`
- **Status:** ✅ Fine-tuned for African animals

---

## 🛠️ Tech Stack

### Core Technologies
| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Object Detection** | YOLOv8/v11/v26 | Real-time detection |
| **Inference Engine** | NCNN | Lightweight deployment |
| **Model Format** | PyTorch, ONNX, NCNN | Multi-format support |
| **Tracking** | Kalman Filter | Target continuity |
| **Servo Control** | ESP32, SG90 servos | Motor positioning |
| **Streaming** | MJPEG, OpenCV | Video transmission |
| **Networking** | TCP/UDP, Tailscale | Remote access |
| **Backend** | Flask (Python) | Web server |

### Development Tools
- **CMake** - Build system
- **OpenCV** - Computer vision
- **OpenMP** - Parallel processing

---

## 📚 Detailed Folder Guides

See individual README files in each folder for detailed information:

- **[Yolo26_v3/README.md](Yolo26_v3/README.md)** - Production detection server (PRIMARY)
- **[turret_target/README.md](turret_target/README.md)** - Servo & PTZ control system
- **[model26-african+coco/README.md](model26-african+coco/README.md)** - Fine-tuned detection model
- **[v26nano/README.md](v26nano/README.md)** - YOLOv26 Nano model formats
- **[v11nano/README.md](v11nano/README.md)** - YOLOv11 Nano model (reference)
- **[yolo_benchmark/README.md](yolo_benchmark/README.md)** - Model benchmarking framework

---

## 🔧 Configuration

### Key Parameters

**Distance and angle calculation** (in `turret_target/arduino/app.py`):
```python
Z_real = 8000 / h
X_real = dx * (6.3 / h) * GAIN_X
Y_real = dy * (6.3 / h) * GAIN_Y

GAIN_X = 2.5
GAIN_Y = 2.0
ANGLE_GAIN = 2
```

**Servo Control** (in `turret_target/`):
- Pan range: Typically 0-180°
- Tilt range: Typically 45-135°
- Update frequency: Adjustable

**Network Settings** (in `turret_target/arduino/app.py`):
```bash
python turret_target/arduino/app.py --wsl
# or
python turret_target/arduino/app.py --ip 100.122.74.118
```

---

## 📖 API Reference

### PTZ Controller (`turret_target/arduino/app.py`)

**Command Line:**
```
python turret_target/arduino/app.py [--wsl | --ip ENGINE_IP]
```

**Arguments:**
- `--wsl`: Flask backend on WSL (127.0.0.1:5000)
- `--ip`: Custom Flask backend IP (port 5000)

The controller currently opens the serial device `COM6` at 9600 baud.

### Angle Helper (`turret_target/arduino/Angles.py`)

**Main Functions:**
- `turret`: Converts object offsets and distance into pan/tilt angles
- Clamps output angles to the 0-180 degree range

---

## 📈 Performance Benchmarks

See `yolo_benchmark/` for detailed benchmarking results:

**YOLOv26 Nano on Raspberry Pi 4:**
- Inference time: ~150-200ms
- Throughput: 5-6 FPS
- Accuracy: 85%+ mAP

**Comparison formats:**
- PyTorch: Baseline (~250-300ms)
- ONNX: 20-30% faster
- NCNN: 50-60% faster (RECOMMENDED)

---

## ⚙️ Building from Source

### NCNN Framework

```bash
cd ncnn
./build.sh          # Linux/macOS
./build-android.cmd # Windows
```

### YOLOv26 Detector

```bash
cd Yolo26_v3
mkdir build && cd build
cmake ..
make
```

### WSL 2 Instrumentation and Testing

The instrumentation launcher is compatible with Ubuntu WSL 2. Run these
commands from the repository root inside WSL.

#### 1. Validate the launcher without starting processes

```bash
python3 launch/controller.py \
  --profile normal \
  --config launch/profiles.yaml \
  --dry-run
```

The dry-run command validates the profile and configuration without starting
the production engine or instrumentation modules.

#### 2. Build the C++ engine for WSL

The existing `Yolo26_v3/build/YoloV8` binary is not present in a fresh
checkout. Build it in WSL using an installed NCNN CMake configuration directory:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DENABLE_PROFILING=ON \
  -Dncnn_DIR=<path-to-ncnn-cmake-config>

cmake --build Yolo26_v3/build --target YoloV8
```

Replace `<path-to-ncnn-cmake-config>` with the directory containing
`ncnnConfig.cmake` or `ncnn-config.cmake`.

#### 3. Start a profile

```bash
chmod +x launch/defender.sh
./launch/defender.sh normal
```

Available profiles:

- `normal`: production engine only; instrumentation disabled.
- `lightweight`: C++ profiler, camera profiler, system monitor, and network
  monitor.
- `performance`: lightweight modules plus frame-flow analysis.
- `accuracy`: selects the offline accuracy evaluator; invoke it through the
  Python API with labelled data.
- `endurance`: system/network monitoring plus the offline reliability
  evaluator.
- `full_research`: selects all compatible modules; offline evaluators still
  require Python API invocation.

The controller checks port `8888`. If an engine is already running there, it
does not restart it.

Stop the controller with `Ctrl+C`.

For frame-flow and network analysis, point the analyzers at the controller
telemetry file:

```bash
DEFENDER_FRAME_FLOW_SOURCE_PATH=instrumentation_output/launch/telemetry.csv \
DEFENDER_NETWORK_MONITOR_SOURCE_PATH=instrumentation_output/launch/telemetry.csv \
./launch/defender.sh performance
```

#### 4. Run the camera client from WSL

The `lightweight` and `performance` profiles start the camera client with its
default target. To explicitly route a separately launched client to an engine
in the same WSL instance, first start the production engine with `normal`, then
run the client in another terminal:

```bash
./launch/defender.sh normal
```

```bash
python3 run_on_windows_to_test/live-cam.py --profile --wsl
```

For a custom engine IP, use:

```bash
python3 run_on_windows_to_test/live-cam.py \
  --profile \
  --ip <engine-ip>
```

WSL2 camera access is not guaranteed by default. A camera device must be
visible inside WSL, which may require USB device passthrough or equivalent
configuration.

#### 5. WSL output locations

The launcher writes telemetry and controller summaries to:

```text
instrumentation_output/launch/telemetry.csv
instrumentation_output/launch/telemetry.sqlite
instrumentation_output/launch/collector_failures.jsonl
instrumentation_output/launch/active_modules.json
```

The WSL runtime provides `/proc`, `/sys`, `/dev/shm`, Python 3, and OpenCV.
OpenCV and camera availability should still be checked in the target WSL
distribution before running a live camera experiment.

Offline accuracy, robustness, reliability, power, reporting, and experiment
management modules require Python API invocation because they use labelled
datasets or existing result files. They do not change the production model
execution.

---

## 🐛 Troubleshooting

### Pi not connecting
- Check IP address: `ping 192.168.1.100`
- Verify Tailscale: `tailscale status`
- Check firewall rules

### ESP32 not responding
- Verify COM port in Arduino IDE
- Check baud rate: 115200
- Ensure GPIO pins match firmware config

### Low FPS
- Reduce frame resolution
- Use NCNN instead of PyTorch
- Check CPU usage on Pi: `top -pi $(pgrep -d, YoloV8)`

### Poor detection accuracy
- Switch to better model (v26 > v11)
- Increase confidence threshold
- Verify lighting conditions

---

## 📝 LICENSE

BSD 3-Clause License - See LICENSE file

---

## 🤝 Contributing

To add improvements:
1. Test on actual hardware (Pi + ESP32)
2. Benchmark performance changes
3. Update relevant README files
4. Document configuration changes

---

## 📞 Support

For issues or questions:
1. Check the individual folder READMEs
2. Review benchmark results
3. Check system architecture diagram
4. Run `live-cam.py` and inspect its local OpenCV preview

---

**Last Updated:** March 2026 | **Version:** 3.0 (Production)
