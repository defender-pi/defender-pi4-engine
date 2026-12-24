# DEFENDER telemetry framework

This directory is an isolated, disabled-by-default instrumentation subsystem.
It does not modify detection logic or existing production files.

## Behavior

- `TelemetryConfig(enabled=False)` disables all telemetry work.
- `TelemetryCollector.start()` creates one background persistence thread.
- `record_*()` and `emit()` only enqueue bounded records.
- The background worker batches records and writes CSV and/or SQLite.
- Queue overflow increments counters and writes a separate failure event.
- `stop()` drains the queue and closes all writers.
- Sampling intervals are configurable per metric name and component.
- Failure details are written to `collector_failures.jsonl`, separate from
  experimental telemetry.

## Schema

`schema.json` defines the common record shape. Every record contains:

- `experiment_id`
- `session_id`
- `frame_id` (nullable)
- `timestamp`
- `component`
- `metric_name`
- `metric_value`
- `metric_unit`
- `measurement_source`
- `metric_type`

Supported metric types are `counter`, `gauge`, `histogram`, and `timing`.

## Usage

```python
from instrumentation import TelemetryCollector, TelemetryConfig

config = TelemetryConfig(
    enabled=True,
    experiment_id="defender-paper-run-01",
    session_id="pi-session-01",
    output_formats=("csv", "sqlite"),
)

collector = TelemetryCollector(config)
collector.start()
try:
    collector.record_timing(
        "inference_latency",
        duration_seconds=0.145,
        component="cpp-engine",
        measurement_source="steady_clock",
        frame_id=42,
    )
finally:
    collector.stop()
```

## Environment configuration

- `DEFENDER_TELEMETRY_ENABLED`
- `DEFENDER_TELEMETRY_EXPERIMENT_ID`
- `DEFENDER_TELEMETRY_SESSION_ID`
- `DEFENDER_TELEMETRY_COMPONENT`
- `DEFENDER_TELEMETRY_SOURCE`
- `DEFENDER_TELEMETRY_QUEUE_CAPACITY`
- `DEFENDER_TELEMETRY_FAILURE_QUEUE_CAPACITY`
- `DEFENDER_TELEMETRY_BATCH_SIZE`
- `DEFENDER_TELEMETRY_FLUSH_INTERVAL_SECONDS`
- `DEFENDER_TELEMETRY_SAMPLING_INTERVAL_SECONDS`
- `DEFENDER_TELEMETRY_MAX_SAMPLING_KEYS`
- `DEFENDER_TELEMETRY_FORMATS` (`csv`, `sqlite`, or `both`)
- `DEFENDER_TELEMETRY_CSV_PATH`
- `DEFENDER_TELEMETRY_SQLITE_PATH`
- `DEFENDER_TELEMETRY_FAILURE_LOG_PATH`

## Integration requirements

1. Create one collector at process startup.
2. Call `start()` after the experiment/session identifiers are known.
3. Call `record_*()` only with a frame ID when the metric belongs to a frame.
4. Call `stop()` in a `finally` block or process shutdown handler.
5. Do not call CSV or SQLite writers directly from inference code.
6. Do not use network telemetry in the inference thread.

Prompt 2 can call `record_timing()` from the C++ integration through a
separate bridge. Prompt 3 can call the Python collector from the camera client.
Prompt 4 can use the same collector from an independent system monitor.

## C++ inference profiler

`cpp/profiler.hpp` and `cpp/profiler.cpp` provide an optional, low-overhead
stage profiler. It uses `std::chrono::steady_clock`, RAII timing scopes,
non-blocking bounded queueing, and a background writer.

The profiler writes aggregated JSONL records to
`instrumentation_output/cpp_telemetry.jsonl`. `cpp_bridge.py` imports those
records into the common Python collector, which can then persist CSV and
SQLite output.

The C++ profiler is disabled by default. Enable it with:

```text
cmake -DENABLE_PROFILING=ON ..
```

The profiler supports these environment variables:

- `DEFENDER_PROFILER_SAMPLE_EVERY`
- `DEFENDER_PROFILER_QUEUE_CAPACITY`
- `DEFENDER_PROFILER_AGGREGATION_WINDOW`
- `DEFENDER_PROFILER_OUTPUT_PATH`
- `DEFENDER_PROFILER_FAILURE_PATH`
- `DEFENDER_PROFILER_EXPERIMENT_ID`
- `DEFENDER_PROFILER_SESSION_ID`

The existing NCNN operations are preserved:

- `ncnn::Mat::from_pixels_resize` combines resize and BGR-to-RGB conversion,
  so those two durations are reported as one combined stage.
- `ex.extract` combines NCNN inference and output extraction, so those two
  durations are reported as one combined stage.
- `generate_proposals` combines bounding-box decoding and confidence filtering,
  so those two durations are reported as one combined stage.

Separating these operations would require changing the existing model
preprocessing or inference implementation, adding image copies, or modifying
NCNN internals. Those changes are intentionally excluded.

## Tests

Run:

```text
python -m unittest discover -s instrumentation/tests -v
```

The tests cover queue capacity, overflow, background persistence, CSV/SQLite
integrity, metric types, sampling, clean shutdown, disabled mode, and bounded
CPU/memory overhead.

The C++ profiler test can be compiled and run with:

```text
g++ -std=c++11 -pthread -Iinstrumentation/cpp \
    instrumentation/cpp/profiler.cpp \
    instrumentation/cpp/tests/profiler_test.cpp \
    -o /tmp/defender_profiler_test
/tmp/defender_profiler_test
```

## Python camera and network profiler

`python/camera_profiler.py` profiles the synchronous camera client without
introducing asynchronous capture or changing TCP framing. It uses
`time.perf_counter_ns()` and keeps bounded in-memory stage accumulators.

Enable it for `run_on_windows_to_test/live-cam.py` with:

```text
python run_on_windows_to_test/live-cam.py --profile
```

The profiler exports aggregated records through the common background
`TelemetryCollector`. It records capture, resize, JPEG encoding, JPEG size,
TCP transmission, response wait, count reception, box reception, complete
transaction, display processing, and frame processing. It also records
capture/submitted/completed FPS, network throughput, connection failures,
reconnections, failed captures, and invalid responses.

Environment variables:

- `DEFENDER_CAMERA_PROFILER_ENABLED`
- `DEFENDER_CAMERA_PROFILER_EXPERIMENT_ID`
- `DEFENDER_CAMERA_PROFILER_SESSION_ID`
- `DEFENDER_CAMERA_PROFILER_SAMPLE_EVERY`
- `DEFENDER_CAMERA_PROFILER_AGGREGATION_WINDOW`
- `DEFENDER_CAMERA_PROFILER_COMPONENT`
- `DEFENDER_CAMERA_PROFILER_SOURCE`

The profiler is disabled by default. Disabled mode returns no-op timing
contexts and starts no telemetry worker.

## Standalone system monitor

`python/system_monitor.py` reads Linux `/proc` and `/sys` interfaces without
accessing camera frames or NCNN state. It runs on a separate thread and exports
through the common background telemetry collector.

Run it standalone with:

```text
python -m instrumentation.python.system_monitor
```

The default sampling interval is one second. It collects:

- Overall, per-core, and process CPU utilization
- Process CPU time, CPU frequency, and load average
- System memory, process RSS, virtual memory, and peak RSS
- Thermal zone temperatures, cooling states, and Raspberry Pi throttling flags
- Process uptime, thread count, file descriptors, and process state

Unavailable sensors are emitted as explicit `_unavailable` records with a
boolean value of one. They are never represented as valid zero measurements.

Environment variables:

- `DEFENDER_SYSTEM_MONITOR_ENABLED`
- `DEFENDER_SYSTEM_MONITOR_INTERVAL_SECONDS`
- `DEFENDER_SYSTEM_MONITOR_PID`
- `DEFENDER_SYSTEM_MONITOR_PROC_ROOT`
- `DEFENDER_SYSTEM_MONITOR_SYS_ROOT`
- `DEFENDER_SYSTEM_MONITOR_THROTTLING_PATH`
- `DEFENDER_SYSTEM_MONITOR_TICKS_PER_SECOND`
- `DEFENDER_SYSTEM_MONITOR_EXPERIMENT_ID`
- `DEFENDER_SYSTEM_MONITOR_SESSION_ID`
- `DEFENDER_SYSTEM_MONITOR_COMPONENT`
- `DEFENDER_SYSTEM_MONITOR_SOURCE`

## Standalone network monitor

`python/network_monitor.py` is an independent process that reads operating
system network counters and optional camera-profiler telemetry records. It
does not capture packets, send active probes, or modify the TCP protocol.

Run it standalone with:

```text
python -m instrumentation.python.network_monitor
```

It collects:

- Interface bytes transmitted and received
- Estimated interface throughput and utilization
- TCP retransmission counters
- Established connection uptime
- Connection failures and reconnection events
- Application TCP transmission duration
- Complete request-response duration
- Round-trip transaction latency
- Completed and interrupted transaction counts

The network monitor reads camera-profiler records from the common CSV or
SQLite telemetry source. It preserves the distinction between application
timings and operating-system counters; application timings are not presented
as pure network latency.

Environment variables:

- `DEFENDER_NETWORK_MONITOR_ENABLED`
- `DEFENDER_NETWORK_MONITOR_INTERVAL_SECONDS`
- `DEFENDER_NETWORK_MONITOR_PROC_ROOT`
- `DEFENDER_NETWORK_MONITOR_SYS_ROOT`
- `DEFENDER_NETWORK_MONITOR_INTERFACE`
- `DEFENDER_NETWORK_MONITOR_REMOTE_PORT`
- `DEFENDER_NETWORK_MONITOR_LOCAL_PORT`
- `DEFENDER_NETWORK_MONITOR_SOURCE_PATH`
- `DEFENDER_NETWORK_MONITOR_SOURCE_FORMAT`
- `DEFENDER_NETWORK_MONITOR_SOURCE_TABLE`
- `DEFENDER_NETWORK_MONITOR_EXPERIMENT_ID`
- `DEFENDER_NETWORK_MONITOR_SESSION_ID`
- `DEFENDER_NETWORK_MONITOR_COMPONENT`
- `DEFENDER_NETWORK_MONITOR_SOURCE`

## Standalone frame-flow analyzer

`python/frame_flow_analyzer.py` calculates actual pipeline throughput from
frame event records in the common CSV or SQLite telemetry source.

Run it standalone with:

```text
python -m instrumentation.python.frame_flow_analyzer
```

It calculates:

- Camera frames captured, submitted, processed, completed, and interrupted
- Frames with detections and frames with zero detections
- Average, instantaneous, sustained, peak, and minimum FPS
- Processing and end-to-end transaction throughput
- Frame completion ratio
- Sequence gaps and duplicate frame IDs
- Observed frame loss ratio
- Processing backlog

A frame with zero detections is counted as successfully processed. Frame loss
is inferred only from identifiable sequence gaps, not from differences in FPS.

Environment variables:

- `DEFENDER_FRAME_FLOW_ENABLED`
- `DEFENDER_FRAME_FLOW_INTERVAL_SECONDS`
- `DEFENDER_FRAME_FLOW_SOURCE_PATH`
- `DEFENDER_FRAME_FLOW_SOURCE_FORMAT`
- `DEFENDER_FRAME_FLOW_SOURCE_TABLE`
- `DEFENDER_FRAME_FLOW_MAX_FRAME_IDS`
- `DEFENDER_FRAME_FLOW_EXPERIMENT_ID`
- `DEFENDER_FRAME_FLOW_SESSION_ID`
- `DEFENDER_FRAME_FLOW_COMPONENT`
- `DEFENDER_FRAME_FLOW_SOURCE`

## Offline detection accuracy evaluator

`offline/detection_accuracy.py` evaluates labelled ground-truth data without
changing the production inference pipeline. It supports the four animal
classes, excludes other classes from the evaluation scope, preserves the
dataset split, and performs one-to-one IoU matching.

The AP convention is all-points interpolated average precision with a
monotonic precision envelope. mAP@0.50 is the mean AP at IoU 0.50.
mAP@0.50:0.95 is the mean AP over IoU thresholds 0.50 through 0.95 in 0.05
steps.

It exports:

- Per-image metrics
- Aggregate and per-class metrics
- Confusion matrix
- IoU distribution
- AP curves
- Precision-recall, IoU, and confusion-matrix SVG graphs

The evaluator accepts ground-truth and prediction CSV files in `xyxy` or
`xywh` box format. It never invents labels or calculates precision/recall
from live confidence scores alone.

## Offline robustness evaluator

`offline/robustness_evaluator.py` evaluates labelled condition subsets using
the detection accuracy evaluator. It maintains independent condition labels
and never mixes training and test splits.

It reports sample counts, precision, recall, F1, mAP@50, false-positive and
false-negative rates, mean confidence, and inference latency for each
condition. Conditions without samples remain explicitly untested; insufficient
sample sizes are flagged.

The evaluator exports `condition_metrics.csv` and comparison SVG graphs.

## Offline reliability and endurance evaluator

`offline/reliability_evaluator.py` evaluates timestamped session records without
injecting faults or changing the production pipeline.

It calculates operational availability, successful transaction ratio, failure
frequency, MTBF, MTTR, memory growth rate, CPU/temperature summaries, and
long-duration FPS stability. It pairs failure and recovery events, supports
configurable endurance duration and periodic summaries, and rejects explicitly
enabled fault injection.

The evaluator exports session metrics, periodic summaries, and availability,
FPS stability, memory growth, and CPU/temperature SVG graphs.

## Offline power and energy evaluator

`offline/power_energy.py` evaluates synchronized external-meter,
onboard-sensor, or platform-counter readings. It records source type, source
name, measurement scope, and interval, and never substitutes rated supply
capacity or CPU utilization for measured power.

It calculates average/peak/minimum power, total energy, energy per frame,
energy per successful inference, and throughput per watt. Missing readings
remain unavailable. It exports power/energy CSVs and SVG graphs.

## Reproducible experiment manager

`experiment_manager.py` records experiment and session metadata without
changing model or runtime configuration. It captures existing device and
software observations, computes model SHA-256 hashes, records configuration
snapshots, associates result paths, and supports repeated runs.

It exports JSON session manifests, CSV rows, and SQLite records containing:

- Experiment/session IDs and timestamps
- Device, CPU, RAM, OS, kernel, compiler, CMake, NCNN, OpenCV, and Python
- Model filename/hash, input resolution, precision, and thread count
- Confidence/NMS thresholds, camera resolution, JPEG quality
- Monitoring configuration, duration, and dataset version
- Associated result paths

## Single launch controller

`launch/defender.sh` selects a profile from `launch/profiles.yaml` with one
command:

```text
./launch/defender.sh lightweight
```

Profiles are `normal`, `lightweight`, `performance`, `accuracy`, `endurance`,
and `full_research`. The controller validates the profile, verifies dependencies
and output directories, assigns experiment/session IDs, prevents duplicate
controller processes, manages process shutdown, and writes an active-module
summary. Normal mode starts no instrumentation modules.

## Research reporting and visualization

`reporting.py` converts collected CSV or SQLite records into publication-ready
research tables and SVG graphs. It calculates mean, standard deviation,
median, percentiles, confidence intervals, and observation counts.

The report contains an explicit status for measured, estimated, and unavailable
values. Every graph labels the metric, units, experiment identifier, conditions,
and status. Missing results remain unavailable instead of being invented.
