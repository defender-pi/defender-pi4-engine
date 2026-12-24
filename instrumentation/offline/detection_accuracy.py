"""Offline labelled detection accuracy evaluator."""

from dataclasses import dataclass, field
from html import escape
from typing import Any, Dict, Iterable, List, Optional, Tuple
import csv
import math
import os


@dataclass(frozen=True)
class BoundingBox:
    x1: float
    y1: float
    x2: float
    y2: float

    @classmethod
    def from_xywh(cls, x: float, y: float, w: float, h: float) -> "BoundingBox":
        return cls(x, y, x + w, y + h)

    def area(self) -> float:
        return max(self.x2 - self.x1, 0) * max(self.y2 - self.y1, 0)

    def iou(self, other: "BoundingBox") -> float:
        intersection_x1 = max(self.x1, other.x1)
        intersection_y1 = max(self.y1, other.y1)
        intersection_x2 = min(self.x2, other.x2)
        intersection_y2 = min(self.y2, other.y2)
        intersection = max(intersection_x2 - intersection_x1, 0) * max(
            intersection_y2 - intersection_y1, 0
        )
        union = self.area() + other.area() - intersection
        return intersection / union if union > 0 else 0.0


@dataclass(frozen=True)
class GroundTruth:
    image_id: str
    class_id: int
    box: BoundingBox
    split: str = "test"


@dataclass(frozen=True)
class Prediction:
    image_id: str
    class_id: int
    confidence: float
    box: BoundingBox
    split: str = "test"


@dataclass(frozen=True)
class EvaluationConfig:
    class_ids: Tuple[int, ...] = (0, 1, 2, 3)
    class_names: Dict[int, str] = field(
        default_factory=lambda: {
            0: "Buffalo",
            1: "Elephant",
            2: "Rhino",
            3: "Zebra",
        }
    )
    confidence_thresholds: Tuple[float, ...] = (0.25,)
    iou_threshold: float = 0.50
    map_iou_thresholds: Tuple[float, ...] = tuple(
        round(0.50 + 0.05 * index, 2) for index in range(10)
    )
    box_format: str = "xyxy"
    split: str = "test"

    def __post_init__(self) -> None:
        if self.box_format not in ("xyxy", "xywh"):
            raise ValueError("box_format must be xyxy or xywh")
        if not self.class_ids:
            raise ValueError("class_ids cannot be empty")
        if any(
            threshold < 0 or threshold > 1
            for threshold in self.confidence_thresholds
        ):
            raise ValueError("confidence thresholds must be in [0,1]")
        if self.iou_threshold < 0 or self.iou_threshold > 1:
            raise ValueError("iou_threshold must be in [0,1]")
        if any(
            threshold < 0 or threshold > 1
            for threshold in self.map_iou_thresholds
        ):
            raise ValueError("map_iou_thresholds must be in [0,1]")


@dataclass(frozen=True)
class APCurvePoint:
    recall: float
    precision: float


@dataclass(frozen=True)
class ClassMetrics:
    class_id: int
    class_name: str
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float
    ap50: float
    ap50_95: float


@dataclass(frozen=True)
class PerImageMetrics:
    image_id: str
    split: str
    confidence_threshold: float
    iou_threshold: float
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float


@dataclass(frozen=True)
class AggregateMetrics:
    split: str
    confidence_threshold: float
    iou_threshold: float
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float
    map50: float
    map50_95: float
    class_metrics: List[ClassMetrics]
    confusion_matrix: List[List[int]]
    confusion_labels: List[str]


@dataclass(frozen=True)
class Match:
    prediction: Prediction
    ground_truth: GroundTruth
    iou: float


@dataclass(frozen=True)
class MatchResult:
    matches: List[Match]
    unmatched_predictions: List[Prediction]
    unmatched_ground_truth: List[GroundTruth]


@dataclass(frozen=True)
class IoUPair:
    image_id: str
    ground_truth_class: int
    prediction_class: int
    iou: float


@dataclass(frozen=True)
class EvaluationResult:
    aggregate: AggregateMetrics
    per_image: List[PerImageMetrics]
    iou_pairs: List[IoUPair]
    ap_curves: Dict[int, List[APCurvePoint]]


@dataclass(frozen=True)
class EvaluationReport:
    config: EvaluationConfig
    threshold_results: List[EvaluationResult]
    excluded_ground_truth_count: int
    excluded_prediction_count: int

    def export(self, output_dir: str) -> None:
        os.makedirs(output_dir, exist_ok=True)
        graphs_dir = os.path.join(output_dir, "graphs")
        os.makedirs(graphs_dir, exist_ok=True)

        _write_csv(
            os.path.join(output_dir, "aggregate.csv"),
            [
                "confidence_threshold",
                "split",
                "true_positives",
                "false_positives",
                "false_negatives",
                "precision",
                "recall",
                "f1_score",
                "map50",
                "map50_95",
            ],
            [
                [
                    result.aggregate.confidence_threshold,
                    result.aggregate.split,
                    result.aggregate.true_positives,
                    result.aggregate.false_positives,
                    result.aggregate.false_negatives,
                    result.aggregate.precision,
                    result.aggregate.recall,
                    result.aggregate.f1_score,
                    result.aggregate.map50,
                    result.aggregate.map50_95,
                ]
                for result in self.threshold_results
            ],
        )

        per_image_rows = []
        for result in self.threshold_results:
            for metrics in result.per_image:
                per_image_rows.append(
                    [
                        result.aggregate.confidence_threshold,
                        metrics.image_id,
                        metrics.split,
                        metrics.true_positives,
                        metrics.false_positives,
                        metrics.false_negatives,
                        metrics.precision,
                        metrics.recall,
                        metrics.f1_score,
                    ]
                )
        _write_csv(
            os.path.join(output_dir, "per_image.csv"),
            [
                "confidence_threshold",
                "image_id",
                "split",
                "true_positives",
                "false_positives",
                "false_negatives",
                "precision",
                "recall",
                "f1_score",
            ],
            per_image_rows,
        )

        class_rows = []
        for result in self.threshold_results:
            for metrics in result.aggregate.class_metrics:
                class_rows.append(
                    [
                        result.aggregate.confidence_threshold,
                        metrics.class_id,
                        metrics.class_name,
                        metrics.true_positives,
                        metrics.false_positives,
                        metrics.false_negatives,
                        metrics.precision,
                        metrics.recall,
                        metrics.f1_score,
                        metrics.ap50,
                        metrics.ap50_95,
                    ]
                )
        _write_csv(
            os.path.join(output_dir, "class_metrics.csv"),
            [
                "confidence_threshold",
                "class_id",
                "class_name",
                "true_positives",
                "false_positives",
                "false_negatives",
                "precision",
                "recall",
                "f1_score",
                "ap50",
                "ap50_95",
            ],
            class_rows,
        )

        confusion_rows = []
        for result in self.threshold_results:
            matrix = result.aggregate.confusion_matrix
            labels = result.aggregate.confusion_labels
            for row_index, row in enumerate(matrix):
                for column_index, value in enumerate(row):
                    confusion_rows.append(
                        [
                            result.aggregate.confidence_threshold,
                            labels[row_index],
                            labels[column_index],
                            value,
                        ]
                    )
        _write_csv(
            os.path.join(output_dir, "confusion_matrix.csv"),
            [
                "confidence_threshold",
                "ground_truth_class",
                "prediction_class",
                "count",
            ],
            confusion_rows,
        )

        iou_rows = []
        for result in self.threshold_results:
            for pair in result.iou_pairs:
                iou_rows.append(
                    [
                        result.aggregate.confidence_threshold,
                        pair.image_id,
                        pair.ground_truth_class,
                        pair.prediction_class,
                        pair.iou,
                    ]
                )
        _write_csv(
            os.path.join(output_dir, "iou_distribution.csv"),
            [
                "confidence_threshold",
                "image_id",
                "ground_truth_class",
                "prediction_class",
                "iou",
            ],
            iou_rows,
        )

        ap_rows = []
        for result in self.threshold_results:
            for class_id, points in result.ap_curves.items():
                for point in points:
                    ap_rows.append(
                        [
                            result.aggregate.confidence_threshold,
                            class_id,
                            result.aggregate.iou_threshold,
                            point.recall,
                            point.precision,
                        ]
                    )
        _write_csv(
            os.path.join(output_dir, "ap_curve.csv"),
            [
                "confidence_threshold",
                "class_id",
                "iou_threshold",
                "recall",
                "precision",
            ],
            ap_rows,
        )

        self._write_graphs(graphs_dir)

    def _write_graphs(self, graphs_dir: str) -> None:
        for result in self.threshold_results:
            suffix = str(result.aggregate.confidence_threshold).replace(
                ".", "_"
            )
            series = []
            for class_id, points in result.ap_curves.items():
                label = self.config.class_names.get(
                    class_id, str(class_id)
                )
                series.append(
                    (
                        label,
                        [(point.recall, point.precision) for point in points],
                    )
                )
            _write_line_chart(
                os.path.join(
                    graphs_dir,
                    "precision_recall_%s.svg" % suffix,
                ),
                "Precision-recall curves",
                series,
            )
            _write_iou_histogram(
                os.path.join(
                    graphs_dir,
                    "iou_distribution_%s.svg" % suffix,
                ),
                [pair.iou for pair in result.iou_pairs],
            )
            _write_confusion_matrix(
                os.path.join(
                    graphs_dir,
                    "confusion_matrix_%s.svg" % suffix,
                ),
                result.aggregate.confusion_matrix,
                result.aggregate.confusion_labels,
            )


def _write_csv(path: str, header: List[str], rows: Iterable[List[Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _write_line_chart(
    path: str,
    title: str,
    series: List[Tuple[str, List[Tuple[float, float]]]],
) -> None:
    width = 800
    height = 500
    left = 70
    right = 30
    top = 50
    bottom = 60
    plot_width = width - left - right
    plot_height = height - top - bottom
    colors = ["#1976D2", "#D32F2F", "#388E3C", "#F57C00", "#7B1FA2"]
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">%s</text>"
        % (width // 2, escape(title)),
        "<line x1=\"%d\" y1=\"%d\" x2=\"%d\" y2=\"%d\" "
        "stroke=\"#333\"/>"
        % (left, top + plot_height, left + plot_width, top + plot_height),
        "<line x1=\"%d\" y1=\"%d\" x2=\"%d\" y2=\"%d\" "
        "stroke=\"#333\"/>"
        % (left, top, left, top + plot_height),
    ]
    for index, (label, points) in enumerate(series):
        color = colors[index % len(colors)]
        coordinates = []
        for x, y in points:
            px = left + x * plot_width
            py = top + plot_height - y * plot_height
            coordinates.append("%.2f,%.2f" % (px, py))
        parts.append(
            "<polyline points=\"%s\" fill=\"none\" "
            "stroke=\"%s\" stroke-width=\"2\"/>"
            % (" ".join(coordinates), color)
        )
        parts.append(
            "<text x=\"%d\" y=\"%d\" font-size=\"12\" fill=\"%s\">%s</text>"
            % (
                left + plot_width - 100,
                top + 20 + index * 18,
                color,
                escape(label),
            )
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def _write_iou_histogram(path: str, values: List[float]) -> None:
    bins = [0] * 10
    for value in values:
        index = min(int(value * 10), 9)
        bins[index] += 1
    maximum = max(bins) if bins else 0
    width = 800
    height = 500
    left = 70
    top = 50
    plot_width = width - left - 30
    plot_height = height - top - 60
    bar_width = plot_width / 10
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">IoU distribution</text>"
        % (width // 2),
    ]
    for index, count in enumerate(bins):
        bar_height = (
            count / maximum * plot_height if maximum > 0 else 0
        )
        x = left + index * bar_width
        y = top + plot_height - bar_height
        parts.append(
            "<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" "
            "height=\"%.2f\" fill=\"#1976D2\"/>"
            % (x, y, bar_width - 2, bar_height)
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def _write_confusion_matrix(
    path: str,
    matrix: List[List[int]],
    labels: List[str],
) -> None:
    width = 800
    height = 600
    cell = 80
    left = 180
    top = 80
    maximum = max(
        (value for row in matrix for value in row),
        default=1,
    )
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">Confusion matrix</text>"
        % (width // 2),
    ]
    for row_index, row in enumerate(matrix):
        for column_index, value in enumerate(row):
            intensity = value / maximum if maximum > 0 else 0
            color = int(255 - intensity * 180)
            x = left + column_index * cell
            y = top + row_index * cell
            parts.append(
                "<rect x=\"%d\" y=\"%d\" width=\"%d\" height=\"%d\" "
                "fill=\"rgb(%d,%d,%d)\" stroke=\"#333\"/>"
                % (x, y, cell, cell, color, color, 255)
            )
            parts.append(
                "<text x=\"%d\" y=\"%d\" font-size=\"12\" "
                "text-anchor=\"middle\">%d</text>"
                % (x + cell // 2, y + cell // 2, value)
            )
    for index, label in enumerate(labels):
        parts.append(
            "<text x=\"%d\" y=\"%d\" font-size=\"12\" "
            "text-anchor=\"end\">%s</text>"
            % (left - 10, top + index * cell + cell // 2, escape(label))
        )
        parts.append(
            "<text x=\"%d\" y=\"%d\" font-size=\"12\" "
            "text-anchor=\"middle\">%s</text>"
            % (
                left + index * cell + cell // 2,
                top - 10,
                escape(label),
            )
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def _safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _precision_recall_f1(
    true_positives: int,
    false_positives: int,
    false_negatives: int,
) -> Tuple[float, float, float]:
    precision = _safe_divide(
        true_positives,
        true_positives + false_positives,
    )
    recall = _safe_divide(
        true_positives,
        true_positives + false_negatives,
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )
    return precision, recall, f1


def _average_precision(
    predictions: List[Prediction],
    ground_truth: List[GroundTruth],
    iou_threshold: float,
) -> Tuple[float, List[APCurvePoint]]:
    if not ground_truth:
        return 0.0, []
    match_result = _match_predictions(
        ground_truth,
        predictions,
        iou_threshold,
    )
    matched_prediction_ids = {
        id(match.prediction) for match in match_result.matches
    }
    sorted_predictions = sorted(
        predictions,
        key=lambda prediction: prediction.confidence,
        reverse=True,
    )
    true_positives = []
    false_positives = []
    tp_count = 0
    fp_count = 0
    for prediction in sorted_predictions:
        if id(prediction) in matched_prediction_ids:
            tp_count += 1
            true_positives.append(1)
            false_positives.append(0)
        else:
            fp_count += 1
            true_positives.append(0)
            false_positives.append(1)

    recalls = []
    precisions = []
    for index in range(len(sorted_predictions)):
        tp = sum(true_positives[: index + 1])
        fp = sum(false_positives[: index + 1])
        recalls.append(tp / len(ground_truth))
        precisions.append(tp / (tp + fp))

    if not recalls:
        return 0.0, []

    mrec = [0.0] + recalls + [1.0]
    mpre = [0.0] + precisions + [0.0]
    for index in range(len(mpre) - 2, -1, -1):
        mpre[index] = max(mpre[index], mpre[index + 1])
    indices = [
        index
        for index in range(1, len(mrec))
        if mrec[index] != mrec[index - 1]
    ]
    average_precision = sum(
        (mrec[index] - mrec[index - 1]) * mpre[index]
        for index in indices
    )
    points = [
        APCurvePoint(recall=recall, precision=precision)
        for recall, precision in zip(recalls, precisions)
    ]
    return average_precision, points


def _match_predictions(
    ground_truth: List[GroundTruth],
    predictions: List[Prediction],
    iou_threshold: float,
) -> MatchResult:
    matches = []
    unmatched_predictions = []
    matched_ground_truth_ids = set()
    sorted_predictions = sorted(
        predictions,
        key=lambda prediction: prediction.confidence,
        reverse=True,
    )
    for prediction in sorted_predictions:
        candidates = [
            ground_truth_item
            for ground_truth_item in ground_truth
            if ground_truth_item.image_id == prediction.image_id
            and ground_truth_item.class_id == prediction.class_id
            and id(ground_truth_item) not in matched_ground_truth_ids
        ]
        best = None
        best_iou = 0.0
        for ground_truth_item in candidates:
            iou = prediction.box.iou(ground_truth_item.box)
            if iou >= iou_threshold and iou > best_iou:
                best = ground_truth_item
                best_iou = iou
        if best is None:
            unmatched_predictions.append(prediction)
        else:
            matched_ground_truth_ids.add(id(best))
            matches.append(Match(prediction, best, best_iou))

    unmatched_ground_truth = [
        ground_truth_item
        for ground_truth_item in ground_truth
        if id(ground_truth_item) not in matched_ground_truth_ids
    ]
    return MatchResult(
        matches,
        unmatched_predictions,
        unmatched_ground_truth,
    )


class DetectionAccuracyEvaluator:
    def __init__(self, config: EvaluationConfig) -> None:
        self.config = config

    def evaluate(
        self,
        ground_truth: List[GroundTruth],
        predictions: List[Prediction],
    ) -> EvaluationReport:
        selected_ground_truth = [
            item
            for item in ground_truth
            if item.split == self.config.split
            and item.class_id in self.config.class_ids
        ]
        selected_predictions = [
            item
            for item in predictions
            if item.split == self.config.split
            and item.class_id in self.config.class_ids
        ]
        excluded_ground_truth_count = len(ground_truth) - len(
            selected_ground_truth
        )
        excluded_prediction_count = len(predictions) - len(
            selected_predictions
        )

        threshold_results = []
        for confidence_threshold in self.config.confidence_thresholds:
            threshold_results.append(
                self._evaluate_threshold(
                    selected_ground_truth,
                    selected_predictions,
                    confidence_threshold,
                )
            )
        return EvaluationReport(
            config=self.config,
            threshold_results=threshold_results,
            excluded_ground_truth_count=excluded_ground_truth_count,
            excluded_prediction_count=excluded_prediction_count,
        )

    def _evaluate_threshold(
        self,
        ground_truth: List[GroundTruth],
        predictions: List[Prediction],
        confidence_threshold: float,
    ) -> EvaluationResult:
        filtered_predictions = [
            prediction
            for prediction in predictions
            if prediction.confidence >= confidence_threshold
        ]
        match_result = _match_predictions(
            ground_truth,
            filtered_predictions,
            self.config.iou_threshold,
        )
        true_positives = len(match_result.matches)
        false_positives = len(match_result.unmatched_predictions)
        false_negatives = len(match_result.unmatched_ground_truth)
        precision, recall, f1 = _precision_recall_f1(
            true_positives,
            false_positives,
            false_negatives,
        )

        per_image = self._per_image_metrics(
            ground_truth,
            filtered_predictions,
            confidence_threshold,
        )
        class_metrics = []
        ap_curves = {}
        ap50_values = []
        ap50_95_values = []
        for class_id in self.config.class_ids:
            class_ground_truth = [
                item
                for item in ground_truth
                if item.class_id == class_id
            ]
            class_predictions = [
                item
                for item in filtered_predictions
                if item.class_id == class_id
            ]
            class_match = _match_predictions(
                class_ground_truth,
                class_predictions,
                self.config.iou_threshold,
            )
            class_tp = len(class_match.matches)
            class_fp = len(class_match.unmatched_predictions)
            class_fn = len(class_match.unmatched_ground_truth)
            class_precision, class_recall, class_f1 = (
                _precision_recall_f1(class_tp, class_fp, class_fn)
            )

            ap50, points = _average_precision(
                class_predictions,
                class_ground_truth,
                0.50,
            )
            ap_curves[class_id] = points
            ap50_values.append(ap50)
            aps = []
            for iou_threshold in self.config.map_iou_thresholds:
                ap, _ = _average_precision(
                    class_predictions,
                    class_ground_truth,
                    iou_threshold,
                )
                aps.append(ap)
            ap50_95 = sum(aps) / len(aps) if aps else 0.0
            ap50_95_values.append(ap50_95)
            class_metrics.append(
                ClassMetrics(
                    class_id=class_id,
                    class_name=self.config.class_names.get(
                        class_id, str(class_id)
                    ),
                    true_positives=class_tp,
                    false_positives=class_fp,
                    false_negatives=class_fn,
                    precision=class_precision,
                    recall=class_recall,
                    f1_score=class_f1,
                    ap50=ap50,
                    ap50_95=ap50_95,
                )
            )

        map50 = (
            sum(ap50_values) / len(ap50_values)
            if ap50_values
            else 0.0
        )
        map50_95 = (
            sum(ap50_95_values) / len(ap50_95_values)
            if ap50_95_values
            else 0.0
        )
        confusion_matrix, labels = self._confusion_matrix(
            match_result
        )
        iou_pairs = [
            IoUPair(
                image_id=match.prediction.image_id,
                ground_truth_class=match.ground_truth.class_id,
                prediction_class=match.prediction.class_id,
                iou=match.iou,
            )
            for match in match_result.matches
        ]
        aggregate = AggregateMetrics(
            split=self.config.split,
            confidence_threshold=confidence_threshold,
            iou_threshold=self.config.iou_threshold,
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
            precision=precision,
            recall=recall,
            f1_score=f1,
            map50=map50,
            map50_95=map50_95,
            class_metrics=class_metrics,
            confusion_matrix=confusion_matrix,
            confusion_labels=labels,
        )
        return EvaluationResult(
            aggregate=aggregate,
            per_image=per_image,
            iou_pairs=iou_pairs,
            ap_curves=ap_curves,
        )

    def _per_image_metrics(
        self,
        ground_truth: List[GroundTruth],
        predictions: List[Prediction],
        confidence_threshold: float,
    ) -> List[PerImageMetrics]:
        image_ids = sorted(
            {
                item.image_id
                for item in ground_truth + predictions
            }
        )
        results = []
        for image_id in image_ids:
            image_ground_truth = [
                item for item in ground_truth if item.image_id == image_id
            ]
            image_predictions = [
                item for item in predictions if item.image_id == image_id
            ]
            match_result = _match_predictions(
                image_ground_truth,
                image_predictions,
                self.config.iou_threshold,
            )
            tp = len(match_result.matches)
            fp = len(match_result.unmatched_predictions)
            fn = len(match_result.unmatched_ground_truth)
            precision, recall, f1 = _precision_recall_f1(tp, fp, fn)
            results.append(
                PerImageMetrics(
                    image_id=image_id,
                    split=self.config.split,
                    confidence_threshold=confidence_threshold,
                    iou_threshold=self.config.iou_threshold,
                    true_positives=tp,
                    false_positives=fp,
                    false_negatives=fn,
                    precision=precision,
                    recall=recall,
                    f1_score=f1,
                )
            )
        return results

    def _confusion_matrix(
        self,
        match_result: MatchResult,
    ) -> Tuple[List[List[int]], List[str]]:
        labels = [
            self.config.class_names.get(class_id, str(class_id))
            for class_id in self.config.class_ids
        ] + ["background"]
        size = len(labels)
        matrix = [[0 for _ in range(size)] for _ in range(size)]
        class_to_index = {
            class_id: index
            for index, class_id in enumerate(self.config.class_ids)
        }
        background = size - 1
        for match in match_result.matches:
            matrix[class_to_index[match.ground_truth.class_id]][
                class_to_index[match.prediction.class_id]
            ] += 1
        for prediction in match_result.unmatched_predictions:
            matrix[background][
                class_to_index[prediction.class_id]
            ] += 1
        for ground_truth in match_result.unmatched_ground_truth:
            matrix[class_to_index[ground_truth.class_id]][background] += 1
        return matrix, labels


def load_ground_truth_csv(
    path: str,
    box_format: str = "xyxy",
) -> List[GroundTruth]:
    return _load_csv(path, box_format, is_prediction=False)


def load_predictions_csv(
    path: str,
    box_format: str = "xyxy",
) -> List[Prediction]:
    return _load_csv(path, box_format, is_prediction=True)


def _load_csv(
    path: str,
    box_format: str,
    is_prediction: bool,
) -> List[Any]:
    if box_format not in ("xyxy", "xywh"):
        raise ValueError("box_format must be xyxy or xywh")
    items = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if box_format == "xyxy":
                box = BoundingBox(
                    float(row["x1"]),
                    float(row["y1"]),
                    float(row["x2"]),
                    float(row["y2"]),
                )
            else:
                box = BoundingBox.from_xywh(
                    float(row["x"]),
                    float(row["y"]),
                    float(row["w"]),
                    float(row["h"]),
                )
            if is_prediction:
                items.append(
                    Prediction(
                        image_id=row["image_id"],
                        class_id=int(row["class_id"]),
                        confidence=float(row["confidence"]),
                        box=box,
                        split=row.get("split", "test"),
                    )
                )
            else:
                items.append(
                    GroundTruth(
                        image_id=row["image_id"],
                        class_id=int(row["class_id"]),
                        box=box,
                        split=row.get("split", "test"),
                    )
                )
    return items
