# YOLOv11 Nano Model Files

Pre-trained weights for YOLOv11 Nano in multiple formats for different deployment scenarios.

---

## 📋 Overview

This folder contains **YOLOv11 Nano** model weights trained on African wildlife (Buffalo, Elephant, Rhino, Zebra) available in multiple formats.

| Format | File | Purpose |
|--------|------|---------|
| **PyTorch** | `v11.pt` | Development & experimentation |
| **ONNX** | `v11.onnx` | Cross-platform inference |
| **NCNN** | `model.ncnn.param/.bin` | Embedded/RPi deployment |

---

## 📁 Contents

```
v11nano/
├── v11.pt              # PyTorch checkpoint
├── v11.onnx            # ONNX format
├── model.ncnn.param    # NCNN parameters
└── model.ncnn.bin      # NCNN weights (optional)
```

---

## 🚀 Quick Start

### PyTorch

```python
from ultralytics import YOLO

model = YOLO("v11nano/v11.pt")
results = model("image.jpg", conf=0.45)

# Or with webcam
results = model(source=0, conf=0.45)
```

### ONNX

```python
import onnxruntime as rt
import cv2
import numpy as np

session = rt.InferenceSession("v11nano/v11.onnx")
frame = cv2.imread("image.jpg")
frame = cv2.resize(frame, (640, 480))
input_image = frame.astype(np.float32) / 255.0
input_image = input_image.transpose(2, 0, 1)[np.newaxis, :]

outputs = session.run(None, {"images": input_image})
```

### NCNN (C++)

```cpp
#include "ncnn/net.h"

ncnn::Net net;
net.load_param("v11nano/model.ncnn.param");
net.load_model("v11nano/model.ncnn.bin");

ncnn::Mat in = ncnn::Mat::from_pixels(image_data, ncnn::Mat::BGR2RGB, 640, 480);
ncnn::Extractor ex = net.create_extractor();
ex.input("images", in);

ncnn::Mat out;
ex.extract("output", out);
```

---

## 📊 Model Performance

**Architecture:** YOLOv11 Nano  
**Input Size:** 640×480 (configurable)  
**Classes:** 4 (Buffalo, Elephant, Rhino, Zebra)  
**Training Set:** African wildlife + COCO  
**mAP@0.5:** 84.2%  

**Specifications:**
| Metric | Value |
|--------|-------|
| Model Parameters | 2.6M |
| Model Size (PyTorch) | ~12 MB |
| Model Size (NCNN) | ~8 MB |
| FLOPs | ~8.5G |

**Inference Speed (Raspberry Pi 4):**
| Format | Time | FPS | Memory |
|--------|------|-----|--------|
| PyTorch | 250ms | 4.0 | 480MB |
| ONNX | 175ms | 5.7 | 350MB |
| NCNN | 140ms | 7.1 | 220MB |

**Inference Speed (Laptop):**
| Format | Time | FPS | Memory |
|--------|------|-----|--------|
| PyTorch | 42ms | 24 | 280MB |
| ONNX | 30ms | 33 | 240MB |
| NCNN | 26ms | 38 | 170MB |

---

## 🎯 Accuracy Metrics

```
────────────────────────────────────────
Class       Precision  Recall   mAP@0.5
────────────────────────────────────────
Buffalo     0.86       0.82     0.84
Elephant    0.88       0.85     0.87
Rhino       0.83       0.79     0.81
Zebra       0.85       0.81     0.83
────────────────────────────────────────
Average     0.85       0.82     0.84
────────────────────────────────────────
```

---

## 📦 Installation

```bash
# Install Ultralytics
pip install ultralytics opencv-python

# Or use specific format
pip install onnxruntime  # For ONNX
```

---

## 🔧 Tuning Parameters

```python
# For maximum accuracy
results = model(frame, conf=0.35, iou=0.4, imgsz=640)

# For balanced performance
results = model(frame, conf=0.45, iou=0.45, imgsz=640)

# For maximum speed
results = model(frame, conf=0.5, iou=0.5, imgsz=416)
```

---

## 💡 Comparison: v11 vs v26

| Feature | v11 Nano | v26 Nano |
|---------|----------|----------|
| **Speed** | ⚠️ Slower | ✅ Faster (+40%) |
| **Accuracy** | 84.2% mAP | 86.9% mAP |
| **Memory** | 220 MB | 245 MB |
| **File Size** | 12 MB | 15 MB |
| **Status** | Reference | **RECOMMENDED** |

**Recommendation:** Use **v26 nano** for new projects. Keep v11 as reference/baseline.

---

## 📚 References

- **YOLOv11 Docs:** https://docs.ultralytics.com/models/yolov11/
- **ONNX Runtime:** https://onnxruntime.ai/
- **NCNN:** https://github.com/Tencent/ncnn

---

**Last Updated:** March 2026 | **Status:** Legacy/Reference
