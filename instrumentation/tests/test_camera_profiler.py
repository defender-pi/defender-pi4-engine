import csv
import tempfile
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.python.camera_profiler import (
    CameraProfiler,
    CameraProfilerConfig,
    CameraStage,
)
from instrumentation.telemetry import TelemetryCollector


class CameraProfilerTests(unittest.TestCase):
    def make_telemetry(self, directory, enabled=True):
        return TelemetryCollector(
            TelemetryConfig(
                enabled=enabled,
                experiment_id="camera-test",
                session_id="camera-session",
                queue_capacity=1000,
                batch_size=16,
                flush_interval_seconds=0.01,
                output_formats=("csv",),
                csv_path=str(Path(directory) / "telemetry.csv"),
                sqlite_path=str(Path(directory) / "telemetry.sqlite"),
                failure_log_path=str(Path(directory) / "failures.jsonl"),
            )
        )

    def test_stage_aggregation_and_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory)
            config = CameraProfilerConfig(
                enabled=True,
                experiment_id="camera-test",
                session_id="camera-session",
                aggregation_window=4,
            )
            profiler = CameraProfiler(config, telemetry)
            profiler.start()
            for index in range(4):
                profiler.record_stage(
                    CameraStage.REQUEST_RESPONSE_TRANSACTION,
                    0.010 + index / 1000,
                    frame_id=index + 1,
                )
            profiler.record_jpeg_size(1000, frame_id=4)
            profiler.record_tcp_send_bytes(0.01, 1000)
            profiler.record_submission()
            profiler.record_transaction_end(
                __import__("time").perf_counter_ns() - 10_000_000,
                frame_id=4,
            )
            profiler.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            names = [row["metric_name"] for row in rows]
            self.assertIn(
                "request_response_transaction_mean_latency_ms", names
            )
            self.assertIn(
                "request_response_transaction_p95_latency_ms", names
            )
            self.assertIn("capture_fps", names)
            self.assertIn("submitted_fps", names)
            self.assertIn("completed_fps", names)
            self.assertIn("network_transmission_throughput", names)
            self.assertIn("connection_failures", names)

    def test_sampling_and_bounded_accumulator(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory)
            config = CameraProfilerConfig(
                enabled=True,
                sample_every=10,
                aggregation_window=32,
            )
            profiler = CameraProfiler(config, telemetry)
            profiler.start()
            for index in range(100):
                profiler.record_stage(
                    CameraStage.CAMERA_CAPTURE,
                    0.001,
                    frame_id=index,
                )
            profiler.stop()
            stats = profiler.stats()
            self.assertEqual(stats["accepted_count"], 10)
            self.assertEqual(stats["sampled_out_count"], 90)
            self.assertLessEqual(stats["max_accumulator_size"], 32)

    def test_disabled_mode_has_no_worker_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory, enabled=False)
            config = CameraProfilerConfig(enabled=False)
            profiler = CameraProfiler(config, telemetry)
            profiler.start()
            with profiler.measure(CameraStage.CAMERA_CAPTURE):
                pass
            profiler.stop()
            self.assertEqual(profiler.stats()["accepted_count"], 0)
            self.assertFalse(Path(telemetry.config.csv_path).exists())

    def test_counters_and_reconnection(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory)
            config = CameraProfilerConfig(enabled=True)
            profiler = CameraProfiler(config, telemetry)
            profiler.start()
            frame_id = profiler.begin_frame()
            profiler.record_submission(frame_id)
            profiler.record_detection_count(0, frame_id)
            profiler.record_frame_completed(frame_id)
            profiler.record_connection_failure()
            profiler.record_reconnection()
            profiler.record_failed_capture()
            profiler.record_invalid_response()
            profiler.record_interrupted_transaction()
            profiler.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            names = [row["metric_name"] for row in rows]
            self.assertIn("connection_failures", names)
            self.assertIn("reconnection_count", names)
            self.assertIn("failed_frame_captures", names)
            self.assertIn("invalid_response_count", names)
            self.assertIn("completed_transactions", names)
            self.assertIn("interrupted_transactions", names)
            self.assertIn("frame_captured", names)
            self.assertIn("frame_submitted", names)
            self.assertIn("frame_processed", names)
            self.assertIn("frame_no_detections", names)
            self.assertIn("frame_completed", names)


if __name__ == "__main__":
    unittest.main()
