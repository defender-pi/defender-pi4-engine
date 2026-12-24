# DEFENDER Research Blueprint, Gaps & Validation Report

## 1. Purpose

This report defines:

- What DEFENDER currently implements.
- What can be added without Raspberry Pi, servo, or microcontroller hardware.
- What can be verified with WSL alone.
- What requires Windows + WSL.
- What cannot be verified without Pi/servo/microcontroller hardware.
- How to interpret engineering metrics without overstating the result.
- How to package the work for an IEEE-style research presentation.

This document is a validation blueprint, not a claim that every proposed capability has been demonstrated.

---

## 2. Current repository state

The following observations were made against the current workspace.

### 2.1 Verified in the current workspace

- Python compilation for `instrumentation`, `launch`, `Yolo26_v3`, and `run_on_windows_to_test` succeeded.
- `python3 -m unittest discover -s instrumentation/tests -v` passed 58 tests.
- The WSL launcher dry run succeeded.
- The standalone C++ profiler test passed.
- `bash -n launch/defender.sh` passed.
- `Yolo26_v3/model.ncnn.bin` exists.
- `Yolo26_v3/model.ncnn.param` exists.
- `Yolo26_v3/YoloV8` exists.
- The current model files are:
  - `model.ncnn.bin`: 9,546,240 bytes
  - SHA-256: `4B198A10909182C5B070D1353482D47BDB4F45AB6090ECBAEE2F4FFC5D4984D3`
  - `model.ncnn.param`: 26,708 bytes
  - SHA-256: `2040DBFC84B35F14ED4758BFB2438281F01204F70339A040353D2B7DB0C1068C`

### 2.2 Important current-state differences

The older usage guide states that the matching `model.ncnn.bin` was absent in a supplied snapshot. That is stale for the current workspace: the matching weights file now exists.

The current `Yolo26_v3/YoloV8` binary is not immediately usable in Ubuntu 24.04 WSL:

- It requires `libopencv_imgcodecs.so.4.5d`.
- It requires `libopencv_imgproc.so.4.5d`.
- It requires `libopencv_core.so.4.5d`.
- Ubuntu 24.04 WSL has OpenCV 4.6.0.
- The current binary does not contain the profiler strings expected from an `ENABLE_PROFILING=ON` build.

The current build directory does not contain `Yolo26_v3/build/YoloV8`, while `launch/profiles.yaml` expects that path. The controller therefore requires a fresh build at the configured location.

No NCNN CMake configuration was found in the common system paths or in the repository's NCNN source tree. A build/install of NCNN is required before rebuilding the engine.

### 2.3 What is not yet verified

- Live model loading.
- Live TCP inference.
- Windows camera to WSL inference.
- `/stream` and `/data` API behavior under load.
- Browser/UI synchronization.
- Sustained reliability.
- Pi performance or thermal behavior.
- Servo or microcontroller behavior.
- Physical tracking accuracy.
- Field wildlife accuracy.
- Power or energy consumption.

---

## 3. Recreate the DEFENDER blueprint

### 3.1 Minimum system topology

```text
Windows camera client
    -> capture / resize / JPEG encode
    -> TCP port 8888
WSL2 Ubuntu inference engine
    -> NCNN YOLO inference
    -> detection response
    -> /dev/shm/frame.jpg
    -> /dev/shm/data.json
Flask API
    -> /stream
    -> /data
Browser / remote consumer
```

The current implementation is a latest-frame mailbox, not a historical queue or ring buffer.

### 3.2 Required repository components

| Component | Role |
|---|---|
| `Yolo26_v3/` | C++ NCNN inference server and model assets |
| `run_on_windows_to_test/live-cam.py` | Windows camera client |
| `Yolo26_v3/defender_server.py` | Flask `/stream` and `/data` API |
| `instrumentation/cpp/` | C++ bounded profiler |
| `instrumentation/python/` | Camera, system, network and frame-flow collectors |
| `instrumentation/offline/` | Accuracy, robustness, reliability and power evaluators |
| `instrumentation/experiment_manager.py` | Experiment/session metadata |
| `instrumentation/reporting.py` | Research report generation |
| `launch/controller.py` | Profile and process lifecycle controller |
| `launch/profiles.yaml` | Profile definitions |
| `turret_target/` | Separate pan/tilt prototype |

### 3.3 Stage the integration

Do not start all components simultaneously.

1. Build and start the C++ engine.
2. Confirm port 8888 accepts a TCP client.
3. Run the Windows camera client.
4. Confirm detection count and boxes are returned.
5. Start the Flask API.
6. Confirm `/stream` and `/data`.
7. Add the browser/UI.
8. Add one profiler.
9. Repeat the baseline with the profiler enabled.
10. Add the next profiler only after the previous stage is stable.

This staged method separates software faults from measurement faults.

---

## 4. What can practically be added with only a laptop and WSL

### 4.1 High-value additions

#### Experiment identity and reproducibility

Add to every run:

- Experiment ID.
- Session ID.
- Git commit or repository hash.
- Model parameter hash.
- Model weight hash.
- Binary hash.
- Compiler and CMake options.
- OpenCV and NCNN versions.
- CPU model and RAM.
- OS/kernel.
- Camera source and resolution.
- JPEG quality.
- Input size.
- Confidence threshold.
- NMS threshold.
- Warm-up duration.
- Measurement duration.
- Network path.

This is the most important addition because it makes comparisons reproducible.

#### Baseline versus instrumented experiments

Run each workload twice:

- Normal execution.
- Same workload with the selected profiler enabled.

Report the measured overhead instead of assuming it is zero.

#### Raw-data retention

Preserve:

- Raw telemetry CSV or SQLite.
- Process stderr/stdout logs.
- Configuration JSON.
- Model hashes.
- Experiment manifest.
- Test-image manifest.
- Per-run summary.

Do not overwrite prior runs.

#### API freshness and synchronization

Add:

- Frame ID to `/stream` metadata or response headers.
- Frame ID to `/data`.
- A stale-data indicator.
- Timestamp age.
- A synchronized frame/result endpoint if exact UI alignment is required.

The current `/stream` and `/data` endpoints are independent. They do not guarantee that a browser receives a paired image and result.

#### TCP robustness

Add tests for:

- Partial `send()`.
- Partial `recv()`.
- Invalid frame sizes.
- Timeout behavior.
- Client disconnect.
- Reconnect.
- Malformed JPEG.
- Model-processing failure.
- Unexpected large payload.

The current engine is sequential and accepts one client at a time.

#### Controlled accuracy evaluation

Create a labelled test set and evaluate:

- Precision.
- Recall.
- F1.
- IoU.
- AP.
- mAP.
- Per-class metrics.
- Confusion matrix.
- Failure cases.

Phone-screen images are useful for smoke tests but are not field validation.

#### Robustness evaluation

Run controlled perturbations:

- Brightness.
- Contrast.
- Blur.
- Noise.
- Occlusion.
- Resolution scaling.
- Compression quality.
- Camera angle.
- Distance.
- Motion blur.

Keep the test set and perturbation parameters fixed.

#### Reliability and long-run testing

Measure:

- Process uptime.
- Connection failures.
- Reconnect count.
- Invalid responses.
- Stale output intervals.
- API interruption.
- Memory growth.
- Engine restart count.
- Telemetry writer failure.

Use a fixed duration and repeat the run.

#### Reproducible reporting

Use `instrumentation/reporting.py` to generate:

- Mean.
- Median/p50.
- p90/p95/p99.
- Minimum and maximum.
- Standard deviation.
- Count of valid samples.
- Confidence intervals when enough repeated trials exist.

Do not use a single average as the only result.

### 4.2 Useful but lower-priority additions

- Process health checks.
- Automatic restart policies.
- Configuration validation.
- Secure API authentication.
- TLS or protected network exposure.
- Model and binary version endpoints.
- HTTP status/error schema.
- Multi-client scheduling.
- Producer/consumer queue implementation.
- GPU or Vulkan benchmark support.
- Docker/WSL setup script.
- Automated experiment runner.
- A standardized CSV/SQLite export.
- A single HTML dashboard.

---

## 5. What cannot be verified with laptop + WSL

The following require hardware or a real field environment.

| Capability | Why laptop + WSL is insufficient |
|---|---|
| Raspberry Pi CPU/RAM performance | WSL uses the laptop Linux environment |
| Pi thermal throttling | WSL does not reliably expose laptop/Pi sensors |
| Pi power consumption | CPU utilization is not power measurement |
| Pi deployment compatibility | CPU architecture and build dependencies differ |
| Camera-to-servo delay | No servo is connected |
| Mechanical tracking accuracy | No physical pan/tilt mechanism |
| Microcontroller timing | No Arduino/ESP32 hardware |
| Servo torque or backlash | Requires physical mechanism |
| Field wildlife accuracy | Phone-screen images are not field scenes |
| Environmental reliability | Rain, dust, heat, vibration and sunlight are absent |
| Actual network range | WSL and Windows are on the same host |
| Multi-node camera capacity | Current engine accepts one client sequentially |
| Battery endurance | Requires a battery and external measurement |
| Edge power efficiency | Requires inline DC or USB power measurement |

### 5.1 What can be simulated, but not validated

- Pan/tilt angle math can be unit-tested.
- Servo commands can be generated and logged.
- A camera node can be simulated by a TCP producer.
- A serial command can be captured in a test harness.
- A Pi workload can be approximated by a laptop.
- A field scene can be approximated by a phone-screen test.

These are useful engineering checks, but they are not hardware validation.

---

## 6. Verification matrix

| Item | Current evidence | Verification method |
|---|---|---|
| Python syntax | Passed | `python -m compileall` |
| Instrumentation unit tests | 58 / 58 passed | `python -m unittest discover -s instrumentation/tests -v` |
| Launcher dry run | Passed | WSL `python3 launch/controller.py --profile normal --dry-run` |
| C++ profiler test | Passed | Compile and run `instrumentation/cpp/tests/profiler_test.cpp` |
| Shell syntax | Passed | `bash -n launch/defender.sh` |
| Model weights | Present | `test -f Yolo26_v3/model.ncnn.bin` and SHA-256 |
| Engine binary compatibility | Failed in current WSL | `ldd Yolo26_v3/YoloV8` |
| NCNN CMake package | Not found | `find` for `ncnnConfig.cmake` |
| Live model load | Not verified | Build/rebuild and start engine |
| TCP camera path | Not verified | Run camera client and inspect count/boxes |
| API `/stream` and `/data` | Not verified | Start Flask API and use `curl` |
| Browser synchronization | Not verified | Compare frame ID and timestamp |
| Pi behavior | Not applicable | Requires Pi |
| Servo behavior | Not applicable | Requires servo/microcontroller |

---

## 7. Metrics and how to interpret them

### 7.1 Latency

Do not combine these measurements:

| Metric | Interpretation |
|---|---|
| C++ inference stage | Model pipeline only |
| C++ engine processing | Engine-side preparation through serialization |
| Camera transaction | Capture/send/wait/receive/display interval |
| API freshness | Age of latest frame/data |
| Display latency | Time until visible on a monitor/browser |

A camera-side latency is not pure model inference latency.

### 7.2 Throughput

Report:

- Captured FPS.
- Submitted FPS.
- Processed FPS.
- Completed FPS.
- Lost/interrupted frames.
- Run duration.

Captured FPS is not the same as completed FPS.

### 7.3 CPU and memory

Use WSL-visible Linux metrics for WSL behavior only.

Interpret:

- CPU utilization: pressure on the WSL-visible Linux host.
- Process RSS: memory held by the engine process.
- System available memory: host/WSL memory pressure.
- CPU frequency: dynamic scaling behavior.
- Thermal values: only if the source is valid.

Do not claim Windows host CPU/RAM usage from WSL `/proc` readings.

### 7.4 Network

Use:

- Camera profiler for application-level send/wait/receive timing.
- Network monitor for interface counters and TCP retransmission trends.

Do not infer exact packet loss or one-way latency from application interruptions alone.

### 7.5 Accuracy

Accuracy requires labelled data:

- Precision.
- Recall.
- F1.
- IoU.
- AP/mAP.
- Per-class metrics.

Report the test-set source and class distribution. Do not call a phone-screen test a field accuracy result.

### 7.6 Robustness

Robustness is the change in accuracy or latency under controlled perturbations.

Report:

- Perturbation type.
- Parameter range.
- Baseline metric.
- Perturbed metric.
- Absolute change.
- Relative change.
- Failure cases.

### 7.7 Reliability

Reliability is not just uptime.

Report:

- Failure count.
- Recovery time.
- Reconnect count.
- Invalid response count.
- Stale interval duration.
- Availability.
- Memory growth slope.
- Process restart count.

### 7.8 Power and energy

CPU utilization is not power.

Use a valid:

- Inline DC/USB power meter.
- Platform-specific power sensor.
- External measurement device.

Report energy per frame and energy per successful inference only when the power source is valid.

---

## 8. Recommended experiment protocol

### 8.1 Define the experiment

Record:

```text
Experiment ID:
Session ID:
Approach: A / B / C
Inference host:
Camera host:
OS/kernel:
CPU/board:
RAM:
NCNN version:
Compiler/build type:
Model parameter hash:
Model weight hash:
Binary hash:
Input size:
JPEG quality:
Confidence:
NMS:
Camera source:
Network path:
Warm-up:
Measurement duration:
Repeat number:
```

### 8.2 Run a fair comparison

1. Use the same model and model hash.
2. Use the same input size.
3. Use the same JPEG quality.
4. Use the same camera sequence.
5. Use the same warm-up and measurement duration.
6. Repeat at least three times.
7. Change one variable at a time.
8. Keep raw files and configuration.

### 8.3 Baseline and instrumented runs

Run:

- Baseline: normal engine and camera.
- Instrumented: same workload with one profiler enabled.

Compare throughput and latency. Report the measurement overhead.

### 8.4 Statistical presentation

For repeated trials:

- Report mean and median.
- Report p50/p90/p95/p99.
- Report standard deviation.
- Report 95% confidence intervals when the sample count supports it.
- Report effect size for comparisons.
- Avoid claiming significance from one run.

A single peak FPS or average latency is not enough for an IEEE-style result.

---

## 9. Commands for current-state verification

Run from the repository root.

### 9.1 Static and source checks

```powershell
git status --short
git ls-files Yolo26_v3/model.ncnn.bin Yolo26_v3/model.ncnn.param
Get-FileHash Yolo26_v3/model.ncnn.bin,Yolo26_v3/model.ncnn.param -Algorithm SHA256
```

### 9.2 Python and instrumentation checks

```powershell
python -m compileall -q instrumentation launch Yolo26_v3 run_on_windows_to_test
python -m unittest discover -s instrumentation/tests -v
```

### 9.3 WSL checks

```powershell
wsl.exe -d Ubuntu-24.04 -e bash -lc `
  'cd /mnt/c/My_projects/.experiments/defender-research &&
   python3 launch/controller.py --profile normal --config launch/profiles.yaml --dry-run &&
   bash -n launch/defender.sh'
```

### 9.4 Binary compatibility

```powershell
wsl.exe -d Ubuntu-24.04 -e bash -lc `
  'cd /mnt/c/My_projects/.experiments/defender-research/Yolo26_v3 &&
   ldd ./YoloV8'
```

If `libopencv_*` is reported as not found, rebuild the engine against the WSL OpenCV version.

### 9.5 Locate NCNN CMake configuration

```powershell
wsl.exe -d Ubuntu-24.04 -e bash -lc `
  'find /usr/local/lib/cmake /usr/lib/cmake
   /mnt/c/My_projects/.experiments/defender-research/ncnn
   -name "ncnnConfig.cmake" -o -name "ncnn-config.cmake"'
```

If no file appears, build/install NCNN before configuring DEFENDER.

### 9.6 Rebuild the engine

```powershell
wsl.exe -d Ubuntu-24.04 -e bash -lc `
  'cd /mnt/c/My_projects/.experiments/defender-research &&
   cmake -S Yolo26_v3 -B Yolo26_v3/build
     -DCMAKE_BUILD_TYPE=Release
     -DENABLE_PROFILING=ON
     -Dncnn_DIR=/absolute/path/to/ncnn/lib/cmake/ncnn &&
   cmake --build Yolo26_v3/build --target YoloV8 --parallel'
```

The controller expects `Yolo26_v3/build/YoloV8`.

### 9.7 Verify live inference

```powershell
wsl.exe -d Ubuntu-24.04 -e bash -lc `
  'cd /mnt/c/My_projects/.experiments/defender-research/Yolo26_v3 &&
   timeout 15s ./build/YoloV8'
```

Successful evidence is:

- Model load succeeds.
- Port 8888 binds.
- The engine remains alive.
- The camera client receives a valid count/box response.

### 9.8 Verify API

```powershell
curl.exe http://127.0.0.1:5000/
curl.exe http://127.0.0.1:5000/data
curl.exe -I http://127.0.0.1:5000/stream
```

The API must be started separately because the current launcher does not manage it.

---

## 10. IEEE-style research presentation

### 10.1 Suggested paper structure

1. Abstract.
2. Introduction and problem statement.
3. Related work.
4. System architecture.
5. Experimental setup.
6. Measurement methodology.
7. Results.
8. Discussion.
9. Limitations.
10. Conclusion and future work.

### 10.2 Claim language

Use precise language:

- "On Ubuntu 24.04 WSL 2 with OpenCV 4.6.0..."
- "In the Windows-camera to WSL-inference configuration..."
- "For the tested 416 × 416 JPEG workload..."
- "The median camera transaction latency was..."
- "The current software baseline supports..."

Avoid:

- "Real-time" without a deadline.
- "Edge-optimized" without Pi measurements.
- "Field-ready" without field testing.
- "Low power" without power measurement.
- "Accurate" without labelled evaluation.
- "Reliable" without sustained failure/recovery evidence.

### 10.3 Suggested result tables

#### System configuration

| Item | Value |
|---|---|
| Host | Windows + Ubuntu 24.04 WSL 2 |
| Camera | Camera model/source |
| Model | YOLO26 NCNN |
| Input | 416 × 416 |
| JPEG quality | 80 |
| NCNN build | Version/hash |
| OpenCV | 4.6.0 |
| Repetitions | 3 or more |

#### Performance summary

| Metric | Mean | Median | p95 | p99 | Count |
|---|---:|---:|---:|---:|---:|
| C++ inference stage | | | | | |
| Engine processing | | | | | |
| Camera transaction | | | | | |
| API freshness | | | | | |
| Completed FPS | | | | | |

#### Claim evidence

| Claim | Evidence required |
|---|---|
| Model loads | Engine startup log and model hash |
| TCP path works | Valid count/boxes from camera client |
| API works | `/stream` and `/data` responses |
| Measurement overhead is acceptable | Baseline vs instrumented comparison |
| WSL performance | Repeated WSL trials |
| Pi performance | Repeated Pi trials |
| Field accuracy | Labelled field dataset |
| Servo tracking | Physical servo and timing measurement |
| Energy efficiency | External power measurement |

---

## 11. Recommended next milestone

The next milestone should be a reproducible **Approach A** validation:

1. Rebuild `Yolo26_v3/build/YoloV8` against WSL OpenCV and NCNN.
2. Verify model load and port 8888.
3. Run the Windows camera client.
4. Confirm valid detection responses.
5. Start the Flask API separately.
6. Confirm `/stream` and `/data`.
7. Run a baseline 5–10 minute trial.
8. Run the same trial with one profiler enabled.
9. Repeat at least three times.
10. Preserve raw telemetry and experiment metadata.
11. Report only WSL/Windows claims.

Only after this milestone should the project claim Pi deployment, servo integration, field accuracy, or energy efficiency.
