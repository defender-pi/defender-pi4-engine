# DEFENDER: AI-Powered Wildlife Detection & Automated Turret System

A comprehensive real-time object detection system for African wildlife with automated pan-tilt-zoom (PTZ) targeting capabilities. This project combines YOLOv8/v11 deep learning models with NCNN optimization, Raspberry Pi inference, and ESP32-based servo control for automated threat detection and targeting.

---

## 📋 Table of Contents

- [Project Overview](#project-overview)
- [System Architecture](#system-architecture)
- [Key Components](#key-components)
- [Folder Structure](#folder-structure)
- [Quick Start](#quick-start)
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

### Root Level Files

| File | Purpose |
|------|---------|
| **`ptz_bridge.py`** | Main PTZ controller - bridges Pi inference to ESP32 servo |
| **`track.py`** | Targeting algorithm & Kalman filter tracking |
| **`tracker.py`** | Object tracking & persistence engine |
| **`live-cam.py`** | Webcam capture & streaming utility |
| **`best.pt`** | Backup YOLOv8 model checkpoint |
| **`yolov8n.pt`** | YOLOv8 Nano baseline model |

---

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- OpenCV (`pip install opencv-python`)
- NumPy
- Raspberry Pi 4 with NCNN installed
- ESP32 dev board with servo drivers

### 1. Setup Detection (Laptop/PC)

```bash
# Install dependencies
pip install opencv-python numpy flask flask-cors

# Start PTZ Bridge
python ptz_bridge.py --esp 192.168.1.100
```

### 2. Deploy Model (Raspberry Pi)

```bash
cd Yolo26_v3
mkdir build && cd build
cmake ..
make
./YoloV8 --model model.ncnn.param --input /dev/video0
```

### 3. Configure ESP32

Upload firmware from `turret_target/claude/esp32.ino` to your ESP32 board.

### 4. Run Full System

```bash
# Terminal 1: Pi inference engine
cd Yolo26_v3/build
./YoloV8

# Terminal 2: Laptop bridge & PTZ control
python ptz_bridge.py --esp 192.168.1.100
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

**Distance Calculation** (in `track.py`):
```python
REAL_WIDTHS = {
    0: 2.5,   # Buffalo  (~2.5m shoulder width)
    1: 3.0,   # Elephant (~3.0m)
    2: 1.8,   # Rhino    (~1.8m)
    3: 1.4,   # Zebra    (~1.4m)
}
FOCAL_LENGTH_PX = 600.0  # Tune per camera
```

**Servo Control** (in `turret_target/`):
- Pan range: Typically 0-180°
- Tilt range: Typically 45-135°
- Update frequency: Adjustable

**Network Settings** (in `ptz_bridge.py`):
```bash
python ptz_bridge.py --esp 192.168.1.100 --wsl
# or
python ptz_bridge.py --esp 192.168.1.100 --ip 100.122.74.118
```

---

## 📖 API Reference

### PTZ Bridge (`ptz_bridge.py`)

**Command Line:**
```
python ptz_bridge.py --esp <ESP_IP> [--wsl | --ip ENGINE_IP] [--show] [--flip]
```

**Arguments:**
- `--esp` (required): ESP32 IP address
- `--wsl`: Engine on WSL (127.0.0.1:8888)
- `--ip`: Custom engine IP
- `--show`: Display preview window
- `--flip`: Flip preview vertically

### Tracking Engine (`track.py`)

**Main Functions:**
- `TargetingEngine`: Converts bounding boxes to pan/tilt angles
- `Kalman Filter`: Smooths target position
- Distance estimation from bounding box size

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
4. Enable `--show` flag for debugging

---

**Last Updated:** March 2026 | **Version:** 3.0 (Production)
