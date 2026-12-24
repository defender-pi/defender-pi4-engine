# DEFENDER — Edge-AI Wildlife Detection & Tracking System
**An edge-computing project for detecting selected wildlife species using deep learning, optimized inference, network-based video processing, and pan-tilt camera tracking.**

---

## Overview
DEFENDER is an edge-AI wildlife detection project designed around the deployment of lightweight object detection models on resource-constrained computing devices.

The system uses a YOLO-based detection pipeline with **NCNN-optimized inference in C++**, allowing image frames captured on a separate client device to be transmitted to an inference engine for processing. Detection results are returned to the client, where bounding boxes, class labels, confidence scores, and runtime diagnostics are displayed.

The project also includes a pan-tilt tracking prototype using Arduino-controlled servos, a benchmarking suite for comparing model deployment formats, and an experimental instrumentation framework for evaluating system performance and reliability.

The primary detection classes configured in the application are:

- Buffalo
- Elephant
- Rhino
- Zebra

## Key Components

### 1. Edge Inference Engine
The core inference engine is implemented in C++ using:

- **YOLO26 Nano** – object detection model.
- **NCNN** – lightweight neural network inference framework.
- **OpenCV** – image processing and computer vision.
- **OpenMP** – CPU parallelization support.

The engine loads the NCNN model files, processes incoming image frames, performs object detection, and generates bounding-box information.

### 2. Network-Based Camera Processing
DEFENDER separates image acquisition from model inference.

A Python camera client captures frames and communicates with the inference engine over TCP.

The communication workflow is:

1. Capture an image using a webcam.
2. Resize the frame to the configured input resolution.
3. Encode the image into JPEG format.
4. Transmit the encoded frame to the inference server.
5. Receive the number of detected objects.
6. Receive bounding-box coordinates, class identifiers, and confidence scores.
7. Render the detection results on the client-side video feed.

The client also includes connection retry handling and runtime diagnostics.

### 3. Pan-Tilt Target Tracking
The repository includes an Arduino-based pan-tilt tracking prototype.

Its components include:

- Arduino servo control.
- Two-axis pan-tilt movement.
- Python-based target coordinate calculations.
- Serial communication between the host and microcontroller.
- Servo angle calculation using geometric relationships.

The tracking prototype uses detected object coordinates to calculate horizontal and vertical movement angles.

**Note:** The tracking components are maintained separately from the primary TCP inference pipeline. Their complete hardware integration should be treated as a separate deployment configuration.

### 4. Model Benchmarking Framework
A separate benchmarking suite supports comparisons between:

| Model | Deployment format |
|-------|-------------------|
| YOLOv11 Nano | PyTorch |
| YOLOv11 Nano | ONNX |
| YOLOv11 Nano | NCNN |
| YOLOv26 Nano | PyTorch |
| YOLOv26 Nano | ONNX |
| YOLOv26 Nano | NCNN |

The benchmarking implementation includes:

- Inference latency measurement.
- FPS measurement.
- CPU and memory monitoring.
- Frame-level logging.
- Experiment output logs.

This framework provides a basis for evaluating different model formats and deployment approaches.

### 5. Experimental Instrumentation
DEFENDER includes a separate instrumentation framework for measuring runtime behavior and conducting structured experiments.

Its components include:

| Component | Purpose |
|-----------|---------|
| C++ Profiler | Measures inference-engine processing stages |
| Camera Profiler | Measures camera acquisition and frame-processing stages |
| System Monitor | Collects system resource measurements |
| Network Monitor | Observes network-related measurements |
| Frame Flow Analyzer | Analyzes frame-processing flow |
| Accuracy Evaluator | Evaluates detection results against labelled data |
| Robustness Evaluator | Supports robustness evaluation |
| Reliability Evaluator | Supports reliability experiments |
| Power/Energy Evaluator | Supports power and energy evaluation |
| Experiment Manager | Maintains experiment manifests and metadata |
| Report Generator | Produces research-oriented reports |

Telemetry collection is disabled by default and can be enabled independently of the normal inference pipeline.

Collected measurements can be persisted in CSV and SQLite formats.

---

## System Architecture

```text
flowchart TD
    A[Camera / Webcam] --> B[Python Camera Client]
    B --> C[Frame Resize]
    C --> D[JPEG Encoding]
    D --> E[TCP Communication]
    E --> F[C++ Inference Server]
    F --> G[NCNN Runtime]
    G --> H[YOLO26 Nano Model]
    H --> I[Object Detection Results]
    I --> E
    E --> J[Python Client]
    J --> K[Bounding Box Rendering]
    K --> L[Live Detection Display]

    I -.-> M[Target Coordinates]
    M -.-> N[Pan-Tilt Tracking Prototype]
    N -.-> O[Arduino / Servo Motors]
```

The benchmarking and instrumentation modules operate as supporting evaluation components rather than being mandatory stages of the detection pipeline.

---

## Technology Stack

| Category | Technologies |
|----------|--------------|
| Programming Languages | C++, Python |
| Deep Learning | YOLO11 Nano, YOLO26 Nano |
| Inference Runtime | NCNN, ONNX Runtime, PyTorch |
| Computer Vision | OpenCV |
| Parallel Computing | OpenMP |
| Communication | TCP/IP, Serial Communication |
| Embedded Systems | Arduino, Servo Motors |
| Data Collection | CSV, SQLite, JSONL |
| Build System | CMake, GCC/G++ |
| Experimental Evaluation | Python-based instrumentation |

---

## Repository Structure

```text
DEFENDER/
│
├── Yolo26_v3/
│   ├── defender_server.py
│   ├── yolov8main.cpp
│   ├── yoloV8.cpp
│   ├── yoloV8.h
│   ├── CMakeLists.txt
│   └── model.ncnn.param
│
├── model26-african+coco/
│   └── Model files
│
├── v11nano/
│   └── YOLOv11 Nano model files
│
├── v26nano/
│   └── YOLOv26 Nano model files
│
├── run_on_windows_to_test/
│   └── live-cam.py
│
├── turret_target/
│   ├── arduino/
│   │   ├── app.py
│   │   ├── Angles.py
│   │   └── code.ino
│   └── serial_test/
│
├── yolo_benchmark/
│   ├── scripts/
│   │   ├── benchmark_pytorch.py
│   │   ├── benchmark_onnx.py
│   │   └── benchmark_ncnn.cpp
│   ├── build_ncnn.sh
│   └── run.sh
│
├── instrumentation/
│   ├── cpp/
│   ├── python/
│   ├── offline/
│   ├── tests/
│   ├── config.py
│   ├── telemetry.py
│   ├── experiment_manager.py
│   └── reporting.py
│
├── launch/
│   ├── controller.py
│   ├── defender.sh
│   └── profiles.yaml
│
└── ncnn/
    └── NCNN framework source
```

---

## Installation and Setup

### Prerequisites
The primary inference engine requires:

- Linux or WSL2 Ubuntu environment.
- C++ compiler with C++11 support.
- CMake.
- OpenCV development libraries.
- NCNN built and installed.
- OpenMP.
- Python 3.
- A webcam or compatible camera client.

### 1. Clone the Repository

```bash
git clone <repository-url>
cd DEFENDER
```

### 2. Install System Dependencies
On Ubuntu:

```bash
sudo apt update

sudo apt install -y \
    build-essential \
    cmake \
    git \
    libopencv-dev \
    libomp-dev \
    python3 \
    python3-pip
```

### 3. Build NCNN
NCNN must be built and installed before compiling the inference engine.

Refer to the official NCNN build instructions:

[https://github.com/Tencent/ncnn](https://github.com/Tencent/ncnn)

Ensure the NCNN CMake package is accessible to the project.

### 4. Configure and Build the Inference Engine
From the repository root:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
    -Dncnn_DIR=/path/to/ncnn/lib/cmake/ncnn
```

Compile:

```bash
cmake --build Yolo26_v3/build --parallel
```

The resulting executable is:

```text
Yolo26_v3/build/YoloV8
```

Ensure the corresponding model parameter and weight files are available at the paths expected by the inference executable.

### 5. Install Python Dependencies
The camera client uses OpenCV and NumPy.

```bash
pip install opencv-python numpy
```

Additional dependencies may be required for individual benchmarking and instrumentation modules.

---

## Running the Detection Pipeline

### Start the Inference Engine
After building the executable, start the inference server:

```bash
./Yolo26_v3/build/YoloV8
```

The TCP inference server uses port `8888` in the configured deployment.

### Start the Camera Client
From the repository root:

```bash
python3 run_on_windows_to_test/live-cam.py --wsl
```

For a remote inference engine:

```bash
python3 run_on_windows_to_test/live-cam.py --ip <ENGINE_IP>
```

The client captures webcam frames, sends them to the inference engine, receives detection results, and displays the annotated video.

Press `q` to exit the camera application.

---

## Running the Benchmark Suite
The benchmark launcher supports different model versions and inference formats.

From the `yolo_benchmark` directory:

```bash
./run.sh <model> <format>
```

Supported model identifiers:

```text
v11nano
v26nano
```

Supported formats:

```text
pytorch
onnx
ncnn
```

Examples:

```bash
./run.sh v11nano pytorch
```

```bash
./run.sh v26nano onnx
```

```bash
./run.sh v26nano ncnn
```

The NCNN benchmark requires its executable to be built beforehand.

Benchmark logs are stored in the `yolo_benchmark/logs/` directory.

---

## Experimental Instrumentation
The instrumentation framework supports configurable execution profiles.

From the repository root:

```bash
chmod +x launch/defender.sh
```

Start the desired profile:

```bash
./launch/defender.sh normal
```

Available profiles:

| Profile | Description |
|---------|-------------|
| `normal` | Production inference without additional instrumentation modules |
| `lightweight` | Basic C++, camera, system and network profiling |
| `performance` | Lightweight profiling with frame-flow analysis |
| `accuracy` | Accuracy evaluation profile |
| `endurance` | System/network monitoring and reliability evaluation |
| `full_research` | Combined research-oriented instrumentation profile |

Stop the controller using:

```text
Ctrl + C
```

Telemetry and experiment outputs are written to the configured instrumentation output directory.

For detailed configuration and offline evaluation instructions, refer to:

- `instrumentation/README.md`
- `instrumentation/USAGE.md`

---

## WSL 2 Instrumentation and Testing
The instrumentation launcher is compatible with Ubuntu WSL 2. Run these commands from the repository root inside WSL.

### 1. Validate a profile without starting processes

```bash
python3 launch/controller.py \
  --profile normal \
  --config launch/profiles.yaml \
  --dry-run
```

The dry-run command validates the profile and configuration without starting the production engine or instrumentation modules.

### 2. Build the C++ engine for WSL
The existing `Yolo26_v3/build/YoloV8` binary is not present in a fresh checkout. Build it in WSL using an installed NCNN CMake configuration directory:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DENABLE_PROFILING=ON \
  -Dncnn_DIR=<path-to-ncnn-cmake-config>

cmake --build Yolo26_v3/build --target YoloV8
```

Replace `<path-to-ncnn-cmake-config>` with the directory containing `ncnnConfig.cmake` or `ncnn-config.cmake`.

### 3. Start a profile

```bash
chmod +x launch/defender.sh
./launch/defender.sh normal
```

The controller checks port `8888`. If an engine is already running there, it does not restart it.

### 4. Run the camera client from WSL
The `lightweight` and `performance` profiles start the camera client with their default target. To explicitly route a separately launched client to an engine in the same WSL instance:

```bash
python3 run_on_windows_to_test/live-cam.py --profile --wsl
```

For a custom engine IP:

```bash
python3 run_on_windows_to_test/live-cam.py \
  --profile \
  --ip <engine-ip>
```

WSL2 camera access is not guaranteed by default. A camera device must be visible inside WSL, which may require USB device passthrough or equivalent configuration.

### 5. WSL output locations
The launcher writes telemetry and controller summaries to:

```text
instrumentation_output/launch/telemetry.csv
instrumentation_output/launch/telemetry.sqlite
instrumentation_output/launch/collector_failures.jsonl
instrumentation_output/launch/active_modules.json
```

The WSL runtime provides `/proc`, `/sys`, `/dev/shm`, Python 3, and OpenCV. OpenCV and camera availability should still be checked in the target WSL distribution before running a live camera experiment.

---

## Testing
The instrumentation framework includes Python unit tests.

Run them from the repository root:

```bash
python3 -m unittest discover -s instrumentation/tests -v
```

The C++ profiler also includes a standalone test:

```bash
g++ -std=c++11 -pthread \
    -Iinstrumentation/cpp \
    instrumentation/cpp/profiler.cpp \
    instrumentation/cpp/tests/profiler_test.cpp \
    -o /tmp/defender_profiler_test
```

Execute:

```bash
/tmp/defender_profiler_test
```

---

## Pan-Tilt Controller Usage
The pan-tilt controller is a separate hardware prototype.

Run it from the repository root:

```bash
python3 turret_target/arduino/app.py --wsl
```

For a custom Flask backend IP:

```bash
python3 turret_target/arduino/app.py --ip <ENGINE_IP>
```

The controller currently opens the serial device `COM6` at 9600 baud. Update the serial-device configuration in `turret_target/arduino/app.py` when using a different port or operating system.

The target-coordinate helper is in `turret_target/arduino/Angles.py`.

The controller uses the following coordinate and gain calculations in
`turret_target/arduino/app.py`:

```python
Z_real = 8000 / h
X_real = dx * (6.3 / h) * GAIN_X
Y_real = dy * (6.3 / h) * GAIN_Y

GAIN_X = 2.5
GAIN_Y = 2.0
ANGLE_GAIN = 2
```

The servo output is clamped to the 0–180 degree range by the angle helper.

---

## Troubleshooting

### Pi not connecting
- Check the target IP address.
- Verify Tailscale with `tailscale status`.
- Check firewall rules.

### ESP32 or Arduino not responding
- Verify the serial port in the controller configuration.
- Check the configured baud rate.
- Ensure GPIO pins match the firmware configuration.

### Low FPS
- Reduce frame resolution.
- Use NCNN instead of PyTorch.
- Check CPU usage while the engine is running.

### Poor detection accuracy
- Switch to a more suitable model.
- Adjust confidence thresholds.
- Verify lighting and camera conditions.

### WSL camera unavailable
- Confirm the camera device is visible inside WSL.
- Configure USB device passthrough or an equivalent camera-access method.
- Verify OpenCV can open the target camera device.

---

## Project Objectives

- Explore lightweight deep learning inference on edge-computing platforms.
- Implement an optimized C++ inference pipeline using NCNN.
- Separate camera acquisition and inference through network communication.
- Develop wildlife-specific object detection capabilities.
- Explore coordinate-based pan-tilt target tracking.
- Compare inference performance across different model formats.
- Evaluate runtime latency, throughput, resource utilization and reliability.
- Establish a structured framework for repeatable experiments.

---

## Current Scope and Limitations

- Detection classes are configured for buffalo, elephant, rhino and zebra.
- The primary inference pipeline uses a fixed-size frame-processing and TCP communication protocol.
- Camera acquisition and inference are separate processes.
- Pan-tilt control components are maintained as a separate prototype.
- Benchmark execution depends on the availability of the corresponding model weights and runtimes.
- Accuracy, robustness, reliability and power evaluation require appropriate datasets, measurements and experiment configurations.
- Performance results depend on the deployment hardware, model configuration and execution environment.

The repository contains experimental and research-oriented components. Not every module is required for normal detection operation.

---

## Future Development
Potential areas for further development include:

- Integration of detection and pan-tilt tracking into a unified deployment workflow.
- Improved target selection and multi-object tracking.
- Extended field testing under varying environmental conditions.
- Automated experiment comparison and visualization.
- Further optimization of inference latency and memory consumption.
- Evaluation of detection performance on edge hardware under sustained workloads.

---

## Documentation

- [Usage, Testing & Measurement Manual](docs/DEFENDER_USAGE_TESTING_MEASUREMENT_GUIDE.md)
- [Architecture & Engineering Notes](docs/DEFENDER_ARCHITECTURE_NOTES.md)
- [Research Blueprint, Gaps & Validation Report](docs/DEFENDER_RESEARCH_BLUEPRINT_GAPS_AND_VALIDATION.md)

### What the manual covers

- **Approach A:** Windows camera → WSL2 inference → RAM outputs → Flask API → browser/remote consumer.
- **Approach B:** Laptop camera → Raspberry Pi 4/5 inference and API.
- **Approach C:** Proposed independent camera node, edge inference and pan/tilt tracking.
- Exact setup and execution sequences.
- Normal versus instrumented execution.
- Unit testing and integration testing.
- Performance measurements and experiment methodology.
- API and UI validation.
- Troubleshooting.
- Experiment reporting templates.
- Explicit limitations and non-applicable measurements.

### Verification performed

- Python compilation: passed.
- Launcher dry run: passed.
- Instrumentation unit tests: 58 / 58 passed.

One important outstanding dependency: the repository does not contain the matching `model.ncnn.bin` weights file. These checks therefore do not establish that live inference works.

### Recommended development lifecycle

Use Approach A as the standard development and benchmarking environment, Approach B for actual edge-deployment validation, and Approach C as the final integration target. This provides a coherent development-to-deployment lifecycle rather than three disconnected demonstrations.

---

## Detailed Documentation
See the existing component documentation for additional details:

- [Yolo26_v3/README.md](Yolo26_v3/README.md)
- [turret_target/README.md](turret_target/README.md)
- [model26-african+coco/README.md](model26-african+coco/README.md)
- [v26nano/README.md](v26nano/README.md)
- [v11nano/README.md](v11nano/README.md)
- [instrumentation/README.md](instrumentation/README.md)
- [instrumentation/USAGE.md](instrumentation/USAGE.md)

---

## Acknowledgements
DEFENDER builds upon open-source computer vision and inference technologies, including:

- [NCNN](https://github.com/Tencent/ncnn)
- [OpenCV](https://opencv.org/)
- [Ultralytics](https://github.com/ultralytics/ultralytics)

Please refer to the respective projects for their licensing and attribution requirements.

---

## License
BSD 3-Clause License - See the `LICENSE` file.

## Contributing
To add improvements:

1. Test on actual hardware.
2. Benchmark performance changes.
3. Update relevant documentation.
4. Document configuration changes.

## Support
For issues or questions:

1. Check the component documentation.
2. Review benchmark results.
3. Check the system architecture.
4. Run the camera client and inspect its local OpenCV preview.

---

**DEFENDER — Exploring practical edge AI for wildlife detection and monitoring.**
