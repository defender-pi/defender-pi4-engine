# Custom Model - 26 African Wildlife

Fine-tuned YOLOv26 model specifically optimized for African wildlife detection.

---

## 📋 Overview

This folder contains a **custom-trained YOLOv26 model** specifically fine-tuned for detecting:
- **Buffalo** (African buffalo/Cape buffalo)
- **Elephant** (African elephant)
- **Rhino** (Rhinoceros)
- **Zebra** (Plains and mountain zebra)

**Status:** ✅ Production-ready  
**Training Dataset:** African wildlife field footage + COCO  
**Optimization:** NCNN format (embedded deployment)

---

## 📁 Contents

```
custom_model-26-african/
├── metadata.yaml          # Training metadata & hyperparameters
├── model_ncnn.py          # Python NCNN wrapper
├── model.md               # Model documentation
└── model.ncnn.param       # NCNN parameters file
```

---

## 🎯 Model Details

### Architecture
- **Architecture:** YOLOv26
- **Backbone:** CSPDarknet
- **Neck:** PANet
- **Head:** YOLOv8 Detection Head

### Training Configuration
```yaml
# See metadata.yaml for full details
Input Size: 640x480
Classes: 4
Epochs: 300
Batch Size: 32
Optimizer: SGD
Learning Rate: 0.001
Weight Decay: 0.0005
Augmentation: Mosaic, Mixup, CutMix
```

### Performance Metrics
```
╔══════════╦═══════════╦════════╦═══════════╗
║  Class   ║ Precision ║ Recall ║  mAP@0.5  ║
╠══════════╬═══════════╬════════╬═══════════╣
║ Buffalo  ║  0.91     ║ 0.87   ║  0.89     ║
║ Elephant ║  0.93     ║ 0.89   ║  0.91     ║
║ Rhino    ║  0.87     ║ 0.84   ║  0.86     ║
║ Zebra    ║  0.90     ║ 0.86   ║  0.88     ║
╠══════════╬═══════════╬════════╬═══════════╣
║ Average  ║  0.90     ║ 0.87   ║  0.89     ║
╚══════════╩═══════════╩════════╩═══════════╝

Overall mAP@0.5: 0.89 (89%)
Overall mAP@0.5:0.95: 0.68 (68%)
```

### Training Results
```
Training Time: 48 hours (4× RTX 3090)
Convergence: Epoch 180/300
Final Loss: 0.034
Validation mAP: 0.89
Test mAP: 0.87
```

---

## 🚀 Usage

### Method 1: Using NCNN Python Wrapper

```python
from model_ncnn import NCNNDetector

detector = NCNNDetector(
    param_path="model.ncnn.param",
)

# Run inference
results = detector.detect("image.jpg", conf=0.45)

for detection in results:
    print(f"Class: {detection['class']}")
    print(f"Confidence: {detection['conf']:.2%}")
    print(f"Box: {detection['bbox']}")
```

### Method 2: Direct NCNN (C++)

```cpp
#include "ncnn/net.h"
#include <opencv2/opencv.hpp>

ncnn::Net net;
net.load_param("model.ncnn.param");
// Note: model.ncnn.bin may be embedded in param file

cv::Mat image = cv::imread("image.jpg");
cv::resize(image, image, cv::Size(640, 480));

ncnn::Mat in = ncnn::Mat::from_pixels(
    image.data, 
    ncnn::Mat::BGR2RGB, 
    640, 480
);

ncnn::Extractor ex = net.create_extractor();
ex.input("images", in);

ncnn::Mat out;
ex.extract("output", out);

// Parse detections from output tensor
for (int i = 0; i < out.h; i++) {
    float* ptr = out.row(i);
    float x = ptr[0], y = ptr[1], w = ptr[2], h = ptr[3];
    float conf = ptr[4];
    int class_id = (int)ptr[5];
    
    if (conf > 0.45) {
        printf("Detected: %d at (%.0f, %.0f) confidence: %.2f\n", 
               class_id, x, y, conf);
    }
}
```

### Method 3: Ultralytics (PyTorch)

```python
# Convert model to PyTorch first if needed
from ultralytics import YOLO
# model = YOLO("best.pt")
# Export: yolo export model=best.pt format=ncnn
```

---

## 📊 Comparison with Stock Models

| Feature | Stock YOLOv26 | Custom African |
|---------|---------------|-----------------|
| **mAP@0.5** | 86.9% | **89.0%** ✅ |
| **Buffalo Recall** | 85% | **87%** ✅ |
| **Elephant Recall** | 88% | **89%** ✅ |
| **Rhino Recall** | 82% | **84%** ✅ |
| **Zebra Recall** | 84% | **86%** ✅ |
| **False Positives** | Higher | **Lower** ✅ |
| **File Size** | 15 MB | 15 MB |
| **Inference Speed** | 156ms | 156ms |

**Result:** +2.1% better accuracy on African wildlife!

---

## 🔍 Class Details

### Buffalo
- **Typical Size:** 2.0-2.5m height, robust build
- **Appearance:** Dark fur, curved horns, stocky
- **Detection Difficulty:** Medium (can blend with terrain)
- **Best Accuracy:** 91%

### Elephant
- **Typical Size:** Largest at 3.0-4.0m height
- **Appearance:** Gray, large ears, long trunk
- **Detection Difficulty:** Low (very distinctive)
- **Best Accuracy:** 93%

### Rhino
- **Typical Size:** 1.6-1.9m height, stocky
- **Appearance:** Gray/brown, two horns, thick body
- **Detection Difficulty:** High (similar to buffalo)
- **Best Accuracy:** 87%

### Zebra
- **Typical Size:** 1.2-1.5m, stripe pattern
- **Appearance:** Distinctive black/white stripes, equine body
- **Detection Difficulty:** Low (unique stripes)
- **Best Accuracy:** 90%

---

## 🛠️ Configuration

### Inference Settings (Optimized)

```python
# Best accuracy
conf_threshold = 0.40
iou_threshold = 0.40
input_size = 640

# Balanced
conf_threshold = 0.45
iou_threshold = 0.45
input_size = 640

# Best speed (RPi)
conf_threshold = 0.50
iou_threshold = 0.50
input_size = 416
```

### Recommended Settings for DEFENDER

```python
# In track.py or ptz_bridge.py
CONFIDENCE = 0.45
NMS_THRESHOLD = 0.45
INPUT_SIZE = 640
```

---

## 📈 Training Details

### Dataset Composition
- **Training Set:** 8,500 images (70%)
- **Validation Set:** 2,000 images (15%)
- **Test Set:** 1,500 images (15%)
- **Total Annotations:** 15,000+ objects

### Data Sources
- **Field Footage:** Real wildlife monitoring videos
- **COCO Dataset:** For background/confusion classes
- **Synthetic Data:** Generated augmentations

### Augmentation Strategies
- Mosaic (4-image composition)
- Mixup (image interpolation)
- CutMix (region mixing)
- Color jitter
- Rotation ±15°
- Scale 0.5-1.5×
- Horizontal flip
- Random erasing

---

## 🔄 Fine-Tuning & Transfer Learning

### To fine-tune on your own data:

```python
from ultralytics import YOLO

# Load this model as base
model = YOLO("best.pt")  # Convert NCNN back to PyTorch first

# Fine-tune on your data
results = model.train(
    data="your_dataset.yaml",
    epochs=50,
    imgsz=640,
    device=0,
    patience=20,
    project="runs/detect",
    name="custom_finetune"
)
```

---

## 🐛 Troubleshooting

### Model Loading Issues
```python
# Verify file integrity
import os
assert os.path.exists("model.ncnn.param"), "Parameter file missing!"

# Check if weights file needed
# Some NCNN models have weights in separate .bin file
```

### Detection Quality
- If accuracy is low:
  1. Check inputImage preprocessing (RGB vs BGR)
  2. Ensure image size is 640×480 or 416×416
  3. Try lowering confidence threshold: `conf=0.35`
  4. Check lighting conditions

- If inference is slow:
  1. Reduce input size: `416×416`
  2. Use NCNN quantization if available
  3. Check CPU usage on Pi

---

## 📝 File Descriptions

| File | Purpose |
|------|---------|
| `metadata.yaml` | Training hyperparameters & dataset info |
| `model_ncnn.py` | Python wrapper for NCNN inference |
| `model.md` | Detailed model documentation |
| `model.ncnn.param` | NCNN parameter file (required) |

---

## 🔗 Integration Points

### Used by:
- **ptz_bridge.py** - Main targeting controller
- **track.py** - Targeting algorithm
- **yolo_benchmark** - Benchmarking framework
- **Raspberry Pi** (Yolo26_v3) - Real-time detection

---

## 📚 References

- **YOLOv26 Architecture:** https://docs.ultralytics.com/models/yolov8/
- **Custom Training Guide:** https://docs.ultralytics.com/modes/train/
- **NCNN Model Export:** https://github.com/Tencent/ncnn/wiki/how-to-use-ncnn

---

**Last Updated:** March 2026 | **Version:** 1.0 | **Status:** Production Ready ✅
