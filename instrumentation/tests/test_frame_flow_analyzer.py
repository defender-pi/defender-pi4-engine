import csv
import sqlite3
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.python.frame_flow_analyzer import (
    FrameFlowAnalyzer,
    FrameFlowAnalyzerConfig,
)
from instrumentation.telemetry import TelemetryCollector


class FrameFlowAnalyzerTests(unittest.TestCase):
    def make_source(self, directory):
        path = Path(directory) / "frame_events.csv"
        rows = []
        captured = [1, 2, 3, 4, 4, 6]
        submitted = [1, 2, 3, 4, 6]
        processed = [1, 2, 3, 4, 6]
        no_detections = [1, 3]
        detections = [2, 4, 6]
        completed = [1, 2, 3, 4, 6]

        for frame_id in captured:
            rows.append(
                ("frame_captured", 1, float(frame_id), frame_id)
            )
        for frame_id in submitted:
            rows.append(
                ("frame_submitted", 1, float(frame_id) + 0.1, frame_id)
            )
        for frame_id in processed:
            rows.append(
                ("frame_processed", 1, float(frame_id) + 0.2, frame_id)
            )
        for frame_id in no_detections:
            rows.append(
                (
                    "frame_no_detections",
                    1,
                    float(frame_id) + 0.3,
                    frame_id,
                )
            )
        for frame_id in detections:
            rows.append(
                (
                    "frame_detections",
                    1,
                    float(frame_id) + 0.3,
                    frame_id,
                )
            )
        for frame_id in completed:
            rows.append(
                (
                    "frame_completed",
                    1,
                    float(frame_id) + 0.5,
                    frame_id,
                )
            )

        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                ["metric_name", "metric_value", "timestamp", "frame_id"]
            )
            writer.writerows(rows)
        return path

    def make_telemetry(self, directory, enabled=True):
        return TelemetryCollector(
            TelemetryConfig(
                enabled=enabled,
                experiment_id="frame-flow-test",
                session_id="frame-flow-session",
                queue_capacity=4096,
                batch_size=64,
                flush_interval_seconds=0.01,
                output_formats=("csv", "sqlite"),
                csv_path=str(Path(directory) / "flow.csv"),
                sqlite_path=str(Path(directory) / "flow.sqlite"),
                failure_log_path=str(Path(directory) / "failures.jsonl"),
            )
        )

    def test_calculates_frame_flow_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.make_source(directory)
            telemetry = self.make_telemetry(directory)
            analyzer = FrameFlowAnalyzer(
                FrameFlowAnalyzerConfig(
                    enabled=True,
                    interval_seconds=1,
                    source_path=str(source),
                    source_format="csv",
                    max_frame_ids=100,
                ),
                telemetry,
            )
            analyzer.start()
            time.sleep(0.03)
            analyzer.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            values = {
                row["metric_name"]: float(row["metric_value"])
                for row in rows
            }
            self.assertEqual(values["camera_frames_captured"], 5)
            self.assertEqual(values["frames_submitted_to_inference"], 5)
            self.assertEqual(values["frames_successfully_processed"], 5)
            self.assertEqual(values["frames_with_no_detections"], 2)
            self.assertEqual(values["frames_with_detections"], 3)
            self.assertEqual(values["frames_completed"], 5)
            self.assertEqual(values["frame_sequence_gap_count"], 1)
            self.assertEqual(values["duplicate_frame_id_count"], 1)
            self.assertEqual(values["frame_completion_ratio"], 1)
            self.assertEqual(values["observed_frame_loss_ratio"], 1 / 6)
            self.assertEqual(values["processing_backlog"], 0)
            self.assertIn("average_fps", values)
            self.assertIn("instantaneous_fps", values)
            self.assertIn("sustained_fps", values)
            self.assertIn("peak_fps", values)
            self.assertIn("minimum_fps", values)
            self.assertIn("processing_throughput", values)
            self.assertIn("end_to_end_transaction_throughput", values)

            connection = sqlite3.connect(telemetry.config.sqlite_path)
            sqlite_names = {
                row[0]
                for row in connection.execute(
                    "SELECT metric_name FROM telemetry"
                )
            }
            connection.close()
            self.assertIn("average_fps", sqlite_names)

    def test_unavailable_source_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory)
            analyzer = FrameFlowAnalyzer(
                FrameFlowAnalyzerConfig(
                    enabled=True,
                    source_path=str(Path(directory) / "missing.csv"),
                ),
                telemetry,
            )
            analyzer.start()
            time.sleep(0.03)
            analyzer.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            unavailable = {
                row["metric_name"]: float(row["metric_value"])
                for row in rows
                if row["metric_name"].endswith("_unavailable")
            }
            self.assertEqual(
                unavailable["frame_flow_source_unavailable"], 1
            )

    def test_disabled_mode_has_no_worker_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory, enabled=False)
            analyzer = FrameFlowAnalyzer(
                FrameFlowAnalyzerConfig(enabled=False),
                telemetry,
            )
            analyzer.start()
            analyzer.collect_once()
            analyzer.stop()
            self.assertEqual(analyzer.stats()["sample_count"], 0)
            self.assertFalse(Path(telemetry.config.csv_path).exists())

    def test_overhead_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.make_source(directory)
            telemetry = self.make_telemetry(directory)
            analyzer = FrameFlowAnalyzer(
                FrameFlowAnalyzerConfig(
                    enabled=True,
                    source_path=str(source),
                    source_format="csv",
                ),
                telemetry,
            )
            telemetry.start()
            tracemalloc.start()
            start = time.perf_counter()
            for _ in range(100):
                analyzer.collect_once()
            elapsed = time.perf_counter() - start
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            telemetry.stop()

            self.assertLess(elapsed, 3.0)
            self.assertLess(peak_bytes, 16 * 1024 * 1024)
            print(
                "frame flow overhead: elapsed=%.6fs peak=%d bytes"
                % (elapsed, peak_bytes)
            )


if __name__ == "__main__":
    unittest.main()
