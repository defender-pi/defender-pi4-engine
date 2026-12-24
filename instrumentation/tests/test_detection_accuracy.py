import csv
import tempfile
import unittest
from pathlib import Path

from instrumentation.offline.detection_accuracy import (
    BoundingBox,
    DetectionAccuracyEvaluator,
    EvaluationConfig,
    GroundTruth,
    Prediction,
    _match_predictions,
    load_ground_truth_csv,
    load_predictions_csv,
)


class DetectionAccuracyTests(unittest.TestCase):
    def test_iou(self):
        first = BoundingBox(0, 0, 10, 10)
        second = BoundingBox(5, 5, 15, 15)
        self.assertAlmostEqual(first.iou(second), 25 / 175)

    def test_one_to_one_matching_prevents_duplicate_true_positive(self):
        ground_truth = [
            GroundTruth("img", 0, BoundingBox(0, 0, 10, 10))
        ]
        predictions = [
            Prediction("img", 0, 0.9, BoundingBox(0, 0, 10, 10)),
            Prediction("img", 0, 0.8, BoundingBox(0, 0, 10, 10)),
        ]
        result = _match_predictions(ground_truth, predictions, 0.5)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(len(result.unmatched_predictions), 1)
        self.assertEqual(len(result.unmatched_ground_truth), 0)

    def test_precision_recall_f1_and_confusion_matrix(self):
        ground_truth = [
            GroundTruth("img1", 0, BoundingBox(0, 0, 10, 10)),
            GroundTruth("img2", 1, BoundingBox(0, 0, 10, 10)),
        ]
        predictions = [
            Prediction("img1", 0, 0.9, BoundingBox(0, 0, 10, 10)),
            Prediction("img1", 0, 0.8, BoundingBox(0, 0, 10, 10)),
            Prediction("img2", 1, 0.9, BoundingBox(0, 0, 10, 10)),
            Prediction("img2", 2, 0.8, BoundingBox(0, 0, 10, 10)),
        ]
        report = DetectionAccuracyEvaluator(
            EvaluationConfig(
                confidence_thresholds=(0.25,),
                iou_threshold=0.5,
            )
        ).evaluate(ground_truth, predictions)
        aggregate = report.threshold_results[0].aggregate
        self.assertEqual(aggregate.true_positives, 2)
        self.assertEqual(aggregate.false_positives, 2)
        self.assertEqual(aggregate.false_negatives, 0)
        self.assertAlmostEqual(aggregate.precision, 0.5)
        self.assertAlmostEqual(aggregate.recall, 1.0)
        self.assertAlmostEqual(aggregate.f1_score, 2 / 3)

        matrix = aggregate.confusion_matrix
        labels = aggregate.confusion_labels
        self.assertEqual(matrix[0][0], 1)
        self.assertEqual(matrix[1][1], 1)
        self.assertEqual(matrix[-1][2], 1)
        self.assertIn("background", labels)

    def test_ap_and_map(self):
        ground_truth = [
            GroundTruth("img", 0, BoundingBox(0, 0, 10, 10))
        ]
        predictions = [
            Prediction("img", 0, 0.9, BoundingBox(0, 0, 10, 10)),
            Prediction("img", 0, 0.8, BoundingBox(0, 0, 10, 10)),
        ]
        config = EvaluationConfig(
            class_ids=(0,),
            confidence_thresholds=(0.25,),
            map_iou_thresholds=(0.50, 0.75),
        )
        report = DetectionAccuracyEvaluator(config).evaluate(
            ground_truth, predictions
        )
        aggregate = report.threshold_results[0].aggregate
        self.assertAlmostEqual(aggregate.map50, 1.0)
        self.assertAlmostEqual(aggregate.map50_95, 1.0)
        self.assertEqual(len(report.threshold_results[0].ap_curves[0]), 2)

    def test_human_class_and_split_are_excluded(self):
        ground_truth = [
            GroundTruth("train", 0, BoundingBox(0, 0, 10, 10), "train"),
            GroundTruth("test-human", 4, BoundingBox(0, 0, 10, 10), "test"),
            GroundTruth("test", 0, BoundingBox(0, 0, 10, 10), "test"),
        ]
        predictions = [
            Prediction("train", 0, 0.9, BoundingBox(0, 0, 10, 10), "train"),
            Prediction("test-human", 4, 0.9, BoundingBox(0, 0, 10, 10), "test"),
            Prediction("test", 0, 0.9, BoundingBox(0, 0, 10, 10), "test"),
        ]
        config = EvaluationConfig(
            class_ids=(0, 1, 2, 3),
            confidence_thresholds=(0.25,),
            split="test",
        )
        report = DetectionAccuracyEvaluator(config).evaluate(
            ground_truth, predictions
        )
        self.assertEqual(report.excluded_ground_truth_count, 2)
        self.assertEqual(report.excluded_prediction_count, 2)
        aggregate = report.threshold_results[0].aggregate
        self.assertEqual(aggregate.true_positives, 1)
        self.assertEqual(aggregate.split, "test")

    def test_iou_distribution_and_export(self):
        ground_truth = [
            GroundTruth("img", 0, BoundingBox(0, 0, 10, 10))
        ]
        predictions = [
            Prediction("img", 0, 0.9, BoundingBox(0, 0, 10, 10))
        ]
        report = DetectionAccuracyEvaluator(
            EvaluationConfig(confidence_thresholds=(0.25,))
        ).evaluate(ground_truth, predictions)
        result = report.threshold_results[0]
        self.assertEqual(len(result.iou_pairs), 1)
        self.assertAlmostEqual(result.iou_pairs[0].iou, 1.0)

        with tempfile.TemporaryDirectory() as directory:
            report.export(directory)
            expected = {
                "aggregate.csv",
                "per_image.csv",
                "class_metrics.csv",
                "confusion_matrix.csv",
                "iou_distribution.csv",
                "ap_curve.csv",
            }
            self.assertTrue(expected.issubset({
                path.name for path in Path(directory).iterdir()
            }))
            graphs = Path(directory) / "graphs"
            self.assertTrue((graphs / "precision_recall_0_25.svg").exists())
            self.assertTrue((graphs / "iou_distribution_0_25.svg").exists())
            self.assertTrue((graphs / "confusion_matrix_0_25.svg").exists())

    def test_csv_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            ground_truth_path = Path(directory) / "ground_truth.csv"
            prediction_path = Path(directory) / "predictions.csv"
            with ground_truth_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    ["image_id", "split", "class_id", "x1", "y1", "x2", "y2"]
                )
                writer.writerow(["img", "test", 0, 0, 0, 10, 10])
            with prediction_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "image_id",
                        "split",
                        "class_id",
                        "confidence",
                        "x1",
                        "y1",
                        "x2",
                        "y2",
                    ]
                )
                writer.writerow(["img", "test", 0, 0.9, 0, 0, 10, 10])

            ground_truth = load_ground_truth_csv(str(ground_truth_path))
            predictions = load_predictions_csv(str(prediction_path))
            self.assertEqual(len(ground_truth), 1)
            self.assertEqual(len(predictions), 1)
            self.assertEqual(ground_truth[0].split, "test")
            self.assertAlmostEqual(predictions[0].confidence, 0.9)


if __name__ == "__main__":
    unittest.main()
