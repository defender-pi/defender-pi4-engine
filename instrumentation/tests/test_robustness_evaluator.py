import csv
import tempfile
import unittest
from pathlib import Path

from instrumentation.offline.detection_accuracy import (
    BoundingBox,
    GroundTruth,
    Prediction,
)
from instrumentation.offline.robustness_evaluator import (
    ConditionLabel,
    InferenceLatency,
    RobustnessConfig,
    RobustnessEvaluator,
    load_condition_labels_csv,
    load_inference_latency_csv,
)


class RobustnessEvaluatorTests(unittest.TestCase):
    def test_condition_metrics_and_insufficient_sample_size(self):
        ground_truth = [
            GroundTruth("day1", 0, BoundingBox(0, 0, 10, 10)),
            GroundTruth("day2", 0, BoundingBox(0, 0, 10, 10)),
            GroundTruth("low1", 0, BoundingBox(0, 0, 10, 10)),
            GroundTruth("train1", 0, BoundingBox(0, 0, 10, 10), "train"),
        ]
        predictions = [
            Prediction("day1", 0, 0.9, BoundingBox(0, 0, 10, 10)),
            Prediction("day2", 0, 0.8, BoundingBox(20, 20, 30, 30)),
            Prediction("train1", 0, 0.9, BoundingBox(0, 0, 10, 10), "train"),
        ]
        condition_labels = [
            ConditionLabel("day1", "daylight"),
            ConditionLabel("day2", "daylight"),
            ConditionLabel("low1", "low_illumination"),
            ConditionLabel("train1", "daylight", "train"),
        ]
        latencies = [
            InferenceLatency("day1", 10),
            InferenceLatency("day2", 20),
            InferenceLatency("low1", 30),
            InferenceLatency("train1", 999, "train"),
        ]
        config = RobustnessConfig(
            conditions=("daylight", "low_illumination", "rain_or_adverse_weather"),
            minimum_samples=2,
            confidence_threshold=0.25,
            split="test",
        )
        report = RobustnessEvaluator(config).evaluate(
            ground_truth,
            predictions,
            condition_labels,
            latencies,
        )
        metrics = {
            item.condition: item for item in report.condition_metrics
        }

        daylight = metrics["daylight"]
        self.assertEqual(daylight.sample_count, 2)
        self.assertTrue(daylight.tested)
        self.assertFalse(daylight.insufficient_sample_size)
        self.assertAlmostEqual(daylight.precision, 0.5)
        self.assertAlmostEqual(daylight.recall, 0.5)
        self.assertAlmostEqual(daylight.f1_score, 0.5)
        self.assertAlmostEqual(daylight.map50, 0.125)
        self.assertAlmostEqual(daylight.false_positive_rate, 0.5)
        self.assertAlmostEqual(daylight.false_negative_rate, 0.5)
        self.assertAlmostEqual(daylight.mean_confidence, 0.85)
        self.assertAlmostEqual(daylight.inference_latency_ms, 15)

        low = metrics["low_illumination"]
        self.assertTrue(low.insufficient_sample_size)
        self.assertEqual(low.sample_count, 1)
        self.assertAlmostEqual(low.precision, 0.0)
        self.assertAlmostEqual(low.recall, 0.0)
        self.assertIsNone(low.mean_confidence)
        self.assertAlmostEqual(low.inference_latency_ms, 30)

        rain = metrics["rain_or_adverse_weather"]
        self.assertFalse(rain.tested)
        self.assertIsNone(rain.precision)
        self.assertIsNone(rain.map50)

    def test_export(self):
        ground_truth = [
            GroundTruth("img", 0, BoundingBox(0, 0, 10, 10))
        ]
        predictions = [
            Prediction("img", 0, 0.9, BoundingBox(0, 0, 10, 10))
        ]
        labels = [ConditionLabel("img", "daylight")]
        report = RobustnessEvaluator(
            RobustnessConfig(
                conditions=("daylight", "rain_or_adverse_weather"),
                minimum_samples=1,
            )
        ).evaluate(ground_truth, predictions, labels)

        with tempfile.TemporaryDirectory() as directory:
            report.export(directory)
            self.assertTrue(
                (Path(directory) / "condition_metrics.csv").exists()
            )
            graphs = Path(directory) / "graphs"
            self.assertTrue(
                (graphs / "condition_comparison.svg").exists()
            )
            self.assertTrue((graphs / "sample_counts.svg").exists())
            self.assertTrue((graphs / "precision_recall.svg").exists())
            self.assertTrue((graphs / "mean_confidence.svg").exists())
            self.assertTrue((graphs / "inference_latency.svg").exists())

    def test_csv_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            condition_path = Path(directory) / "conditions.csv"
            latency_path = Path(directory) / "latencies.csv"
            with condition_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["image_id", "condition", "split"])
                writer.writerow(["img", "daylight", "test"])
            with latency_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["image_id", "latency_ms", "split"])
                writer.writerow(["img", 12.5, "test"])

            conditions = load_condition_labels_csv(str(condition_path))
            latencies = load_inference_latency_csv(str(latency_path))
            self.assertEqual(conditions[0].condition, "daylight")
            self.assertAlmostEqual(latencies[0].latency_ms, 12.5)


if __name__ == "__main__":
    unittest.main()
