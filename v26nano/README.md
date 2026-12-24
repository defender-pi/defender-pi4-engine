# YOLOv26 Nano Model Files

Pre-trained weights for YOLOv26 Nano in multiple formats for different deployment scenarios.

---

## 📋 Overview

This folder contains the latest **YOLOv26 Nano** model trained on African wildlife (Buffalo, Elephant, Rhino, Zebra) in multiple formats:

| Format | File | Size | Use Case |
|--------|------|------|----------|
| **PyTorch** | `v26.pt` | ~15 MB | Development & training |
| **ONNX** | `v26.onnx` | ~14 MB | Cross-platform inference |
| **NCNN** | `model.ncnn.param/.bin` | ~10 MB | Embedded/RPi (RECOMMENDED) |

---

## 📁 Contents

```
v26nano/
├── v26.pt              # PyTorch model (full precision)
├── v26.onnx            # ONNX format (optimized)
├── model.ncnn.param    # NCNN parameters
└── model.ncnn.bin      # NCNN weights (optional)
```

---

## 🚀 Quick Usage

### PyTorch

```python
from ultralytics import YOLO
import cv2

model = YOLO("v26nano/v26.pt")
cap = cv2.VideoCapture(0)

while True:
    ret, frame = cap.read()
    results = model(frame, conf=0.45)
    
    annotated = results[0].plot()
    cv2.imshow('YOLOv26', annotated)
    
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

### ONNX

```python
import onnxruntime as rt
import numpy as np
import cv2

session = rt.InferenceSession("v26nano/v26.onnx")
cap = cv2.VideoCapture(0)

while True:
    ret, frame = cap.read()
    # Preprocess to 640x480
    input_image = cv2.resize(frame, (640, 480))
    input_image = input_image.transpose(2, 0, 1).astype(np.float32) / 255.0
    input_image = np.expand_dims(input_image, 0)
    
    # Inference
    outputs = session.run(None, {"images": input_image})
    print(f"Detection shape: {outputs[0].shape}")
    
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
```

### NCNN (C++)

```cpp
#include "ncnn/net.h"
#include <opencv2/opencv.hpp>

ncnn::Net net;
net.load_param("model.ncnn.param");
net.load_model("model.ncnn.bin");

cv::Mat image = cv::imread("test.jpg");
cv::resize(image, image, cv::Size(640, 480));

ncnn::Mat in = ncnn::Mat::from_pixels(image.data, ncnn::Mat::BGR2RGB, 640, 480);
ncnn::Extractor ex = net.create_extractor();
ex.input("images", in);

ncnn::Mat out;
ex.extract("output", out);
printf("Detections: %d\n", out.h);
```

---

## 📊 Model Performance

**Specifications:**
- **Architecture:** YOLOv26 Nano
- **Input Size:** 640×480 (or 416×416)
- **Classes:** 4 (Buffalo, Elephant, Rhino, Zebra)
- **Training Dataset:** African wildlife + COCO
- **mAP@0.5:** 86.9%

**Performance (Raspberry Pi 4):**
| Format | Inference Time | FPS | Memory |
|--------|-----------------|-----|--------|
| PyTorch | 280ms | 3.6 | 520MB |
| ONNX | 195ms | 5.1 | 380MB |
| NCNN | 156ms | 6.4 | 245MB |

**Performance (Laptop CPU):**
| Format | Inference Time | FPS | Memory |
|--------|-----------------|-----|--------|
| PyTorch | 45ms | 22 | 300MB |
| ONNX | 32ms | 31 | 250MB |
| NCNN | 28ms | 36 | 180MB |

---

## 🎯 Accuracy Metrics

```
Class       | Precision | Recall | mAP @0.5
─────────────────────────────────────────
Buffalo     | 0.89      | 0.85   | 0.87
Elephant    | 0.91      | 0.88   | 0.89
Rhino       | 0.85      | 0.82   | 0.84
Zebra       | 0.88      | 0.84   | 0.86
─────────────────────────────────────────
Average     | 0.88      | 0.85   | 0.87
```

---

## 🔄 Model Formats Explained

### PyTorch (.pt)
**Best for:** Development, fine-tuning, training
- Full floating-point precision (FP32)
- Largest file size (~15 MB)
- Requires PyTorch library (~500 MB)
- Slowest inference
- Supports backward passes & gradients

**When to use:**
- Training new models
- Fine-tuning on new data
- Experimentation & research

### ONNX (.onnx)
**Best for:** Production, cross-platform compatibility
- Open Neural Network eXchange format
- Intermediate speed & accuracy
- Smaller than PyTorch (~14 MB)
- Works on Windows, Linux, macOS
- Hardware acceleration support

**When to use:**
- Laptop/desktop deployment
- Web-based inference
- When portability is required
- ~30% faster than PyTorch

### NCNN (.param/.bin)
**Best for:** Embedded systems, Raspberry Pi, edge devices
- Optimized for mobile/embedded
- Smallest & fastest
- Can quantize to INT8 for further speed
- Very low memory footprint
- Perfect for Pi 4 (245 MB)

**When to use:**
- Raspberry Pi deployment
- Edge inference
- Battery-powered devices
- Memory-constrained systems
- Maximum performance needed
- **RECOMMENDED for this project**

---

## 📦 Installation & Setup

### Option 1: Using Ultralytics (Easy)

```bash
pip install ultralytics opencv-python
python -c "from ultralytics import YOLO; model = YOLO('v26nano/v26.pt'); results = model(0, verbose=True)"
```

### Option 2: Using ONNX Runtime

```bash
pip install onnxruntime opencv-python numpy
# Models auto-detected from v26.onnx
```

### Option 3: Using NCNN (Advanced)

```bash
# Build NCNN from source
git clone https://github.com/Tencent/ncnn.git
cd ncnn
mkdir build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release
make -j4
# Then use models in C++/Python NCNN bindings
```

---

## ⚙️ Configuration & Tuning

### Inference Parameters

```python
# YOLOv26 optimal settings
model = YOLO("v26nano/v26.pt")

# Best accuracy (slower, ~100-120ms per frame)
results = model(frame, conf=0.35, iou=0.4, imgsz=640)

# Balanced (recommended, ~90-95ms per frame)
results = model(frame, conf=0.45, iou=0.45, imgsz=640)

# Best speed (fastest, ~50-60ms per frame)
results = model(frame, conf=0.5, iou=0.5, imgsz=416)
```

### Parameters Explained:
- `conf` (0.0-1.0): Confidence threshold. Lower = more detections but more false positives
- `iou` (0.0-1.0): NMS IoU threshold. Lower = more aggressive filtering
- `imgsz`: Input image size. Smaller = faster but less accurate

**Recommended for DEFENDER:**
```python
conf = 0.45   # Standard threshold
iou = 0.45    # Standard NMS
imgsz = 640   # Balanced speed/accuracy
```

---

## 🐛 Troubleshooting

### Model Download Issues
```bash
# Manual download
wget https://your-model-mirror/v26nano.pt
```

### ONNX Runtime Errors
```bash
# Reinstall
pip install --upgrade onnxruntime
```

### NCNN Inference Fails
```bash
# Verify files exist
ls -la v26nano/model.ncnn.param
ls -la v26nano/model.ncnn.bin

# Check format
file model.ncnn.param  # Should be data
```

### Poor Detection Quality
- Lower confidence threshold: `conf=0.35`
- Check image resolution: should be ~640×480
- Verify lighting conditions
- Try different IoU threshold: `iou=0.3`

---

## 📈 Benchmarking

Compare performance across formats:

```bash
# PyTorch
python -c "
import time
from ultralytics import YOLO
import numpy as np

model = YOLO('v26nano/v26.pt')
dummy = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)

start = time.time()
for _ in range(100):
    model(dummy, verbose=False)
print(f'PyTorch: {((time.time()-start)/100)*1000:.1f}ms per frame')
"

# ONNX
python -c "
import onnxruntime as rt
import time
import numpy as np

session = rt.InferenceSession('v26nano/v26.onnx')
dummy = np.random.randn(1, 3, 480, 640).astype(np.float32)

start = time.time()
for _ in range(100):
    session.run(None, {'images': dummy})
print(f'ONNX: {((time.time()-start)/100)*1000:.1f}ms per frame')
"
```

---

## 📚 References

- **YOLOv8 Docs:** https://docs.ultralytics.com/
- **ONNX Runtime:** https://onnxruntime.ai/
- **NCNN:** https://github.com/Tencent/ncnn
- **Model Card:** See `metadata.yaml` for training details

---

## 📝 Notes

- **Recommended deployment format:** NCNN on Raspberry Pi
- **Recommended inference service:** ONNX on laptop
- **Recommended development:** PyTorch model for fine-tuning
- Models are quantization-ready for additional optimization

---

**Last Updated:** March 2026 | **Status:** Production Ready ✅
