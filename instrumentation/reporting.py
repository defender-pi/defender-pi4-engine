"""Publication-ready research reporting and visualization."""

from dataclasses import dataclass
from html import escape
from typing import Any, Dict, List, Optional
import csv
import json
import math
import os
import sqlite3


@dataclass(frozen=True)
class ResearchReportConfig:
    experiment_id: str = "defender"
    conditions: str = "not specified"
    output_dir: str = "instrumentation_output/research_report"
    source_table: str = "telemetry"
    expected_metrics: tuple = ()


@dataclass(frozen=True)
class MetricSummary:
    metric_name: str
    category: str
    unit: str
    status: str
    observations: int
    mean: Optional[float]
    stddev: Optional[float]
    median: Optional[float]
    p50: Optional[float]
    p90: Optional[float]
    p95: Optional[float]
    p99: Optional[float]
    ci95_lower: Optional[float]
    ci95_upper: Optional[float]

    def to_row(self) -> Dict[str, Any]:
        return {
            "metric_name": self.metric_name,
            "category": self.category,
            "unit": self.unit,
            "status": self.status,
            "observations": self.observations,
            "mean": self.mean,
            "stddev": self.stddev,
            "median": self.median,
            "p50": self.p50,
            "p90": self.p90,
            "p95": self.p95,
            "p99": self.p99,
            "ci95_lower": self.ci95_lower,
            "ci95_upper": self.ci95_upper,
        }


@dataclass(frozen=True)
class ResearchReport:
    config: ResearchReportConfig
    metrics: List[MetricSummary]
    metadata: Dict[str, Any]


class ResearchReportGenerator:
    def __init__(self, config: ResearchReportConfig) -> None:
        self.config = config

    def generate(
        self,
        records: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ResearchReport:
        metrics = _summarize_records(
            records,
            self.config.expected_metrics,
        )
        report = ResearchReport(
            config=self.config,
            metrics=metrics,
            metadata=metadata or {},
        )
        self._export(report)
        return report

    def generate_from_csv(
        self,
        path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ResearchReport:
        records = _read_csv(path)
        return self.generate(records, metadata)

    def generate_from_sqlite(
        self,
        path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ResearchReport:
        records = _read_sqlite(path, self.config.source_table)
        return self.generate(records, metadata)

    def generate_from_paths(
        self,
        csv_path: Optional[str] = None,
        sqlite_path: Optional[str] = None,
        metadata_path: Optional[str] = None,
    ) -> ResearchReport:
        records = []
        if csv_path:
            records.extend(_read_csv(csv_path))
        if sqlite_path:
            records.extend(
                _read_sqlite(sqlite_path, self.config.source_table)
            )
        metadata = {}
        if metadata_path:
            with open(metadata_path, "r", encoding="utf-8") as handle:
                metadata = json.load(handle)
        return self.generate(records, metadata)

    def _export(self, report: ResearchReport) -> None:
        os.makedirs(self.config.output_dir, exist_ok=True)
        graphs_dir = os.path.join(self.config.output_dir, "graphs")
        os.makedirs(graphs_dir, exist_ok=True)

        rows = [metric.to_row() for metric in report.metrics]
        _write_csv(
            os.path.join(self.config.output_dir, "research_summary.csv"),
            [
                "metric_name",
                "category",
                "unit",
                "status",
                "observations",
                "mean",
                "stddev",
                "median",
                "p50",
                "p90",
                "p95",
                "p99",
                "ci95_lower",
                "ci95_upper",
            ],
            rows,
        )
        _write_csv(
            os.path.join(self.config.output_dir, "research_metrics.csv"),
            [
                "metric_name",
                "category",
                "unit",
                "status",
                "observations",
                "mean",
                "stddev",
                "median",
                "p50",
                "p90",
                "p95",
                "p99",
                "ci95_lower",
                "ci95_upper",
            ],
            rows,
        )
        metadata_rows = [
            [key, value]
            for key, value in sorted(report.metadata.items())
        ]
        _write_csv(
            os.path.join(
                self.config.output_dir,
                "experiment_metadata.csv",
            ),
            ["key", "value"],
            metadata_rows,
        )
        self._write_sqlite(report)
        self._write_graphs(report, graphs_dir)

    def _write_sqlite(self, report: ResearchReport) -> None:
        path = os.path.join(
            self.config.output_dir,
            "research_report.sqlite",
        )
        connection = sqlite3.connect(path)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_metrics (
                metric_name TEXT,
                category TEXT,
                unit TEXT,
                status TEXT,
                observations INTEGER,
                mean REAL,
                stddev REAL,
                median REAL,
                p50 REAL,
                p90 REAL,
                p95 REAL,
                p99 REAL,
                ci95_lower REAL,
                ci95_upper REAL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS experiment_metadata (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        connection.execute("DELETE FROM research_metrics")
        connection.execute("DELETE FROM experiment_metadata")
        connection.executemany(
            """
            INSERT INTO research_metrics (
                metric_name, category, unit, status, observations,
                mean, stddev, median, p50, p90, p95, p99,
                ci95_lower, ci95_upper
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                tuple(metric.to_row()[key] for key in [
                    "metric_name",
                    "category",
                    "unit",
                    "status",
                    "observations",
                    "mean",
                    "stddev",
                    "median",
                    "p50",
                    "p90",
                    "p95",
                    "p99",
                    "ci95_lower",
                    "ci95_upper",
                ])
                for metric in report.metrics
            ],
        )
        connection.executemany(
            "INSERT INTO experiment_metadata (key, value) VALUES (?, ?)",
            [
                (key, json.dumps(value, sort_keys=True))
                for key, value in report.metadata.items()
            ],
        )
        connection.commit()
        connection.close()

    def _write_graphs(
        self,
        report: ResearchReport,
        graphs_dir: str,
    ) -> None:
        graph_specs = [
            ("performance_latency_distribution", ("latency",)),
            ("performance_percentiles", ("p50", "p90", "p95", "p99")),
            ("throughput_vs_time", ("throughput",)),
            ("fps_stability", ("fps",)),
            ("processing_stage_breakdown", ("stage", "mean_latency_ms")),
            ("resource_cpu", ("cpu",)),
            ("resource_ram", ("memory", "ram")),
            ("resource_temperature", ("temperature", "thermal")),
            ("resource_power", ("power",)),
            ("network_throughput", ("network", "throughput")),
            ("transaction_latency", ("transaction", "request_response")),
            ("connection_reliability", ("connection", "reconnection")),
            ("accuracy_precision_recall", ("precision", "recall")),
            ("accuracy_per_class_ap", ("ap50", "ap")),
            ("accuracy_map_comparison", ("map",)),
            ("confusion_matrix", ("confusion",)),
            ("iou_distribution", ("iou",)),
            ("reliability_uptime", ("availability", "uptime")),
            ("failure_frequency", ("failure_frequency", "failures")),
            ("recovery_duration", ("recovery", "mttr")),
            ("robustness_conditions", ("condition",)),
            ("performance_vs_camera_distance", ("camera_distance",)),
            ("performance_vs_object_size", ("object_size",)),
        ]
        for filename, keywords in graph_specs:
            matching = [
                metric
                for metric in report.metrics
                if any(
                    keyword in metric.metric_name.lower()
                    for keyword in keywords
                )
            ]
            _write_graph(
                os.path.join(graphs_dir, "%s.svg" % filename),
                filename.replace("_", " "),
                matching,
                self.config.experiment_id,
                self.config.conditions,
            )


def _summarize_records(
    records: List[Dict[str, Any]],
    expected_metrics: tuple,
) -> List[MetricSummary]:
    grouped = {}
    statuses = {}
    units = {}
    for record in records:
        metric_name = str(record.get("metric_name", ""))
        if not metric_name:
            continue
        try:
            value = float(record.get("metric_value"))
        except (TypeError, ValueError):
            continue
        grouped.setdefault(metric_name, []).append(value)
        status = str(record.get("status", "measured")).lower()
        if status == "estimated":
            statuses[metric_name] = "estimated"
        elif metric_name not in statuses:
            statuses[metric_name] = "measured"
        units.setdefault(
            metric_name,
            str(record.get("metric_unit", "unavailable")),
        )

    metric_names = sorted(set(grouped) | set(expected_metrics))
    summaries = []
    for metric_name in metric_names:
        values = grouped.get(metric_name, [])
        if not values:
            summaries.append(
                MetricSummary(
                    metric_name=metric_name,
                    category=_category(metric_name),
                    unit="unavailable",
                    status="unavailable",
                    observations=0,
                    mean=None,
                    stddev=None,
                    median=None,
                    p50=None,
                    p90=None,
                    p95=None,
                    p99=None,
                    ci95_lower=None,
                    ci95_upper=None,
                )
            )
            continue
        stats = _statistics(values)
        summaries.append(
            MetricSummary(
                metric_name=metric_name,
                category=_category(metric_name),
                unit=units.get(metric_name, "unavailable"),
                status=statuses.get(metric_name, "measured"),
                observations=len(values),
                mean=stats["mean"],
                stddev=stats["stddev"],
                median=stats["median"],
                p50=stats["p50"],
                p90=stats["p90"],
                p95=stats["p95"],
                p99=stats["p99"],
                ci95_lower=stats["ci95_lower"],
                ci95_upper=stats["ci95_upper"],
            )
        )
    return summaries


def _statistics(values: List[float]) -> Dict[str, Optional[float]]:
    if not values:
        return {
            "mean": None,
            "stddev": None,
            "median": None,
            "p50": None,
            "p90": None,
            "p95": None,
            "p99": None,
            "ci95_lower": None,
            "ci95_upper": None,
        }
    ordered = sorted(values)
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    stddev = math.sqrt(variance)
    p50 = _percentile(ordered, 0.50)
    p90 = _percentile(ordered, 0.90)
    p95 = _percentile(ordered, 0.95)
    p99 = _percentile(ordered, 0.99)
    ci_margin = (
        1.96 * stddev / math.sqrt(len(values))
        if len(values) > 0
        else 0
    )
    return {
        "mean": mean,
        "stddev": stddev,
        "median": p50,
        "p50": p50,
        "p90": p90,
        "p95": p95,
        "p99": p99,
        "ci95_lower": mean - ci_margin,
        "ci95_upper": mean + ci_margin,
    }


def _percentile(values: List[float], q: float) -> float:
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return values[lower]
    fraction = position - lower
    return values[lower] + (values[upper] - values[lower]) * fraction


def _category(metric_name: str) -> str:
    name = metric_name.lower()
    if any(
        token in name
        for token in ("precision", "recall", "map", "ap50", "iou", "confusion")
    ):
        return "accuracy"
    if any(
        token in name
        for token in ("cpu", "memory", "ram", "temperature", "thermal", "power")
    ):
        return "resource"
    if any(
        token in name
        for token in ("network", "transaction", "connection", "retransmission")
    ):
        return "network"
    if any(
        token in name
        for token in ("availability", "failure", "recovery", "mtbf", "mttr")
    ):
        return "reliability"
    if "condition" in name:
        return "robustness"
    return "performance"


def _read_csv(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _read_sqlite(path: str, table: str) -> List[Dict[str, Any]]:
    connection = sqlite3.connect(path)
    cursor = connection.execute("SELECT * FROM %s" % table)
    columns = [description[0] for description in cursor.description]
    rows = [
        dict(zip(columns, values))
        for values in cursor.fetchall()
    ]
    connection.close()
    return rows


def _write_csv(
    path: str,
    header: List[str],
    rows: List[Dict[str, Any]],
) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        if rows and isinstance(rows[0], dict):
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        else:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)


def _write_graph(
    path: str,
    title: str,
    metrics: List[MetricSummary],
    experiment_id: str,
    conditions: str,
) -> None:
    width = 900
    height = 520
    left = 90
    top = 60
    plot_width = width - left - 30
    plot_height = height - top - 100
    units = sorted({metric.unit for metric in metrics}) if metrics else ["unavailable"]
    metric_names = ", ".join(
        metric.metric_name for metric in metrics
    ) if metrics else "Unavailable"
    status = (
        ", ".join(sorted({metric.status for metric in metrics}))
        if metrics
        else "unavailable"
    )
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">%s</text>"
        % (width // 2, escape(title)),
        "<text x=\"%d\" y=\"%d\" font-size=\"12\">Metric: %s</text>"
        % (left, top - 20, escape(metric_names)),
        "<text x=\"%d\" y=\"%d\" font-size=\"12\">Units: %s</text>"
        % (left, top - 5, escape(", ".join(units))),
        "<text x=\"%d\" y=\"%d\" font-size=\"12\">Experiment: %s</text>"
        % (left, height - 45, escape(experiment_id)),
        "<text x=\"%d\" y=\"%d\" font-size=\"12\">Conditions: %s</text>"
        % (left, height - 25, escape(conditions)),
        "<text x=\"%d\" y=\"%d\" font-size=\"12\">Status: %s</text>"
        % (left + 400, height - 25, escape(status)),
    ]
    if metrics:
        values = [
            metric.mean
            for metric in metrics
            if metric.mean is not None
        ]
        if values:
            maximum = max(values)
            minimum = min(values)
            value_range = maximum - minimum if maximum > minimum else 1
            bar_width = plot_width / len(values)
            for index, value in enumerate(values):
                normalized = (value - minimum) / value_range
                bar_height = normalized * plot_height
                x = left + index * bar_width
                y = top + plot_height - bar_height
                parts.append(
                    "<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" "
                    "height=\"%.2f\" fill=\"#1976D2\"/>"
                    % (x, y, bar_width - 2, bar_height)
                )
        else:
            parts.append(
                "<text x=\"%d\" y=\"%d\" font-size=\"16\" "
                "text-anchor=\"middle\">Unavailable</text>"
                % (width // 2, top + plot_height // 2)
            )
    else:
        parts.append(
            "<text x=\"%d\" y=\"%d\" font-size=\"16\" "
            "text-anchor=\"middle\">Unavailable</text>"
            % (width // 2, top + plot_height // 2)
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))
