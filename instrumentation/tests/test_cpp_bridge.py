import csv
import json
import tempfile
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.cpp_bridge import CppTelemetryBridge
from instrumentation.telemetry import TelemetryCollector


class CppTelemetryBridgeTests(unittest.TestCase):
    def make_config(self, directory):
        return TelemetryConfig(
            enabled=True,
            experiment_id="bridge-test",
            session_id="bridge-session",
            queue_capacity=100,
            batch_size=16,
            flush_interval_seconds=0.01,
            output_formats=("csv",),
            csv_path=str(Path(directory) / "telemetry.csv"),
            sqlite_path=str(Path(directory) / "telemetry.sqlite"),
            failure_log_path=str(Path(directory) / "failures.jsonl"),
        )

    def test_imports_cpp_jsonl_record(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            input_path = str(Path(directory) / "cpp.jsonl")
            payload = {
                "experiment_id": "bridge-test",
                "session_id": "cpp-session",
                "frame_id": 12,
                "timestamp": 123.0,
                "component": "cpp-engine",
                "metric_name": "nms_p95_latency_ms",
                "metric_value": 1.25,
                "metric_unit": "milliseconds",
                "measurement_source": "steady_clock",
                "metric_type": "timing",
            }
            with open(input_path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(payload) + "\n")

            collector = TelemetryCollector(config)
            collector.start()
            bridge = CppTelemetryBridge(collector, input_path)
            bridge.start()
            bridge.stop()
            collector.stop()

            with open(config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["metric_name"], "nms_p95_latency_ms")
            self.assertEqual(rows[0]["metric_value"], "1.25")

    def test_invalid_record_is_logged_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            input_path = str(Path(directory) / "cpp.jsonl")
            with open(input_path, "w", encoding="utf-8") as handle:
                handle.write("{invalid json}\n")

            collector = TelemetryCollector(config)
            collector.start()
            bridge = CppTelemetryBridge(collector, input_path)
            bridge.start()
            bridge.stop()
            collector.stop()

            failures = []
            with open(config.failure_log_path, encoding="utf-8") as handle:
                for line in handle:
                    failures.append(json.loads(line))
            self.assertTrue(
                any(
                    event["failure_type"] == "cpp_bridge_invalid_record"
                    for event in failures
                )
            )


if __name__ == "__main__":
    unittest.main()
