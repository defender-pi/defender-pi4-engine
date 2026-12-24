import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.python.camera_profiler import (
    CameraProfiler,
    CameraProfilerConfig,
    CameraStage,
)
from instrumentation.telemetry import TelemetryCollector


class CameraProfilerOverheadTests(unittest.TestCase):
    def test_cpu_and_memory_overhead_is_measured_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            disabled = CameraProfiler(
                CameraProfilerConfig(enabled=False),
                TelemetryCollector(TelemetryConfig(enabled=False)),
            )
            disabled.start()
            start = time.perf_counter()
            for _ in range(100000):
                with disabled.measure(CameraStage.CAMERA_CAPTURE):
                    pass
            disabled_elapsed = time.perf_counter() - start
            disabled.stop()

            enabled = CameraProfiler(
                CameraProfilerConfig(
                    enabled=True,
                    aggregation_window=100000,
                ),
                TelemetryCollector(
                    TelemetryConfig(
                        enabled=True,
                        experiment_id="camera-overhead",
                        session_id="camera-overhead",
                        queue_capacity=100000,
                        batch_size=4096,
                        flush_interval_seconds=60,
                        output_formats=("csv",),
                        csv_path=str(Path(directory) / "telemetry.csv"),
                        sqlite_path=str(Path(directory) / "telemetry.sqlite"),
                        failure_log_path=str(
                            Path(directory) / "failures.jsonl"
                        ),
                    )
                ),
            )
            enabled.start()
            start = time.perf_counter()
            for _ in range(100000):
                with enabled.measure(CameraStage.CAMERA_CAPTURE):
                    pass
            enabled_elapsed = time.perf_counter() - start
            enabled.stop()

            memory_profiler = CameraProfiler(
                CameraProfilerConfig(
                    enabled=True,
                    aggregation_window=10000,
                ),
                TelemetryCollector(
                    TelemetryConfig(
                        enabled=True,
                        experiment_id="camera-memory",
                        session_id="camera-memory",
                        queue_capacity=10000,
                        batch_size=4096,
                        flush_interval_seconds=60,
                        output_formats=("csv",),
                        csv_path=str(Path(directory) / "memory.csv"),
                        sqlite_path=str(Path(directory) / "memory.sqlite"),
                        failure_log_path=str(
                            Path(directory) / "memory_failures.jsonl"
                        ),
                    )
                ),
            )
            memory_profiler.start()
            tracemalloc.start()
            for _ in range(10000):
                with memory_profiler.measure(CameraStage.CAMERA_CAPTURE):
                    pass
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            memory_profiler.stop()

            self.assertLess(
                enabled_elapsed,
                disabled_elapsed * 20 + 1.0,
            )
            self.assertLess(peak_bytes, 32 * 1024 * 1024)
            print(
                "camera profiler overhead: disabled=%.6fs "
                "enabled=%.6fs ratio=%.2fx peak=%d bytes"
                % (
                    disabled_elapsed,
                    enabled_elapsed,
                    enabled_elapsed / max(disabled_elapsed, 0.000001),
                    peak_bytes,
                )
            )


if __name__ == "__main__":
    unittest.main()
