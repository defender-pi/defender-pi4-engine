import csv
import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.telemetry import MetricType, TelemetryCollector


class TelemetryTests(unittest.TestCase):
    def make_config(self, directory, **overrides):
        values = {
            "enabled": True,
            "experiment_id": "test-experiment",
            "session_id": "test-session",
            "queue_capacity": 1000,
            "failure_queue_capacity": 100,
            "batch_size": 16,
            "flush_interval_seconds": 0.01,
            "output_formats": ("csv",),
            "csv_path": str(Path(directory) / "telemetry.csv"),
            "sqlite_path": str(Path(directory) / "telemetry.sqlite"),
            "failure_log_path": str(Path(directory) / "failures.jsonl"),
        }
        values.update(overrides)
        return TelemetryConfig(**values)

    def test_csv_background_writer_and_data_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            collector = TelemetryCollector(config)
            collector.start()
            self.assertTrue(
                collector.record(
                    "inference_latency",
                    12.5,
                    "milliseconds",
                    MetricType.TIMING,
                    component="cpp-engine",
                    measurement_source="steady_clock",
                    frame_id=7,
                    timestamp=123.0,
                )
            )
            collector.stop()

            with open(config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["experiment_id"], "test-experiment")
            self.assertEqual(rows[0]["session_id"], "test-session")
            self.assertEqual(rows[0]["frame_id"], "7")
            self.assertEqual(rows[0]["metric_name"], "inference_latency")
            self.assertEqual(rows[0]["metric_value"], "12.5")
            self.assertEqual(rows[0]["metric_unit"], "milliseconds")
            self.assertEqual(rows[0]["measurement_source"], "steady_clock")
            self.assertEqual(rows[0]["metric_type"], "timing")
            self.assertEqual(collector.stats()["persisted_count"], 1)

    def test_sqlite_background_writer(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory, output_formats=("sqlite",))
            collector = TelemetryCollector(config)
            collector.start()
            for index in range(5):
                collector.record_gauge(
                    "cpu_percent",
                    index,
                    "percent",
                    component="system",
                )
            collector.stop()

            connection = sqlite3.connect(config.sqlite_path)
            count = connection.execute(
                "SELECT COUNT(*) FROM telemetry"
            ).fetchone()[0]
            connection.close()
            self.assertEqual(count, 5)

    def test_csv_and_sqlite_both(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(
                directory, output_formats=("csv", "sqlite")
            )
            collector = TelemetryCollector(config)
            collector.start()
            collector.record_counter(
                "frames",
                1,
                "frames",
                component="camera",
            )
            collector.stop()

            self.assertTrue(Path(config.csv_path).exists())
            self.assertTrue(Path(config.sqlite_path).exists())
            self.assertEqual(collector.stats()["persisted_count"], 1)

    def test_metric_types(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            collector = TelemetryCollector(config)
            collector.start()
            collector.record_counter("counter", 1, "count")
            collector.record_gauge("gauge", 2, "percent")
            collector.record_histogram("histogram", 3, "milliseconds")
            collector.record_timing("timing", 0.004)
            collector.stop()

            with open(config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(
                [row["metric_type"] for row in rows],
                ["counter", "gauge", "histogram", "timing"],
            )

    def test_queue_overflow_is_counted_and_logged_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(
                directory,
                queue_capacity=1,
                batch_size=1,
                flush_interval_seconds=60,
            )
            collector = TelemetryCollector(config)
            collector.start()
            for index in range(100):
                collector.record_gauge(
                    "queue_test",
                    index,
                    "count",
                    component="test",
                )
            collector.stop()

            stats = collector.stats()
            self.assertGreater(stats["dropped_count"], 0)
            self.assertGreater(stats["overflow_count"], 0)
            self.assertLessEqual(stats["queue_size"], 1)

            failure_events = []
            with open(config.failure_log_path, encoding="utf-8") as handle:
                for line in handle:
                    failure_events.append(json.loads(line))
            self.assertTrue(
                any(
                    event["failure_type"] == "queue_overflow"
                    for event in failure_events
                )
            )

    def test_sampling_interval(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(
                directory, sampling_interval_seconds=60
            )
            collector = TelemetryCollector(config)
            collector.start()
            self.assertTrue(
                collector.record_gauge("sampled", 1, "count")
            )
            self.assertFalse(
                collector.record_gauge("sampled", 2, "count")
            )
            collector.stop()
            self.assertEqual(collector.stats()["sampled_out_count"], 1)
            self.assertEqual(collector.stats()["persisted_count"], 1)

    def test_shutdown_drains_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            collector = TelemetryCollector(config)
            collector.start()
            for index in range(100):
                collector.record_gauge(
                    "shutdown", index, "count", component="test"
                )
            collector.stop()
            stats = collector.stats()
            self.assertEqual(stats["emitted_count"], 100)
            self.assertEqual(stats["persisted_count"], 100)
            self.assertEqual(stats["writer_failure_count"], 0)

    def test_disabled_mode_has_no_worker_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                self.make_config(directory),
                enabled=False,
            )
            collector = TelemetryCollector(config)
            collector.start()
            self.assertFalse(
                collector.record_gauge("disabled", 1, "count")
            )
            collector.stop()
            self.assertEqual(collector.stats()["emitted_count"], 0)
            self.assertFalse(Path(config.csv_path).exists())
            self.assertFalse(Path(config.sqlite_path).exists())


if __name__ == "__main__":
    unittest.main()
