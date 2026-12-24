# DEFENDER instrumentation usage

## Quick start

From the repository root:

```bash
chmod +x launch/defender.sh
./launch/defender.sh normal
```

- `normal`: production pipeline only; no instrumentation modules.
- `lightweight`: C++ profiler, camera profiler, system monitor, network monitor.
- `performance`: lightweight modules plus frame-flow analyzer.
- `accuracy`: accuracy evaluation profile; offline evaluation is invoked through
  the Python API.
- `endurance`: system/network monitoring plus reliability evaluation.
- `full_research`: all compatible modules; disruptive fault injection remains
  excluded.

Stop the controller with `Ctrl+C`. It writes the active-module summary to
`instrumentation_output/launch/active_modules.json`.

## Before using C++ profiling

Build `YoloV8` with profiling enabled:

```bash
cmake -S Yolo26_v3 -B Yolo26_v3/build \
  -DENABLE_PROFILING=ON \
  -Dncnn_DIR=<path-to-ncnn-cmake-config>
cmake --build Yolo26_v3/build --target YoloV8
```

The controller checks port `8888`; if the engine is already running, it does
not restart it.

## Local camera target

The controller starts the camera profiler with the default camera-client target.
For WSL/local testing, run the client separately:

```bash
python3 run_on_windows_to_test/live-cam.py --profile --wsl
```

For a custom engine IP:

```bash
python3 run_on_windows_to_test/live-cam.py --profile --ip <engine-ip>
```

## Outputs

The controller sets telemetry output to:

- `instrumentation_output/launch/telemetry.csv`
- `instrumentation_output/launch/telemetry.sqlite`
- `instrumentation_output/launch/collector_failures.jsonl`
- `instrumentation_output/launch/active_modules.json`

For frame-flow and network analysis, set their source paths to the controller
telemetry file:

```bash
DEFENDER_FRAME_FLOW_SOURCE_PATH=instrumentation_output/launch/telemetry.csv \
DEFENDER_NETWORK_MONITOR_SOURCE_PATH=instrumentation_output/launch/telemetry.csv \
./launch/defender.sh performance
```

## Offline modules

The controller identifies offline modules, but they require Python API
invocation because they need labelled datasets or existing result files.
Examples:

```python
from instrumentation.offline import DetectionAccuracyEvaluator, EvaluationConfig
from instrumentation.offline import RobustnessEvaluator, RobustnessConfig
from instrumentation.offline import ReliabilityEvaluator, ReliabilityConfig
from instrumentation.offline import PowerEnergyEvaluator, PowerEnergyConfig
from instrumentation.reporting import ResearchReportGenerator, ResearchReportConfig
from instrumentation.experiment_manager import ExperimentManager, ExperimentManagerConfig
```

## Recommended experiment sequence

1. Run `normal` and save a baseline.
2. Run `lightweight` or `performance` with the same workload and compare FPS,
   tail latency, CPU, memory, and network behavior.
3. Only after overhead is acceptable, run the research/accuracy/robustness/
   reliability/power modules.
4. Repeat experiments and keep warm-up and measurement periods separate.
