"""Offline condition-wise robustness evaluator."""

from dataclasses import dataclass, field
from html import escape
from typing import Any, Dict, List, Optional, Tuple
import csv
import os

from .detection_accuracy import (
    DetectionAccuracyEvaluator,
    EvaluationConfig,
    GroundTruth,
    Prediction,
)


@dataclass(frozen=True)
class ConditionLabel:
    image_id: str
    condition: str
    split: str = "test"


@dataclass(frozen=True)
class InferenceLatency:
    image_id: str
    latency_ms: float
    split: str = "test"


@dataclass(frozen=True)
class RobustnessConfig:
    conditions: Tuple[str, ...] = (
        "daylight",
        "low_illumination",
        "backlighting",
        "shadows",
        "partial_occlusion",
        "motion_blur",
        "camera_distance",
        "animal_scale",
        "dense_vegetation",
        "background_complexity",
        "rain_or_adverse_weather",
    )
    minimum_samples: int = 30
    confidence_threshold: float = 0.25
    iou_threshold: float = 0.50
    class_ids: Tuple[int, ...] = (0, 1, 2, 3)
    class_names: Dict[int, str] = field(
        default_factory=lambda: {
            0: "Buffalo",
            1: "Elephant",
            2: "Rhino",
            3: "Zebra",
        }
    )
    split: str = "test"

    def __post_init__(self) -> None:
        if self.minimum_samples < 1:
            raise ValueError("minimum_samples must be at least 1")
        if self.confidence_threshold < 0 or self.confidence_threshold > 1:
            raise ValueError("confidence_threshold must be in [0,1]")
        if self.iou_threshold < 0 or self.iou_threshold > 1:
            raise ValueError("iou_threshold must be in [0,1]")


@dataclass(frozen=True)
class ConditionMetrics:
    condition: str
    sample_count: int
    tested: bool
    insufficient_sample_size: bool
    precision: Optional[float]
    recall: Optional[float]
    f1_score: Optional[float]
    map50: Optional[float]
    false_positive_rate: Optional[float]
    false_negative_rate: Optional[float]
    mean_confidence: Optional[float]
    inference_latency_ms: Optional[float]


@dataclass(frozen=True)
class RobustnessReport:
    config: RobustnessConfig
    condition_metrics: List[ConditionMetrics]

    def export(self, output_dir: str) -> None:
        os.makedirs(output_dir, exist_ok=True)
        graphs_dir = os.path.join(output_dir, "graphs")
        os.makedirs(graphs_dir, exist_ok=True)

        rows = []
        for metrics in self.condition_metrics:
            rows.append(
                [
                    metrics.condition,
                    metrics.sample_count,
                    metrics.tested,
                    metrics.insufficient_sample_size,
                    metrics.precision,
                    metrics.recall,
                    metrics.f1_score,
                    metrics.map50,
                    metrics.false_positive_rate,
                    metrics.false_negative_rate,
                    metrics.mean_confidence,
                    metrics.inference_latency_ms,
                ]
            )
        with open(
            os.path.join(output_dir, "condition_metrics.csv"),
            "w",
            newline="",
            encoding="utf-8",
        ) as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "condition",
                    "sample_count",
                    "tested",
                    "insufficient_sample_size",
                    "precision",
                    "recall",
                    "f1_score",
                    "map50",
                    "false_positive_rate",
                    "false_negative_rate",
                    "mean_confidence",
                    "inference_latency_ms",
                ]
            )
            writer.writerows(rows)

        _write_bar_chart(
            os.path.join(graphs_dir, "condition_comparison.svg"),
            "Condition comparison",
            self.condition_metrics,
            ("precision", "recall", "f1_score", "map50"),
        )
        _write_bar_chart(
            os.path.join(graphs_dir, "sample_counts.svg"),
            "Sample counts",
            self.condition_metrics,
            ("sample_count",),
        )
        _write_bar_chart(
            os.path.join(graphs_dir, "precision_recall.svg"),
            "Precision and recall",
            self.condition_metrics,
            ("precision", "recall"),
        )
        _write_bar_chart(
            os.path.join(graphs_dir, "mean_confidence.svg"),
            "Mean confidence",
            self.condition_metrics,
            ("mean_confidence",),
        )
        _write_bar_chart(
            os.path.join(graphs_dir, "inference_latency.svg"),
            "Inference latency",
            self.condition_metrics,
            ("inference_latency_ms",),
        )


class RobustnessEvaluator:
    def __init__(self, config: RobustnessConfig) -> None:
        self.config = config

    def evaluate(
        self,
        ground_truth: List[GroundTruth],
        predictions: List[Prediction],
        condition_labels: List[ConditionLabel],
        inference_latencies: Optional[List[InferenceLatency]] = None,
    ) -> RobustnessReport:
        condition_images = {
            condition: set()
            for condition in self.config.conditions
        }
        for label in condition_labels:
            if label.split != self.config.split:
                continue
            if label.condition in condition_images:
                condition_images[label.condition].add(label.image_id)

        latency_by_image = {}
        for latency in inference_latencies or []:
            if latency.split != self.config.split:
                continue
            latency_by_image.setdefault(latency.image_id, []).append(
                latency.latency_ms
            )

        condition_metrics = []
        for condition in self.config.conditions:
            image_ids = condition_images[condition]
            sample_count = len(image_ids)
            tested = sample_count > 0
            insufficient = (
                tested
                and sample_count < self.config.minimum_samples
            )
            if not tested:
                condition_metrics.append(
                    ConditionMetrics(
                        condition=condition,
                        sample_count=0,
                        tested=False,
                        insufficient_sample_size=False,
                        precision=None,
                        recall=None,
                        f1_score=None,
                        map50=None,
                        false_positive_rate=None,
                        false_negative_rate=None,
                        mean_confidence=None,
                        inference_latency_ms=None,
                    )
                )
                continue

            selected_ground_truth = [
                item
                for item in ground_truth
                if item.split == self.config.split
                and item.image_id in image_ids
                and item.class_id in self.config.class_ids
            ]
            selected_predictions = [
                item
                for item in predictions
                if item.split == self.config.split
                and item.image_id in image_ids
                and item.class_id in self.config.class_ids
            ]
            accuracy_config = EvaluationConfig(
                class_ids=self.config.class_ids,
                class_names=self.config.class_names,
                confidence_thresholds=(self.config.confidence_threshold,),
                iou_threshold=self.config.iou_threshold,
                map_iou_thresholds=(0.50,),
                split=self.config.split,
            )
            accuracy_report = DetectionAccuracyEvaluator(
                accuracy_config
            ).evaluate(
                selected_ground_truth,
                selected_predictions,
            )
            aggregate = accuracy_report.threshold_results[0].aggregate
            false_positive_rate = 1.0 - aggregate.precision
            false_negative_rate = 1.0 - aggregate.recall
            confidences = [
                item.confidence for item in selected_predictions
            ]
            mean_confidence = (
                sum(confidences) / len(confidences)
                if confidences
                else None
            )
            latencies = [
                latency
                for image_id in image_ids
                for latency in latency_by_image.get(image_id, [])
            ]
            mean_latency = (
                sum(latencies) / len(latencies)
                if latencies
                else None
            )
            condition_metrics.append(
                ConditionMetrics(
                    condition=condition,
                    sample_count=sample_count,
                    tested=True,
                    insufficient_sample_size=insufficient,
                    precision=aggregate.precision,
                    recall=aggregate.recall,
                    f1_score=aggregate.f1_score,
                    map50=aggregate.map50,
                    false_positive_rate=false_positive_rate,
                    false_negative_rate=false_negative_rate,
                    mean_confidence=mean_confidence,
                    inference_latency_ms=mean_latency,
                )
            )

        return RobustnessReport(
            config=self.config,
            condition_metrics=condition_metrics,
        )


def load_condition_labels_csv(path: str) -> List[ConditionLabel]:
    labels = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            labels.append(
                ConditionLabel(
                    image_id=row["image_id"],
                    condition=row["condition"],
                    split=row.get("split", "test"),
                )
            )
    return labels


def load_inference_latency_csv(path: str) -> List[InferenceLatency]:
    latencies = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            latencies.append(
                InferenceLatency(
                    image_id=row["image_id"],
                    latency_ms=float(row["latency_ms"]),
                    split=row.get("split", "test"),
                )
            )
    return latencies


def _write_bar_chart(
    path: str,
    title: str,
    metrics: List[ConditionMetrics],
    fields: Tuple[str, ...],
) -> None:
    width = 900
    height = 520
    left = 90
    top = 60
    bottom = 100
    plot_width = width - left - 30
    plot_height = height - top - bottom
    colors = ["#1976D2", "#D32F2F", "#388E3C", "#F57C00"]
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">%s</text>"
        % (width // 2, escape(title)),
    ]
    tested = [item for item in metrics if item.tested]
    if not tested:
        parts.append("</svg>")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(parts))
        return

    values = []
    for field_name in fields:
        values.extend(
            float(getattr(item, field_name))
            for item in tested
            if getattr(item, field_name) is not None
        )
    maximum = max(values) if values else 1
    group_width = plot_width / len(tested)
    bar_width = group_width / (len(fields) + 1)
    for condition_index, item in enumerate(tested):
        x0 = left + condition_index * group_width
        for field_index, field_name in enumerate(fields):
            value = getattr(item, field_name)
            if value is None:
                continue
            normalized = float(value) / maximum if maximum > 0 else 0
            bar_height = normalized * plot_height
            x = x0 + field_index * bar_width
            y = top + plot_height - bar_height
            parts.append(
                "<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" "
                "height=\"%.2f\" fill=\"%s\"/>"
                % (
                    x,
                    y,
                    bar_width - 2,
                    bar_height,
                    colors[field_index % len(colors)],
                )
            )
        parts.append(
            "<text x=\"%.2f\" y=\"%d\" font-size=\"11\" "
            "text-anchor=\"middle\">%s</text>"
            % (
                x0 + group_width / 2,
                top + plot_height + 20,
                escape(item.condition),
            )
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))
