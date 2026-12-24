import tempfile
import time
import tracemalloc
import unittest
from dataclasses import replace
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.telemetry import TelemetryCollector


class TelemetryOverheadTests(unittest.TestCase):
    def make_config(self, directory, enabled):
        return TelemetryConfig(
            enabled=enabled,
            experiment_id="overhead-test",
            session_id="overhead-session",
            queue_capacity=20000,
            failure_queue_capacity=256,
            batch_size=4096,
            flush_interval_seconds=60,
            output_formats=("csv",),
            csv_path=str(Path(directory) / "telemetry.csv"),
            sqlite_path=str(Path(directory) / "telemetry.sqlite"),
            failure_log_path=str(Path(directory) / "failures.jsonl"),
        )

    def test_cpu_overhead_is_measured_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            disabled = TelemetryCollector(
                replace(self.make_config(directory, False))
            )
            disabled.start()
            start = time.perf_counter()
            for index in range(10000):
                disabled.record_gauge("disabled", index, "count")
            disabled_elapsed = time.perf_counter() - start
            disabled.stop()

            enabled = TelemetryCollector(
                self.make_config(directory, True)
            )
            enabled.start()
            start = time.perf_counter()
            for index in range(10000):
                enabled.record_gauge("enabled", index, "count")
            enabled_elapsed = time.perf_counter() - start
            enabled.stop()

            self.assertGreater(disabled_elapsed, 0)
            self.assertGreater(enabled_elapsed, 0)
            self.assertLess(
                enabled_elapsed,
                disabled_elapsed * 20 + 1.0,
            )

    def test_memory_overhead_is_bounded_by_queue_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            collector = TelemetryCollector(
                self.make_config(directory, True)
            )
            collector.start()
            tracemalloc.start()
            for index in range(10000):
                collector.record_gauge("memory", index, "count")
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            collector.stop()

            self.assertLess(peak_bytes, 16 * 1024 * 1024)
            self.assertEqual(collector.stats()["queue_capacity"], 20000)
            self.assertLessEqual(collector.stats()["queue_size"], 20000)


if __name__ == "__main__":
    unittest.main()
