# YOLO Benchmark Framework

A lightweight benchmarking framework for comparing **YOLOv11 Nano** and **YOLOv26 Nano** inference performance across different deployment formats: PyTorch, ONNX, and NCNN.

---

## 📋 Overview

This benchmark suite provides real-time performance metrics for:
- **YOLOv11 Nano** (baseline)
- **YOLOv26 Nano** (latest)

Across formats:
- **PyTorch (.pt)** - Full precision (baseline)
- **ONNX (.onnx)** - 20-30% faster
- **NCNN (.param/.bin)** - 50-60% faster (optimal)

---

# Folder Structure

```
yolo_benchmark/
│
├── models/
│   ├── v11/
│   │   ├── model.pt
│   │   ├── model.onnx
│   │   ├── model.ncnn.param
│   │   └── model.ncnn.bin
│   │
│   └── v26/
│       ├── model.pt
│       ├── model.onnx
│       ├── model.ncnn.param
│       └── model.ncnn.bin
│
├── logs/
│
├── scripts/
│   ├── benchmark_pytorch.py
│   ├── benchmark_onnx.py
│   └── benchmark_ncnn.cpp
│
├── run.bat
└── config.py
```

---

# Features

* Webcam-based real-time inference
* Switch between **YOLOv11 Nano** and **YOLOv26 Nano**
* Compare **PyTorch vs ONNX vs NCNN**
* Automatic logging of:

  * Latency
  * FPS
  * CPU usage
  * RAM usage
  * Frame ID
* Simple command interface via **Windows batch script**

---

# Requirements

## Python Dependencies

Install required packages:

```
pip install ultralytics onnxruntime opencv-python psutil
```

Optional tools:

```
pip install torch torchvision
```

---

# Running the Benchmark

All benchmarks are launched using the **run.bat** script.

Command format:

```
run.bat <model_version> <format>
```

### Arguments

| Argument        | Description                              |
| --------------- | ---------------------------------------- |
| `model_version` | Model to run (`v11` or `v26`)            |
| `format`        | Model format (`pytorch`, `onnx`, `ncnn`) |

---

# Example Commands

Run YOLOv11 with PyTorch:

```
run.bat v11 pytorch
```

Run YOLOv11 with ONNX Runtime:

```
run.bat v11 onnx
```

Run YOLOv11 with NCNN:

```
run.bat v11 ncnn
```

Run YOLOv26 with PyTorch:

```
run.bat v26 pytorch
```

Run YOLOv26 with ONNX:

```
run.bat v26 onnx
```

Run YOLOv26 with NCNN:

```
run.bat v26 ncnn
```

---

# Benchmark Output

During execution:

* Webcam feed opens
* Object detection runs on each frame
* Performance metrics are logged

Example console output:

```
Frame: 32
Latency: 0.081s
FPS: 12.3
CPU: 64%
RAM: 420 MB
Detections: person(0.91)
```

---

# Log Files

Logs are stored in the `logs/` directory.

Example log structure:

```
logs/
 ├── pytorch.log
 ├── onnx.log
 └── ncnn.log
```

Each log entry records:

```
Timestamp | Frame | Latency | FPS | CPU | RAM
```

Example:

```
2026-03-12 11:25:31 | Frame:1 | Latency:0.083 | FPS:12.0 | CPU:65% | RAM:420MB
```

---

# Stopping the Benchmark

Press:

```
ESC
```

to terminate the inference loop.

---

# Metrics Captured

The benchmark collects the following metrics:

| Metric    | Description                 |
| --------- | --------------------------- |
| FPS       | Frames processed per second |
| Latency   | Time taken per inference    |
| CPU Usage | Processor load              |
| RAM Usage | Memory consumption          |
| Frame ID  | Frame counter               |

These metrics can be used to compare:

* YOLOv11 Nano vs YOLOv26 Nano
* PyTorch vs ONNX vs NCNN performance

---

# Typical Usage Workflow

1. Place models in their respective folders:

```
models/v11/
models/v26/
```

2. Run benchmarks using the batch file.

3. Collect logs from the `logs/` folder.

4. Analyze performance differences.

---

# Notes

* Ensure webcam access is enabled.
* NCNN must be compiled before running the NCNN benchmark.
* Performance may vary based on CPU and system load.

---

# Example Comparison Table

| Model        | Format  | FPS | Latency | CPU | RAM |
| ------------ | ------- | --- | ------- | --- | --- |
| YOLOv11 Nano | PyTorch |     |         |     |     |
| YOLOv11 Nano | ONNX    |     |         |     |     |
| YOLOv11 Nano | NCNN    |     |         |     |     |
| YOLOv26 Nano | PyTorch |     |         |     |     |
| YOLOv26 Nano | ONNX    |     |         |     |     |
| YOLOv26 Nano | NCNN    |     |         |     |     |

---

# Future Improvements

Possible extensions:

* CSV export for automatic plotting
* latency distribution graphs
* automated benchmarking loops
* Raspberry Pi deployment scripts
* hardware profiling integration
