# DEFENDER — Usage, Testing & Measurement Manual

> **Document purpose:** Operational guide for development, controlled testing, performance measurement, and deployment planning across the three DEFENDER deployment approaches.
>
> **Implementation baseline:** This guide is based on the supplied repository snapshot. It distinguishes functionality visible in the code from proposed architecture that still requires implementation or integration.

---

## 1. Deployment approaches and intended use

DEFENDER has three deployment approaches. They are not three equally mature versions of the same system.

| Approach | Compute / inference node | Camera node | Main purpose | Status in this repository |
|---|---|---|---|---|
| **A. Laptop + WSL2** | Linux inference engine inside WSL2 Ubuntu on a Windows laptop | Windows laptop webcam; phone screen can display test images | Primary development, repeatable testing, profiling and UI/API development | Best-supported development arrangement; validate model asset and launch-path prerequisites |
| **B. Raspberry Pi 4/5** | Raspberry Pi running Linux, C++/NCNN engine and local API | Separate Windows/Linux laptop webcam client | Edge-device deployment and resource/performance evaluation | Core TCP client/server and RAM-backed API components exist; Pi-specific build and hardware validation required |
| **C. Proposed field deployment** | Raspberry Pi or another edge computer | Independent camera node: microcontroller-capable camera, CCTV/IP camera, or dedicated Pi camera node; pan/tilt mechanism where appropriate | Intended operational wildlife-monitoring architecture | Proposed target architecture; not fully implemented as one integrated, production-ready system |

**Recommended workflow:** develop and debug with A, validate the edge deployment with B, and use the findings to implement and verify C. Do not use C as the only development/test platform: it introduces camera hardware, mounting, power, networking and environmental variables that make software debugging harder.

### 1.1 Important distinction: current implementation versus intended design

The supplied code currently implements these concrete behaviours:

- A Python camera client captures webcam frames, mirrors the image, resizes to **416 × 416**, JPEG-encodes at quality **80**, and sends each frame to TCP port **8888**.
- The C++ server receives the JPEG, decodes it, runs NCNN inference, and returns a detection count followed by fixed-size detection records.
- The C++ engine writes the most recent JPEG and detection JSON to `/dev/shm/frame.jpg` and `/dev/shm/data.json`, using temporary files and rename operations.
- `Yolo26_v3/defender_server.py` serves the latest RAM-backed image at `/stream` and latest JSON at `/data`.
- The camera client can render the returned bounding boxes locally. A separate browser UI can consume `/stream` and `/data`.

The current RAM-backed output is a **latest-frame mailbox**, not a historical frame store, ring buffer, message queue or multi-frame RAM database. A new frame replaces the previous one. The Flask service exposes the latest state; it does not provide an archive of all frames.

The following items are **not present as a complete integrated pipeline in the supplied snapshot**:

- A separate Flask/API process that is automatically launched by `launch/controller.py`.
- A multi-frame RAM queue or ring buffer with consumer acknowledgement.
- A fully integrated independent camera microcontroller/CCTV ingestion adapter.
- A complete closed-loop pan/tilt controller connected to the main C++ inference server.
- A production-grade multi-client inference scheduler or concurrent inference workers.

Treat these as implementation extensions, not as already-delivered capabilities.

---

## 2. Architecture overview

### 2.1 Approach A — Windows camera client, WSL2 inference host

```text
PHONE SCREEN
(test wildlife images / short clips)
       |
       v
WINDOWS LAPTOP WEBCAM
       |
       v
Windows Python camera client
  - capture
  - mirror
  - resize to 416x416
  - JPEG quality 80
       |
       | TCP :8888
       | localhost for same machine
       | LAN / Tailscale IP for remote client
       v
WSL2 UBUNTU
  C++ inference server
       |
       +--> JPEG decode
       +--> NCNN / YOLO detection
       +--> detection response to camera client
       |
       +--> /dev/shm/frame.jpg
       +--> /dev/shm/data.json
                  |
                  v
       Flask API (separate process)
          /stream
          /data
                  |
          +-------+--------+
          |                |
          v                v
      Browser UI       Other client
      on laptop        on LAN/Tailscale
```

The camera client and inference server are request/response coupled: the client sends a frame and waits for its detection response before proceeding to the next frame. The Flask consumer is a separate read-only latest-output path. It does not take frames away from the TCP inference connection.

### 2.2 Approach B — Laptop camera client, Raspberry Pi inference host

```text
PHONE SCREEN -> LAPTOP WEBCAM -> PYTHON CAMERA CLIENT
                                      |
                                      | TCP :8888
                                      | LAN or Tailscale
                                      v
                               RASPBERRY PI 4/5
                               Linux + C++ + NCNN
                                      |
                         +------------+------------+
                         |                         |
                         v                         v
                 TCP detection response      /dev/shm outputs
                         |                   frame.jpg/data.json
                         v                         |
                 Laptop local overlay              v
                                           Flask API :5000
                                                  |
                                           Browser / consumer
```

The laptop is a camera/input node. The Pi is the inference and output/API node. The Pi must build and run the C++ engine natively for its CPU architecture; do not copy an x86-64 WSL executable to the Pi.

### 2.3 Approach C — Proposed camera-node and tracking deployment

```text
Independent camera node
(USB/IP camera, CCTV, camera Pi,
or suitable camera microcontroller)
              |
              | frame transport / camera adapter
              v
       Raspberry Pi edge host
       - input adapter
       - frame validation
       - inference queue (to be implemented)
       - NCNN inference
       - latest result / event output
       - API / stream service
              |
       +------+-----------------+
       |                        |
       v                        v
 Monitoring UI             Tracking controller
 / remote consumer          (to be integrated)
                                  |
                                  v
                           Pan/tilt servos
```

Approach C is the target system design, not the current test procedure. The camera transport must be selected and implemented for the chosen camera. A microcontroller camera node, CCTV camera and Raspberry Pi camera node do not necessarily use the same protocol or provide the same frame format, resolution, timing or network interface.

The pan/tilt mechanism should only be enabled after detection coordinates, camera geometry, servo limits, target selection and safe movement behaviour have been validated independently.

---

## 3. Repository paths used in this guide

Commands below assume the repository root is the current directory.

| Path | Role |
|---|---|
| `Yolo26_v3/yolov8main.cpp` | C++ TCP inference server |
| `Yolo26_v3/yoloV8.cpp`, `yoloV8.h` | Model loading and detection implementation |
| `Yolo26_v3/model.ncnn.param` | Model graph/parameter file |
| `Yolo26_v3/model.ncnn.bin` | Required model weights; must be supplied and matched to the `.param` file |
| `Yolo26_v3/defender_server.py` | Flask `/stream` and `/data` API |
| `run_on_windows_to_test/live-cam.py` | Camera client with optional camera profiling |
| `live-cam.py` | Another camera-client copy; check which copy you intend to maintain |
| `launch/defender.sh` | Shell entry point for the experiment controller |
| `launch/controller.py` | Profile and process orchestration |
| `launch/profiles.yaml` | Profile definitions |
| `instrumentation/` | Telemetry, monitors, profilers and offline evaluators |
| `yolo_benchmark/` | Model-format benchmarking scripts |
| `turret_target/` | Separate pan/tilt and serial-control prototype |

**Model-file gate:** the supplied archive contains `model.ncnn.param` but does not contain the matching `model.ncnn.bin`. The C++ engine explicitly loads both files. A fresh build cannot complete model initialization until the correct matching weights file is provided. Do not substitute a `.bin` from a different model export.

**Working-directory gate:** the C++ engine loads `model.ncnn.param` and `model.ncnn.bin` by relative path. Run the executable with its working directory set to the directory containing those two files, or change the code/configuration to use explicit model paths. The current launcher defaults to the repository root, while the supplied `.param` is under `Yolo26_v3/`; this needs to be reconciled before relying on launcher-managed engine startup.

---

## 4. Common prerequisites

### 4.1 WSL2 / Ubuntu

Install the build and runtime dependencies in the Ubuntu environment:

```bash
sudo apt update
sudo apt install -y \
  build-essential cmake git pkg-config \
  libopencv-dev libomp-dev \
  python3 python3-venv python3-pip
```

Create a virtual environment if desired:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install numpy opencv-python flask flask-cors psutil
```

The instrumentation modules primarily read Linux `/proc` and `/sys`. Run them inside WSL or native Linux, not from a regular Windows Python interpreter.

### 4.2 Windows camera-client environment

Install Python 3 on Windows and, in PowerShell, create a separate environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install opencv-python numpy
```

Run the camera client from the Windows environment. Keep the Windows camera client dependencies separate from the WSL inference dependencies.

If PowerShell blocks activation, use the Python executable directly:

```powershell
.\.venv\Scripts\python.exe --version
```

### 4.3 NCNN build prerequisite

Build/install NCNN for the target operating system and CPU architecture. Use the official NCNN project instructions:

- https://github.com/Tencent/ncnn

For WSL x86-64, build an x86-64 Linux NCNN library. For Raspberry Pi, build or install an ARM-compatible Linux NCNN library on the Pi or using a correctly configured cross-compilation toolchain.

The repository's `Yolo26_v3/CMakeLists.txt` contains a machine-specific default `ncnn_DIR`. Override it with the NCNN CMake package path for the machine being built.

---

## 5. Approach A — Laptop + WSL2: setup and first successful run

### 5.1 Confirm the Windows-to-WSL network route

For a camera client running on Windows and an engine running in WSL2 on the same laptop, first try the script's `--wsl` mode:

```powershell
python .\run_on_windows_to_test\live-cam.py --wsl
```

The script targets `127.0.0.1:8888` in this mode. This relies on the Windows-to-WSL localhost forwarding available in the WSL networking configuration.

If localhost forwarding is unavailable or the Windows and WSL networking modes require a different route, obtain the WSL IP from Ubuntu:

```bash
hostname -I
```

Then use the explicit address from Windows:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <WSL_IP>
```

Do not assume the WSL IP is permanent. Re-check it after WSL/network restarts if using a direct WSL address.

### 5.2 Build the inference engine

From the repository root in WSL:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DCMAKE_BUILD_TYPE=Release \
  -Dncnn_DIR=/absolute/path/to/ncnn/lib/cmake/ncnn

cmake --build Yolo26_v3/build --target YoloV8 --parallel
```

Replace the `ncnn_DIR` path with the actual installed NCNN CMake package path.

Check the executable:

```bash
file Yolo26_v3/build/YoloV8
```

Check that the model files are present:

```bash
ls -lh Yolo26_v3/model.ncnn.param Yolo26_v3/model.ncnn.bin
```

If the `.bin` file is missing, stop here and obtain the matching model weights. Do not proceed on the assumption that the parameter file alone is sufficient.

### 5.3 Start the C++ engine

Use a terminal in WSL:

```bash
cd Yolo26_v3
./build/YoloV8
```

Expected startup messages include model loading success and the server listening on port 8888.

If the executable does not exist at that location, check the CMake build output and target path. If model loading fails, verify the current working directory and exact model filenames.

In another WSL terminal, verify the listener:

```bash
ss -ltnp | grep ':8888'
```

The engine binds to `INADDR_ANY`, so it listens on the available interfaces, subject to WSL/network/firewall rules.

### 5.4 Start the Windows camera client

In PowerShell from the repository root:

```powershell
python .\run_on_windows_to_test\live-cam.py --wsl
```

For a separate Windows camera machine on the same LAN:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <WSL_REACHABLE_IP>
```

For a Tailscale-connected camera machine:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <WSL_TAILSCALE_IP>
```

The last mode only works if the WSL host is actually reachable over Tailscale. Tailscale installed on Windows does not automatically guarantee that a WSL service is reachable through the Windows Tailscale address in every WSL network mode. Verify the route and port before testing.

The client opens camera index `0`, mirrors the captured frame, resizes to 416 × 416 and sends JPEG data. Press `q` in the OpenCV display to exit.

### 5.5 Start the Flask output API

The API is a separate process. In another WSL terminal:

```bash
python3 -m pip install flask flask-cors
python3 Yolo26_v3/defender_server.py
```

The service binds to `0.0.0.0:5000`.

Open these endpoints on the WSL host:

- `http://127.0.0.1:5000/` — API status text
- `http://127.0.0.1:5000/stream` — latest JPEG as an MJPEG stream
- `http://127.0.0.1:5000/data` — latest detection JSON

For another machine, use the WSL-reachable LAN/Tailscale address:

```text
http://<WSL_REACHABLE_IP>:5000/stream
http://<WSL_REACHABLE_IP>:5000/data
```

Ensure the firewall and network route permit TCP port 5000.

**What the endpoints return:**

- `/stream` serves the most recently written JPEG. It does not draw detection boxes into the image.
- `/data` returns an object containing `frame_id`, `timestamp` and `boxes`.
- Each box contains `x`, `y`, `w`, `h`, `label` and `prob`.
- Coordinates refer to the 416 × 416 inference image. A consumer rendering at another size must scale the coordinates.
- The API serves the latest output only. It does not expose a historical frame list.

A browser UI can request `/stream` as an image source and poll `/data` for the current boxes. The frontend must align the image and JSON from the latest frame; the current API does not provide a transactional paired-frame fetch or a frame-history endpoint.

### 5.6 Phone-screen pseudo-wildlife test

This is a useful repeatable development stimulus when a real wildlife camera scene is unavailable.

1. Open a clear wildlife image on a phone.
2. Set phone brightness to a fixed level and disable adaptive brightness for the session.
3. Place the phone in the camera's field of view.
4. Fix the laptop/phone positions; avoid changing distance and angle between repeated runs.
5. Use a mix of images: one animal, multiple animals, no animal, small subject, large subject, partial occlusion and cluttered backgrounds.
6. Keep the room lighting reasonably constant.
7. Record the image set, phone brightness, camera distance, camera resolution and test order.
8. Run the same sequence for each experiment profile and hardware configuration.

For an overhead-like view, angle the phone screen and camera to approximate the intended field of view, but record the angle. A phone screen is a **pseudo-scene**, not a substitute for field footage: it introduces display refresh, moiré, glare, pixel-grid and screen-reflection effects.

This method is suitable for checking the camera-to-engine path, repeatability, detection response, basic latency and UI rendering. It is not sufficient by itself to establish field accuracy, wildlife detection recall, environmental robustness or real-world false-alarm rates.

---

## 6. Approach B — Raspberry Pi 4/5 inference host

### 6.1 Prepare the Pi

Use a 64-bit Raspberry Pi OS / Debian-based Linux installation where supported by the chosen NCNN build.

Update the system:

```bash
sudo apt update
sudo apt install -y \
  build-essential cmake git pkg-config \
  libopencv-dev libomp-dev \
  python3 python3-venv python3-pip
```

Create a Python environment for the API and instrumentation:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install numpy flask flask-cors psutil
```

Do not install the Windows camera client on the Pi unless the Pi is also being used as a camera node.

### 6.2 Build NCNN and DEFENDER for the Pi

Install/build an ARM-compatible NCNN library on the Pi. Confirm the architecture:

```bash
uname -m
```

Common 64-bit Pi systems report `aarch64`.

Configure the DEFENDER build using the Pi's NCNN package path:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DCMAKE_BUILD_TYPE=Release \
  -Dncnn_DIR=/absolute/path/to/pi/ncnn/lib/cmake/ncnn

cmake --build Yolo26_v3/build --target YoloV8 --parallel
```

Place the matching `model.ncnn.param` and `model.ncnn.bin` in `Yolo26_v3/`, or modify the model-loading paths to a known model directory.

The supplied repository snapshot does not include the matching `.bin` weights file. The model must be supplied before the Pi engine can load successfully.

### 6.3 Start the Pi inference engine

On the Pi:

```bash
cd Yolo26_v3
./build/YoloV8
```

Confirm port 8888:

```bash
ss -ltnp | grep ':8888'
```

Find the Pi's LAN address:

```bash
hostname -I
```

If using Tailscale:

```bash
tailscale ip -4
```

### 6.4 Start the Pi API

In a second Pi terminal:

```bash
source .venv/bin/activate
python3 Yolo26_v3/defender_server.py
```

Check locally:

```bash
curl http://127.0.0.1:5000/
curl http://127.0.0.1:5000/data
```

The stream endpoint can be opened in a browser:

```text
http://<PI_IP>:5000/stream
```

### 6.5 Start the laptop camera node

On the Windows laptop:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <PI_LAN_IP>
```

Or over Tailscale:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <PI_TAILSCALE_IP>
```

The script's default Pi address is a hard-coded Tailscale address in the current source. Prefer the explicit `--ip` option for controlled experiments, and update the hard-coded default before distributing the client.

### 6.6 Pi-specific measurements

Measure the Pi independently from the laptop camera client:

- Pi CPU utilization and per-core utilization.
- Pi process RSS and total memory availability.
- CPU frequency and temperature.
- Pi throttling flags, if exposed by the OS.
- Engine inference-stage latency.
- Pi network receive/transmit throughput.
- Camera-client end-to-end transaction latency on the laptop.
- API freshness and stream delivery rate.

The system monitor reads Linux `/proc` and `/sys`. Some thermal, frequency and throttling fields are platform-specific. An unavailable field must be treated as unavailable, not as zero.

For a Pi 4/5 comparison, keep the same model files, input size, JPEG quality, camera workload, run duration, warm-up period and measurement method. Record Pi model, RAM size, OS image, cooling, power supply, storage and ambient temperature.

---

## 7. Approach C — proposed independent camera node and tracking

Approach C should be developed as a sequence of separately testable interfaces.

### 7.1 Camera-node interface

First decide which input source is being integrated:

| Camera source | Typical integration direction | Important checks |
|---|---|---|
| USB camera attached to a laptop/Pi | OpenCV/V4L2 capture | Device index, resolution, frame rate, exposure |
| CCTV / IP camera | RTSP or vendor-supported stream | Authentication, codec, stream delay, reconnect |
| Raspberry Pi camera node | Camera stack + network transport | Capture API, encoding, CPU load, dropped frames |
| Camera microcontroller | Device-specific camera and network protocol | Available RAM, JPEG support, packet size, transport reliability |

The current `live-cam.py` is a laptop webcam TCP client. It is not a generic adapter for every CCTV or microcontroller camera. A new adapter should produce the same agreed input contract: timestamped frame, dimensions, encoding, source ID and sequence/frame ID.

### 7.2 Recommended staged integration

1. **Input-only test:** prove the camera node can capture and transmit frames without inference.
2. **Transport test:** measure frame size, send time, receive time, loss, reconnect behaviour and sustained throughput.
3. **Inference test:** connect the source to the existing C++ engine and verify detections.
4. **Output test:** verify `/stream` and `/data` or the replacement output API.
5. **Tracking test without motors:** calculate target centre and desired pan/tilt angles, but log commands instead of moving servos.
6. **Servo bench test:** use a safe, unloaded mechanism; verify limits, neutral position, direction and emergency stop.
7. **Integrated tracking test:** enable movement only after coordinate transforms and command rate limits are validated.
8. **Field test:** begin with a fixed camera and no automatic actuation; then test tracking under supervision.

### 7.3 Tracking-specific measurements

- Detection-to-command delay.
- Target-centre estimation error.
- Pan and tilt command values.
- Servo response time.
- Overshoot and oscillation.
- Lost-target duration.
- Reacquisition time.
- Command rate and dropped commands.
- Mechanical travel limits and safety-stop events.

The current repository's Arduino/Python turret prototype is separate from the primary C++ TCP inference loop. Do not assume the current main engine automatically commands the servos. The integration interface, target-selection policy and safety behaviour still need to be defined and tested.

---

## 8. Normal run versus instrumented run

### 8.1 Normal runtime

Use a normal run to establish whether the end-to-end application works without optional monitoring overhead.

Minimum components:

1. C++ inference engine.
2. One camera client.
3. Flask API only if browser/API output is being tested.

The engine itself does not require Flask for the TCP client to receive detection results. Flask is needed for the separate `/stream` and `/data` consumer path.

### 8.2 Current launcher profiles

The current profile file defines:

| Profile | Declared modules | Practical interpretation from current controller |
|---|---|---|
| `normal` | none | Starts production engine only |
| `lightweight` | C++ profiler, camera profiler, system monitor, network monitor | Starts mapped Python processes for camera, system and network; C++ profiler must be compiled into the engine |
| `performance` | lightweight plus frame-flow analyzer | Same caveats, plus frame-flow analyzer |
| `accuracy` | accuracy evaluator | Offline evaluator is not automatically launched by the controller |
| `endurance` | system monitor, network monitor, reliability evaluator | System/network processes are mapped; reliability evaluator requires separate offline/API use |
| `full_research` | all listed modules | Not all declared modules have controller process commands; offline evaluators/reporting are not automatically executed |

**Important launcher limitation:** `MODULE_COMMANDS` currently maps `camera_profiler` to `run_on_windows_to_test/live-cam.py --profile`, which starts a camera client process on the same Linux/WSL host as the controller. This is not the desired Windows-camera-node arrangement when the camera is attached to Windows. In that case, do not blindly use `lightweight` or `performance` expecting the Windows camera client to be profiled by the WSL controller. Run the Windows client with `--profile` separately and ensure its telemetry output and experiment/session IDs are configured deliberately.

Also note:

- The launcher starts the Flask API nowhere; start `defender_server.py` separately.
- `cpp_profiler` is compiled into the C++ engine and enabled at build time; it is not a standalone child process.
- Accuracy, robustness, reliability, power/energy and reporting modules need explicit offline/API invocation with suitable inputs.
- The controller's production-port check only tests whether a TCP connection can be made to local port 8888. It does not verify model health.
- The controller only stops the production process if it started that process itself.
- The production command's working directory must contain the model files because model paths are relative.
- The configured experiment duration is recorded in metadata; the current controller does not enforce an automatic timed stop.

### 8.3 Controller dry run

From the repository root in WSL/Linux:

```bash
python3 launch/controller.py --profile normal --dry-run
```

This validates profile parsing without starting production or telemetry processes.

Check all declared profiles:

```bash
for profile in normal lightweight performance accuracy endurance full_research; do
  python3 launch/controller.py --profile "$profile" --dry-run || break
done
```

A successful dry run only validates configuration parsing and supported-module names. It does not prove that every module will actually launch or that the engine/model can run.

### 8.4 Starting the controller

The shell entry point is:

```bash
chmod +x launch/defender.sh
./launch/defender.sh normal
```

Before using this command, resolve the working-directory/model-path mismatch described in Section 3. The controller's default production command is `Yolo26_v3/build/YoloV8` with the repository root as its working directory, but the engine looks for model files in its current working directory. Either adjust the engine to use explicit model paths, arrange the model files in the launch working directory, or change the launcher to start the engine with `Yolo26_v3` as its working directory while preserving repository-root paths for instrumentation modules.

For a Windows camera node, start the camera client separately from Windows. Do not let the WSL controller start a second camera client accidentally.

---

## 9. Test plan: run in this order

The following sequence is designed to isolate failures. Do not start with a full-research profile.

### Test 0 — static repository and configuration checks

From repository root:

```bash
python3 -m compileall -q instrumentation launch Yolo26_v3 run_on_windows_to_test
python3 launch/controller.py --profile normal --dry-run
```

Check expected files:

```bash
test -f Yolo26_v3/model.ncnn.param && echo "param present"
test -f Yolo26_v3/model.ncnn.bin && echo "weights present"
```

The second check is expected to fail until the matching weights file is supplied in the provided snapshot.

### Test 1 — unit tests for instrumentation

```bash
python3 -m unittest discover -s instrumentation/tests -v
```

This tests instrumentation components and their expected behaviours. It does not test live camera capture, a real NCNN model, network reachability between machines, Raspberry Pi thermals or field detection accuracy.

Compile and run the standalone C++ profiler test:

```bash
g++ -std=c++11 -pthread \
  -Iinstrumentation/cpp \
  instrumentation/cpp/profiler.cpp \
  instrumentation/cpp/tests/profiler_test.cpp \
  -o /tmp/defender_profiler_test

/tmp/defender_profiler_test
```

### Test 2 — engine-only startup

Start the engine from the directory containing both model files:

```bash
cd Yolo26_v3
./build/YoloV8
```

In another terminal:

```bash
ss -ltnp | grep ':8888'
```

Pass criteria:

- Model loads successfully.
- Port 8888 is listening.
- No repeated bind or model-load errors.
- Engine remains alive while idle.

### Test 3 — camera-to-engine TCP path

On the Windows camera node:

```powershell
python .\run_on_windows_to_test\live-cam.py --ip <ENGINE_IP>
```

Pass criteria:

- Client connects.
- The engine reports a connected client.
- The camera display updates.
- Detection boxes appear for supported visible classes when confidence exceeds the configured threshold.
- No repeated invalid detection counts or immediate disconnects.

The current C++ engine uses a single accepted client and processes that client's frames sequentially. Run one camera client during baseline testing.

### Test 4 — RAM output and API

On the inference host:

```bash
ls -lh /dev/shm/frame.jpg /dev/shm/data.json
cat /dev/shm/data.json
```

Start the API:

```bash
python3 Yolo26_v3/defender_server.py
```

Test the JSON endpoint:

```bash
curl -s http://127.0.0.1:5000/data
```

Test the stream endpoint in a browser:

```text
http://127.0.0.1:5000/stream
```

Pass criteria:

- `frame.jpg` is refreshed as new frames are processed.
- `data.json` is valid JSON and contains a changing `frame_id`.
- `/data` returns valid JSON.
- `/stream` displays a live/latest-frame stream.
- If the engine stops, the Flask stream's stale-frame logic stops yielding the old frame after its configured freshness interval.

### Test 5 — remote consumer

From a second device on the same LAN or Tailscale network:

```bash
curl -s http://<INFERENCE_HOST_IP>:5000/data
```

Open:

```text
http://<INFERENCE_HOST_IP>:5000/stream
```

Pass criteria:

- TCP port 5000 is reachable from the second device.
- JSON is readable.
- MJPEG stream is viewable.
- The displayed frame updates while the camera client is sending frames.

Test port 8888 separately from the camera node. A reachable Flask port does not prove that the inference port is reachable.

### Test 6 — profiling smoke test

Build the engine with the C++ profiler enabled:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DCMAKE_BUILD_TYPE=Release \
  -DENABLE_PROFILING=ON \
  -Dncnn_DIR=/absolute/path/to/ncnn/lib/cmake/ncnn

cmake --build Yolo26_v3/build --target YoloV8 --parallel
```

The C++ profiler is optional and disabled by default. Its output is JSONL, with the default path under `instrumentation_output/cpp_telemetry.jsonl` unless overridden.

Run the camera client with profiling enabled:

```powershell
python .\run_on_windows_to_test\live-cam.py --profile --ip <ENGINE_IP>
```

The Windows camera profiler writes to the Windows process's configured telemetry output. It does not automatically merge into the WSL/Pi telemetry database merely because the camera client talks to that engine. For cross-machine experiments, copy/export the client telemetry after the run or implement a deliberate central telemetry collector. Do not have independent processes write concurrently to the same CSV/SQLite file over a network share.

### Test 7 — controlled duration / endurance

Run a fixed workload for a preselected duration (for example, 10 minutes for a smoke endurance run, then longer runs after the system is stable).

Record:

- Start and end wall-clock time.
- Hardware and software configuration.
- Test image sequence and order.
- Whether the camera client reconnected.
- Whether the engine or API restarted.
- Any queue overflow or collector failure counters.
- Whether output frame IDs continued to advance.
- CPU, memory, temperature and throttling state.

The current launcher records an optional experiment duration in metadata but does not enforce it. Use an external timer or stop the process manually with `Ctrl+C`.

---

## 10. What to measure, where, and why

### 10.1 Measurement matrix

| Measurement | Source/component | What it tells you | Applicable to |
|---|---|---|---|
| Camera capture time | Camera profiler | Time spent obtaining a frame from the camera | A, B, C after adapter integration |
| Resize time | Camera profiler | Cost of converting input to 416 × 416 | A, B, C |
| JPEG encode time | Camera profiler | Camera-node compression cost | A, B, C |
| JPEG size | Camera profiler | Encoded payload size and bandwidth driver | A, B, C |
| TCP send time | Camera profiler | Time to hand frame bytes to the socket | A, B, C |
| Response wait | Camera profiler | Time waiting for inference response after send | A, B, C |
| Count/box receive time | Camera profiler | Detection-response receive cost | A, B, C |
| Request-response duration | Camera profiler | Camera-side end-to-end transaction time | A, B, C |
| Display processing | Camera profiler | Local overlay/HUD/display work | A, B; C if UI exists |
| Input preparation | C++ profiler | Engine-side image preparation | A, B, C |
| Resize + color conversion | C++ profiler | NCNN input image conversion stage | A, B, C |
| NCNN tensor preparation | C++ profiler | Input tensor setup | A, B, C |
| Inference + output extraction | C++ profiler | Combined NCNN inference/output extraction stage | A, B, C |
| Box decode + confidence filtering | C++ profiler | Combined detection decode/filter stage | A, B, C |
| NMS | C++ profiler | Non-maximum suppression time | A, B, C |
| Detection serialization | C++ profiler | Packaging detection results for TCP | A, B, C |
| Total engine processing | C++ profiler | Engine-side processing duration | A, B, C |
| CPU utilization | System monitor | Compute pressure on inference host | A, B |
| Process RSS / system memory | System monitor | Memory use and memory pressure | A, B |
| CPU frequency | System monitor | Frequency changes under load | A, B, hardware-dependent |
| Temperature / throttling | System monitor | Thermal/power constraint indicators | Mainly Pi; WSL availability limited |
| Interface throughput | Network monitor | Bytes and estimated throughput at OS interface | A, B |
| TCP retransmission counters | Network monitor | Network-level retransmission trend | A, B, platform-dependent |
| Frame-flow counts | Frame-flow analyzer | Captured/submitted/processed/completed flow | Only where its source telemetry is connected |
| API freshness | API/client-side test | Age of the latest frame/data | A, B, C after integration |
| Accuracy metrics | Offline accuracy evaluator | Precision/recall and related labelled-data metrics | All, with annotated data |
| Robustness metrics | Offline robustness evaluator | Detection behaviour under defined perturbations | All, with controlled test set |
| Reliability metrics | Offline reliability evaluator | Failures, recovery and availability under defined trials | All, with defined event logs |
| Power/energy | Offline evaluator + external/OS measurements | Energy cost of a run | Pi with suitable measurement source; laptop only with a valid source |

### 10.2 Do not confuse these latency values

There are several different timings:

1. **Inference-stage latency:** measured inside the C++ model pipeline.
2. **Engine processing latency:** engine-side processing measured by the C++ profiler.
3. **Camera transaction latency:** from the camera client's pre-send transaction start through receipt of the detection response and client processing.
4. **API freshness delay:** age difference between the latest inference output timestamp and the time a consumer receives it.
5. **Display latency:** time until the result is actually rendered on a monitor/browser.

They are not interchangeable. Do not report the camera HUD latency as pure model inference latency. The camera HUD measures a broader client-side interval and includes transport and response waiting.

### 10.3 Useful summary statistics

For latency and processing-time measurements, report:

- Count of valid samples.
- Mean.
- Median / p50.
- p90.
- p95.
- p99.
- Minimum and maximum.
- Standard deviation.

For throughput, report:

- Captured FPS.
- Submitted FPS.
- Completed FPS.
- Frames lost/interrupted.
- Run duration.

For reliability, report:

- Connection attempts and failures.
- Reconnection count.
- Engine process restarts.
- API interruptions.
- Invalid responses.
- Missing/stale output intervals.

For resource use, report:

- Average and peak CPU.
- Average and peak RSS.
- Available system memory.
- Temperature range.
- Throttling events, if available.

A single peak FPS or one average latency value is not enough for a meaningful comparison.

---

## 11. Measurement methodology: make comparisons fair

Use the same protocol for each experiment.

### 11.1 Define the experiment

Record:

```text
Experiment ID:
Session ID:
Approach: A / B / C
Inference host:
Camera host:
CPU / board:
RAM:
OS and kernel:
NCNN version/build:
Compiler and build type:
Model filename / hash:
Input size:
JPEG quality:
Confidence threshold:
NMS threshold:
Camera source:
Network type:
Camera distance / angle:
Phone test-image sequence:
Warm-up duration:
Measurement duration:
Profile:
```

### 11.2 Separate warm-up from measured samples

1. Start the engine and camera.
2. Wait for model initialization and stable frame flow.
3. Run a warm-up period (for example, 60 seconds).
4. Do not include warm-up samples in the reported measurement window.
5. Run the fixed measurement period (for example, 5–10 minutes for an initial comparison).
6. Stop cleanly and allow telemetry to flush.
7. Repeat the same experiment at least three times for a useful initial comparison.

The exact durations should be selected based on the test objective. Keep them identical when comparing two configurations.

### 11.3 Baseline versus instrumented run

Run two separate experiments:

- **Baseline:** normal engine + camera client, with optional profilers disabled.
- **Instrumented:** same workload and hardware with the selected profiler/monitor enabled.

Compare baseline and instrumented throughput/latency. This estimates measurement overhead. Do not assume the monitoring framework has zero overhead.

### 11.4 Change one variable at a time

For example, when comparing WSL and Pi:

- Keep model and model hash identical.
- Keep 416 × 416 input size identical.
- Keep JPEG quality 80.
- Keep the same phone images and order.
- Keep camera distance and angle fixed.
- Keep the same warm-up and measurement durations.
- Change only the inference host.

When testing LAN versus Tailscale, keep the inference host and camera workload unchanged; change only the network path.

### 11.5 Record both local and remote network conditions

For remote runs, record:

- LAN or Tailscale.
- Approximate physical distance/network topology.
- Wi-Fi or Ethernet.
- Signal quality if available.
- VPN status.
- Whether camera and inference host are on the same subnet.
- Whether the test crosses an internet/WAN path.

Tailscale is a connectivity/security overlay, not a guarantee of low latency. Its route may be direct or relay-mediated; record the actual conditions where possible.

---

## 12. How to use the instrumentation components

### 12.1 Camera profiler

The camera profiler is integrated into `run_on_windows_to_test/live-cam.py` and is optional.

Run:

```powershell
python .\run_on_windows_to_test\live-cam.py --profile --ip <ENGINE_IP>
```

It measures capture, resize, JPEG encoding, TCP transmission, response wait, count/box reception, transaction, display processing and frame processing, plus counters such as capture/submission/completion, reconnects and invalid responses.

The profiler aggregates measurements in bounded windows before emitting telemetry. A report therefore represents aggregates, not necessarily one CSV row per frame.

### 12.2 C++ inference profiler

Build with:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DCMAKE_BUILD_TYPE=Release \
  -DENABLE_PROFILING=ON \
  -Dncnn_DIR=/absolute/path/to/ncnn/lib/cmake/ncnn

cmake --build Yolo26_v3/build --target YoloV8 --parallel
```

The C++ profiler reports these stages:

- Input image preparation.
- Image resize and color conversion (combined).
- NCNN input tensor preparation.
- NCNN inference and output extraction (combined).
- Bounding-box decoding and confidence filtering (combined).
- NMS.
- Detection serialization.
- Total engine processing.

Some stages are deliberately combined because the underlying NCNN operation performs multiple actions together. Do not claim that the profiler separately measures resize versus color conversion or inference versus output extraction.

### 12.3 System monitor

Run standalone on the inference host:

```bash
python3 -m instrumentation.python.system_monitor
```

It reads Linux `/proc` and `/sys`. Use it on WSL for WSL-visible Linux process/system measurements, and on the Pi for Pi measurements.

It does not measure Windows host resource usage from inside WSL. If Windows host CPU/GPU/RAM is required, collect it separately on Windows and align timestamps in the experiment record.

### 12.4 Network monitor

Run standalone:

```bash
python3 -m instrumentation.python.network_monitor
```

It reads OS interface counters and TCP counters. It does **not** capture packet payloads, run active network probes or directly measure one application's exact wire latency. Use the camera profiler for application-level send/response timing.

### 12.5 Frame-flow analyzer

The frame-flow analyzer reads telemetry from a configured CSV or SQLite source. It is not a packet/frame broker and does not itself intercept the inference pipeline.

Its source must contain the expected camera event records. Configure the source path deliberately:

```bash
export DEFENDER_FRAME_FLOW_SOURCE_PATH=instrumentation_output/launch/telemetry.csv
export DEFENDER_FRAME_FLOW_SOURCE_FORMAT=csv
python3 -m instrumentation.python.frame_flow_analyzer
```

If camera telemetry is being written on Windows while the analyzer runs in WSL/Pi, first export/copy the file or implement a central collector. A local WSL analyzer cannot read a Windows process's in-memory metrics.

### 12.6 Offline accuracy, robustness, reliability and power evaluators

These are evaluation components, not live monitoring daemons. They require the correct input artefacts and explicit Python API configuration.

Use them only after collecting the required data:

- **Accuracy:** requires labelled ground truth matched to model predictions.
- **Robustness:** requires a defined set of controlled input perturbations and evaluation criteria.
- **Reliability:** requires defined run/event records and failure criteria.
- **Power/energy:** requires a valid power/energy measurement source. CPU utilization is not a substitute for power measurement.
- **Reporting:** requires completed experiment results and metadata.

Refer to `instrumentation/USAGE.md` and the class/configuration definitions in `instrumentation/offline/` before invoking these APIs. Do not report accuracy, robustness, energy or reliability numbers merely because the corresponding module exists.

---

## 13. API and UI validation

The Flask API currently has two principal consumer endpoints.

| Endpoint | Method | Content | Intended use |
|---|---|---|---|
| `/` | GET | Status text | Basic service check |
| `/stream` | GET | Multipart MJPEG | Live/latest image display |
| `/data` | GET | JSON | Detection metadata and bounding boxes |

Example JSON shape:

```json
{
  "frame_id": 123,
  "timestamp": 1790000000.123,
  "boxes": [
    {
      "x": 100.0,
      "y": 80.0,
      "w": 120.0,
      "h": 90.0,
      "label": 1,
      "prob": 0.91
    }
  ]
}
```

The values above are illustrative only. The live endpoint returns actual values from the running engine.

A simple HTML page can:

1. Display `/stream`.
2. Poll `/data` at a controlled interval.
3. Draw boxes on a transparent canvas above the image.
4. Convert 416 × 416 model coordinates to the displayed image dimensions.
5. Show `frame_id`, timestamp, class and confidence.
6. Display a stale-data indicator if the frame ID stops changing.

Because `/stream` and `/data` are separate HTTP requests, a simple page may briefly overlay boxes from a slightly different latest frame than the displayed JPEG. For a robust synchronized UI, extend the API to return a frame ID with the image or publish a paired frame/result object.

Do not expose port 5000 or 8888 to the public internet without authentication, access control and a deliberate network-security design. Tailscale access should be restricted to trusted devices/users.

---

## 14. What is applicable and what is not in each approach

| Measurement / test | A: Laptop + WSL2 | B: Pi inference | C: proposed camera + tracking |
|---|---|---|---|
| C++ inference latency | Yes | Yes | Yes |
| Camera capture/encode latency | Windows client profiler | Laptop client profiler | Requires camera adapter instrumentation |
| Inference-host CPU/RAM | WSL-visible Linux metrics | Pi Linux metrics | Edge host metrics |
| Windows host CPU/RAM | Separate Windows tool required | Separate laptop tool if needed | Depends on camera node |
| Pi temperature/throttling | No, not for laptop CPU; WSL sensors may not expose host thermal data | Yes, if OS exposes it | Yes, if Pi edge host |
| LAN/Tailscale throughput | Yes | Yes | Yes, once transport exists |
| API stream and JSON | Yes | Yes | Yes, if API is deployed |
| Phone-screen pseudo-scene | Yes | Yes | Useful during adapter development, not field validation |
| Labelled accuracy | Yes, with labelled images | Yes, with same labelled set | Yes, with field-representative labels |
| Power/energy | Only with a valid external/OS source | Best with inline USB-C/DC power measurement | Depends on complete system power measurement |
| Camera-to-servo delay | Not applicable unless turret is attached | Only if turret is integrated | Core integration measurement |
| Mechanical tracking accuracy | Not applicable to laptop-only simulation | Requires connected mechanism | Yes, after safe integration |
| Wildlife field reliability | No | Limited field trial possible | Required before operational claims |

### 14.1 Important non-applicability rules

- Do not claim Pi thermal performance from a WSL laptop run.
- Do not claim Windows host utilization from Linux `/proc` readings inside WSL.
- Do not claim camera-to-servo latency if the servo is not connected to the detection pipeline.
- Do not claim field accuracy from phone-screen images.
- Do not claim energy efficiency from CPU utilization alone.
- Do not claim packet loss from application-level interrupted transactions alone.
- Do not claim multi-camera capacity from a server that accepts and processes one client connection at a time.
- Do not claim a queue-based producer/consumer architecture from the current latest-frame `/dev/shm` files.
- Do not interpret unavailable sensors as zero.
- Do not combine metrics from different machines or clocks without preserving source host and timestamp context.

---

## 15. Troubleshooting checklist

### Camera client cannot connect

1. Confirm the C++ engine is running.
2. Check `ss -ltnp | grep ':8888'` on the inference host.
3. Confirm the camera client uses the correct `--wsl` or `--ip` option.
4. Check Windows Defender Firewall / Linux firewall rules.
5. Test port 8888 from the camera host.
6. Confirm that the selected WSL network route is reachable.
7. Check whether another engine is already bound to port 8888.

### Model loading fails

1. Confirm both `model.ncnn.param` and matching `model.ncnn.bin` exist.
2. Confirm they are from the same export.
3. Run the executable with the model directory as the current working directory.
4. Check NCNN architecture/build compatibility.
5. Check file permissions.

### Engine works but API has no image/data

1. Confirm the active C++ source writes `/dev/shm/frame.jpg` and `/dev/shm/data.json`.
2. Check those files update during incoming frames.
3. Start `Yolo26_v3/defender_server.py` separately.
4. Check that Flask and Flask-CORS are installed.
5. Confirm `/dev/shm` exists and is writable.
6. Check whether the API is serving stale output because the engine stopped.

### Browser shows image but no boxes

1. `/stream` returns the JPEG without drawing boxes.
2. `/data` returns boxes separately.
3. Confirm the frontend polls `/data`.
4. Confirm class IDs and coordinates are interpreted correctly.
5. Scale coordinates from 416 × 416 to the rendered image size.
6. Account for the fact that `/stream` and `/data` are not transactionally synchronized.

### Profiler produces no records

1. Confirm the camera client was launched with `--profile`.
2. Confirm the C++ engine was rebuilt with `-DENABLE_PROFILING=ON`.
3. Check the configured telemetry and profiler output paths.
4. Confirm the process can write to the output directory.
5. Check `collector_failures.jsonl` and profiler failure output.
6. Remember that the C++ profiler and Python camera profiler are separate data sources.

### Launch controller behaves unexpectedly

1. Run `--dry-run` to validate profile parsing.
2. Check `launch/profiles.yaml` is JSON-compatible despite its `.yaml` extension.
3. Check the working directory and relative paths.
4. Check whether port 8888 is already occupied.
5. Inspect `instrumentation_output/launch/active_modules.json`.
6. Remember that the controller does not launch Flask and does not automatically execute offline evaluators.
7. Avoid using a profile that launches a second camera client on WSL when the real camera is attached to Windows.

---

## 16. Suggested experiment programme

Use this order to build evidence incrementally.

| Stage | Configuration | Objective | Evidence to retain |
|---|---|---|---|
| 1 | A, normal | Prove baseline end-to-end operation | Engine logs, client run notes, sample API response |
| 2 | A, C++ profiler | Understand inference-stage cost | C++ profiler JSONL |
| 3 | A, camera profiler | Understand camera and transaction cost | Camera telemetry |
| 4 | A, system/network monitors | Understand host and interface behaviour | CSV/SQLite telemetry |
| 5 | A, Flask consumer | Validate latest-frame API and browser display | API checks, stream recording/screenshots |
| 6 | A, LAN/Tailscale | Compare network paths | Camera transaction and network counters |
| 7 | B, same workload | Measure actual Pi edge performance | Pi telemetry, model/build details |
| 8 | A vs B controlled comparison | Compare host capability under same workload | Repeated experiment summaries |
| 9 | Labelled dataset | Evaluate accuracy | Dataset version, predictions, metrics |
| 10 | Robustness/endurance | Evaluate defined failure and perturbation scenarios | Trial logs and evaluator outputs |
| 11 | C, camera adapter only | Validate independent camera transport | Source timestamps, frame IDs, loss/reconnect data |
| 12 | C, tracking bench | Validate safe control integration | Target error, command/servo logs, safety checks |
| 13 | C, supervised field test | Validate real operating conditions | Field dataset, environmental conditions, incidents |

For each stage, preserve the raw logs and experiment manifest. Do not retain only a final chart or average.

---

## 17. Minimum experiment report template

Copy this template for every measured run:

```text
# DEFENDER Experiment Record

Experiment ID:
Session ID:
Date/time:
Approach: A / B / C
Purpose:

INFERENCE HOST
Device / board:
CPU:
RAM:
OS / kernel:
NCNN build:
Compiler:
Build type:
Model file / hash:
C++ profiler enabled: yes/no

CAMERA NODE
Device:
Camera:
Capture resolution:
Input resolution: 416x416
JPEG quality: 80
Source: webcam / phone-screen / CCTV / camera-node
Camera distance:
Camera angle:
Test image sequence:

NETWORK
Path: localhost / LAN / Tailscale
Transport:
Ethernet / Wi-Fi:
Client IP:
Inference host IP:

RUN
Profile:
Warm-up:
Measurement duration:
Number of repetitions:
Frames captured:
Frames submitted:
Frames completed:
Interrupted transactions:
Reconnects:

RESULTS
Inference mean / p50 / p95 / p99:
Engine processing mean / p50 / p95 / p99:
Camera transaction mean / p50 / p95 / p99:
Completed FPS:
CPU average / peak:
RSS average / peak:
Temperature range:
Throttling events:
Network throughput:
API freshness:
Accuracy metrics (if labelled):
Power / energy (if measured):

OBSERVATIONS
Errors:
Bottleneck suspected:
Unexpected behaviour:
Limitations:
Next action:

ARTIFACTS
Telemetry CSV:
Telemetry SQLite:
C++ profiler JSONL:
Collector failure log:
Experiment manifest:
Test images / labels:
Screenshots / recordings:
```

---

## 18. Current implementation caveats to resolve before production claims

The supplied code should be treated as a development/research baseline until these points are addressed or verified:

1. **Model weights:** the matching `model.ncnn.bin` is absent from the supplied archive.
2. **Model path:** model paths are relative to process working directory; the current controller default does not naturally match the model file location.
3. **Controller profile semantics:** some profile modules are declared but not mapped to child processes.
4. **Camera profiler placement:** the controller's camera-profiler command starts a camera client on the controller host; it does not remotely instrument the Windows camera process.
5. **Flask lifecycle:** the API is not started or stopped by the launcher.
6. **Latest-frame storage:** `/dev/shm` holds the latest JPEG/JSON pair, not a frame queue or historical store.
7. **API synchronization:** `/stream` and `/data` are separate endpoints and do not guarantee an atomic paired response to the browser.
8. **Single-client engine:** the C++ server accepts a client and processes its frames sequentially before accepting another client.
9. **Socket robustness:** review partial `send()` handling, receive failures, disconnect handling, malformed frame sizes and connection timeouts before relying on long unattended runs.
10. **Security:** the TCP inference service and Flask API bind to all interfaces; there is no authentication layer in the supplied code.
11. **Tracking integration:** the turret prototype is separate from the main inference pipeline.
12. **Power measurement:** a valid hardware measurement source is needed before reporting energy consumption.
13. **Accuracy evaluation:** a labelled dataset and defined evaluation protocol are required.
14. **Thermal measurements:** WSL cannot be assumed to expose Windows laptop thermal sensors; Pi thermal metrics are platform-specific.
15. **Long-run validation:** run sustained tests and verify cleanup, reconnect, stale-output handling and telemetry integrity.

---

## 19. Recommended operating policy

- Use **Approach A** as the default development and controlled pseudo-scene testing environment.
- Use **Approach B** to establish actual edge-device performance and validate deployment constraints.
- Develop **Approach C** as a staged integration project; do not mix camera, network, inference and servo debugging into one first test.
- Start with `normal`, then enable one measurement layer at a time.
- Use the same workload and configuration for comparisons.
- Preserve raw measurements and experiment metadata.
- Clearly label simulated, laboratory, edge-device and field results.
- Report only metrics that were actually measured by a suitable source.

**DEFENDER should be evaluated as a complete edge-AI system, but each layer must first be tested independently.**

## 20. Verification performed against the supplied repository snapshot

The following checks were run against the uploaded source snapshot while preparing this manual:

- Python bytecode compilation for `instrumentation`, `launch`, `Yolo26_v3` and `run_on_windows_to_test`: passed.
- `python3 launch/controller.py --profile normal --dry-run`: passed.
- `python3 -m unittest discover -s instrumentation/tests -v`: **58 tests passed**.

These checks validate the Python syntax, launcher dry-run path and the included instrumentation unit tests in the review environment. They do **not** validate a live camera, Windows-to-WSL networking, NCNN model loading, Raspberry Pi deployment, Flask streaming under load, servo movement or field performance. The matching `model.ncnn.bin` was not present in the uploaded archive, so a live inference run could not be verified from this snapshot.
