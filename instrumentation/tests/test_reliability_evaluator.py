import csv
import tempfile
import unittest
from pathlib import Path

from instrumentation.offline.reliability_evaluator import (
    ReliabilityConfig,
    ReliabilityEvaluator,
    ReliabilityEvent,
    ReliabilitySample,
    SessionRecord,
    build_session_records,
    load_reliability_events_csv,
    load_reliability_samples_csv,
)


class ReliabilityEvaluatorTests(unittest.TestCase):
    def test_session_metrics_recovery_and_availability(self):
        events = [
            ReliabilityEvent(1, "inference_success", "session"),
            ReliabilityEvent(2, "inference_success", "session"),
            ReliabilityEvent(3, "inference_success", "session"),
            ReliabilityEvent(4, "inference_success", "session"),
            ReliabilityEvent(5, "inference_success", "session"),
            ReliabilityEvent(10, "inference_failure", "session"),
            ReliabilityEvent(12, "recovery", "session", "inference_failure"),
            ReliabilityEvent(20, "camera_failure", "session"),
            ReliabilityEvent(22, "recovery", "session", "camera_failure"),
            ReliabilityEvent(30, "network_disconnection", "session"),
            ReliabilityEvent(32, "recovery", "session", "network_disconnection"),
            ReliabilityEvent(32, "reconnection", "session"),
            ReliabilityEvent(40, "inference_failure", "session"),
            ReliabilityEvent(42, "recovery", "session", "inference_failure"),
            ReliabilityEvent(50, "engine_crash", "session"),
            ReliabilityEvent(52, "recovery", "session", "engine_crash"),
            ReliabilityEvent(60, "backend_failure", "session"),
            ReliabilityEvent(62, "recovery", "session", "backend_failure"),
            ReliabilityEvent(70, "telemetry_failure", "session"),
            ReliabilityEvent(72, "recovery", "session", "telemetry_failure"),
        ]
        samples = [
            ReliabilitySample(0, "session", 100, 50, 40, 30),
            ReliabilitySample(50, "session", 110, 60, 41, 30),
            ReliabilitySample(100, "session", 120, 70, 42, 30),
        ]
        session = SessionRecord(
            "session",
            0,
            100,
            events,
            samples,
        )
        report = ReliabilityEvaluator(
            ReliabilityConfig(summary_interval_seconds=10)
        ).evaluate([session])
        metrics = report.session_metrics[0]

        self.assertEqual(metrics.successful_transactions, 5)
        self.assertEqual(metrics.failed_transactions, 2)
        self.assertEqual(metrics.camera_failures, 1)
        self.assertEqual(metrics.network_disconnections, 1)
        self.assertEqual(metrics.reconnection_events, 1)
        self.assertEqual(metrics.engine_crashes, 1)
        self.assertEqual(metrics.backend_failures, 1)
        self.assertEqual(metrics.telemetry_failures, 1)
        self.assertAlmostEqual(metrics.operational_availability, 0.86)
        self.assertAlmostEqual(metrics.successful_transaction_ratio, 5 / 7)
        self.assertAlmostEqual(metrics.mttr_seconds, 2)
        self.assertAlmostEqual(
            metrics.memory_growth_rate_bytes_per_second, 0.2
        )
        self.assertAlmostEqual(metrics.cpu_mean_percent, 60)
        self.assertAlmostEqual(metrics.temperature_mean_celsius, 41)
        self.assertAlmostEqual(metrics.fps_mean, 30)
        self.assertIsNone(metrics.fps_stability_ratio)
        self.assertGreater(len(report.periodic_summaries), 0)

    def test_no_failures_and_endurance_duration(self):
        session = SessionRecord(
            "session",
            0,
            100,
            [ReliabilityEvent(1, "inference_success", "session")],
            [
                ReliabilitySample(0, "session", 100, 50, 40, 30),
                ReliabilitySample(100, "session", 200, 50, 40, 30),
            ],
        )
        report = ReliabilityEvaluator(
            ReliabilityConfig(
                endurance_duration_seconds=10,
                summary_interval_seconds=5,
            )
        ).evaluate([session])
        metrics = report.session_metrics[0]
        self.assertEqual(metrics.operating_duration_seconds, 10)
        self.assertEqual(metrics.operational_availability, 1)
        self.assertIsNone(metrics.mtbf_seconds)
        self.assertIsNone(metrics.mttr_seconds)
        self.assertEqual(len(report.periodic_summaries), 2)

    def test_fps_stability_and_memory_growth(self):
        session = SessionRecord(
            "session",
            0,
            30,
            [],
            [
                ReliabilitySample(0, "session", 100, 50, 40, 30),
                ReliabilitySample(15, "session", 200, 60, 41, 20),
                ReliabilitySample(30, "session", 300, 70, 42, 40),
            ],
        )
        metrics = ReliabilityEvaluator(
            ReliabilityConfig()
        ).evaluate([session]).session_metrics[0]
        self.assertAlmostEqual(
            metrics.memory_growth_rate_bytes_per_second, 200 / 30
        )
        self.assertAlmostEqual(metrics.fps_mean, 30)
        self.assertGreater(metrics.fps_stability_ratio, 0)

    def test_export_and_csv_loading(self):
        events = [
            ReliabilityEvent(1, "inference_success", "session"),
            ReliabilityEvent(2, "inference_failure", "session"),
            ReliabilityEvent(3, "recovery", "session", "inference_failure"),
        ]
        samples = [
            ReliabilitySample(0, "session", 100, 50, 40, 30),
            ReliabilitySample(5, "session", 110, 60, 41, 31),
        ]
        session = SessionRecord("session", 0, 5, events, samples)
        report = ReliabilityEvaluator(
            ReliabilityConfig(summary_interval_seconds=5)
        ).evaluate([session])

        with tempfile.TemporaryDirectory() as directory:
            report.export(directory)
            self.assertTrue(
                (Path(directory) / "session_metrics.csv").exists()
            )
            self.assertTrue(
                (Path(directory) / "periodic_summaries.csv").exists()
            )
            self.assertTrue((Path(directory) / "events.csv").exists())
            self.assertTrue(
                (Path(directory) / "resource_samples.csv").exists()
            )
            graphs = Path(directory) / "graphs"
            self.assertTrue((graphs / "availability.svg").exists())
            self.assertTrue((graphs / "fps_stability.svg").exists())
            self.assertTrue((graphs / "memory_growth.svg").exists())
            self.assertTrue((graphs / "cpu_temperature.svg").exists())

            events_path = Path(directory) / "events.csv"
            samples_path = Path(directory) / "samples.csv"
            with events_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["session_id", "timestamp", "event_type", "recovery_for"]
                )
                writer.writerow(["session", 1, "inference_success", ""])
            with samples_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "session_id",
                        "timestamp",
                        "memory_bytes",
                        "cpu_percent",
                        "temperature_celsius",
                        "fps",
                    ]
                )
                writer.writerow(["session", 0, 100, 50, 40, 30])

            loaded_events = load_reliability_events_csv(str(events_path))
            loaded_samples = load_reliability_samples_csv(str(samples_path))
            loaded_sessions = build_session_records(
                [("session", 0, 5)],
                loaded_events,
                loaded_samples,
            )
            self.assertEqual(len(loaded_sessions), 1)
            self.assertEqual(len(loaded_sessions[0].events), 1)
            self.assertEqual(len(loaded_sessions[0].samples), 1)

    def test_fault_injection_is_rejected(self):
        with self.assertRaises(ValueError):
            ReliabilityConfig(fault_injection_enabled=True)


if __name__ == "__main__":
    unittest.main()
