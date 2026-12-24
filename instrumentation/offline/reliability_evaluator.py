"""Offline reliability and endurance evaluator."""

from dataclasses import dataclass
from html import escape
from typing import Any, Dict, List, Optional, Tuple
import csv
import math
import os


@dataclass(frozen=True)
class ReliabilityEvent:
    timestamp: float
    event_type: str
    session_id: str
    recovery_for: Optional[str] = None


@dataclass(frozen=True)
class ReliabilitySample:
    timestamp: float
    session_id: str
    memory_bytes: Optional[float] = None
    cpu_percent: Optional[float] = None
    temperature_celsius: Optional[float] = None
    fps: Optional[float] = None


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    start_timestamp: float
    end_timestamp: float
    events: List[ReliabilityEvent]
    samples: List[ReliabilitySample]


@dataclass(frozen=True)
class ReliabilityConfig:
    endurance_duration_seconds: Optional[float] = None
    summary_interval_seconds: float = 60.0
    fault_injection_enabled: bool = False

    def __post_init__(self) -> None:
        if (
            self.endurance_duration_seconds is not None
            and self.endurance_duration_seconds <= 0
        ):
            raise ValueError("endurance_duration_seconds must be positive")
        if self.summary_interval_seconds <= 0:
            raise ValueError("summary_interval_seconds must be positive")
        if self.fault_injection_enabled:
            raise ValueError(
                "fault injection is not supported by this offline evaluator"
            )


@dataclass(frozen=True)
class SessionMetrics:
    session_id: str
    start_timestamp: float
    end_timestamp: float
    operating_duration_seconds: float
    successful_transactions: int
    failed_transactions: int
    camera_failures: int
    network_disconnections: int
    reconnection_events: int
    engine_crashes: int
    backend_failures: int
    telemetry_failures: int
    operational_availability: float
    successful_transaction_ratio: float
    failure_frequency_per_hour: float
    mtbf_seconds: Optional[float]
    mttr_seconds: Optional[float]
    memory_growth_rate_bytes_per_second: Optional[float]
    memory_start_bytes: Optional[float]
    memory_end_bytes: Optional[float]
    cpu_mean_percent: Optional[float]
    cpu_min_percent: Optional[float]
    cpu_max_percent: Optional[float]
    cpu_stddev_percent: Optional[float]
    temperature_mean_celsius: Optional[float]
    temperature_min_celsius: Optional[float]
    temperature_max_celsius: Optional[float]
    fps_mean: Optional[float]
    fps_min: Optional[float]
    fps_max: Optional[float]
    fps_stddev: Optional[float]
    fps_stability_ratio: Optional[float]


@dataclass(frozen=True)
class PeriodicSummary:
    session_id: str
    start_timestamp: float
    end_timestamp: float
    successful_transactions: int
    failed_transactions: int
    operational_availability: float
    mean_cpu_percent: Optional[float]
    mean_memory_bytes: Optional[float]
    mean_temperature_celsius: Optional[float]
    mean_fps: Optional[float]


@dataclass(frozen=True)
class AggregateMetrics:
    session_count: int
    total_operating_duration_seconds: float
    successful_transactions: int
    failed_transactions: int
    operational_availability: float
    successful_transaction_ratio: float
    failure_frequency_per_hour: float
    mtbf_seconds: Optional[float]
    mttr_seconds: Optional[float]
    mean_memory_growth_rate_bytes_per_second: Optional[float]
    mean_cpu_percent: Optional[float]
    mean_temperature_celsius: Optional[float]
    mean_fps: Optional[float]
    fps_stability_ratio: Optional[float]


@dataclass(frozen=True)
class ReliabilityReport:
    config: ReliabilityConfig
    sessions: List[SessionRecord]
    session_metrics: List[SessionMetrics]
    periodic_summaries: List[PeriodicSummary]
    aggregate: AggregateMetrics

    def export(self, output_dir: str) -> None:
        os.makedirs(output_dir, exist_ok=True)
        graphs_dir = os.path.join(output_dir, "graphs")
        os.makedirs(graphs_dir, exist_ok=True)

        _write_csv(
            os.path.join(output_dir, "session_metrics.csv"),
            [
                "session_id",
                "start_timestamp",
                "end_timestamp",
                "operating_duration_seconds",
                "successful_transactions",
                "failed_transactions",
                "camera_failures",
                "network_disconnections",
                "reconnection_events",
                "engine_crashes",
                "backend_failures",
                "telemetry_failures",
                "operational_availability",
                "successful_transaction_ratio",
                "failure_frequency_per_hour",
                "mtbf_seconds",
                "mttr_seconds",
                "memory_growth_rate_bytes_per_second",
                "memory_start_bytes",
                "memory_end_bytes",
                "cpu_mean_percent",
                "cpu_min_percent",
                "cpu_max_percent",
                "cpu_stddev_percent",
                "temperature_mean_celsius",
                "temperature_min_celsius",
                "temperature_max_celsius",
                "fps_mean",
                "fps_min",
                "fps_max",
                "fps_stddev",
                "fps_stability_ratio",
            ],
            [
                [
                    metrics.session_id,
                    metrics.start_timestamp,
                    metrics.end_timestamp,
                    metrics.operating_duration_seconds,
                    metrics.successful_transactions,
                    metrics.failed_transactions,
                    metrics.camera_failures,
                    metrics.network_disconnections,
                    metrics.reconnection_events,
                    metrics.engine_crashes,
                    metrics.backend_failures,
                    metrics.telemetry_failures,
                    metrics.operational_availability,
                    metrics.successful_transaction_ratio,
                    metrics.failure_frequency_per_hour,
                    metrics.mtbf_seconds,
                    metrics.mttr_seconds,
                    metrics.memory_growth_rate_bytes_per_second,
                    metrics.memory_start_bytes,
                    metrics.memory_end_bytes,
                    metrics.cpu_mean_percent,
                    metrics.cpu_min_percent,
                    metrics.cpu_max_percent,
                    metrics.cpu_stddev_percent,
                    metrics.temperature_mean_celsius,
                    metrics.temperature_min_celsius,
                    metrics.temperature_max_celsius,
                    metrics.fps_mean,
                    metrics.fps_min,
                    metrics.fps_max,
                    metrics.fps_stddev,
                    metrics.fps_stability_ratio,
                ]
                for metrics in self.session_metrics
            ],
        )

        _write_csv(
            os.path.join(output_dir, "periodic_summaries.csv"),
            [
                "session_id",
                "start_timestamp",
                "end_timestamp",
                "successful_transactions",
                "failed_transactions",
                "operational_availability",
                "mean_cpu_percent",
                "mean_memory_bytes",
                "mean_temperature_celsius",
                "mean_fps",
            ],
            [
                [
                    summary.session_id,
                    summary.start_timestamp,
                    summary.end_timestamp,
                    summary.successful_transactions,
                    summary.failed_transactions,
                    summary.operational_availability,
                    summary.mean_cpu_percent,
                    summary.mean_memory_bytes,
                    summary.mean_temperature_celsius,
                    summary.mean_fps,
                ]
                for summary in self.periodic_summaries
            ],
        )

        event_rows = []
        sample_rows = []
        for session in self.sessions:
            for event in session.events:
                event_rows.append(
                    [
                        event.session_id,
                        event.timestamp,
                        event.event_type,
                        event.recovery_for,
                    ]
                )
            for sample in session.samples:
                sample_rows.append(
                    [
                        sample.session_id,
                        sample.timestamp,
                        sample.memory_bytes,
                        sample.cpu_percent,
                        sample.temperature_celsius,
                        sample.fps,
                    ]
                )
        _write_csv(
            os.path.join(output_dir, "events.csv"),
            [
                "session_id",
                "timestamp",
                "event_type",
                "recovery_for",
            ],
            event_rows,
        )
        _write_csv(
            os.path.join(output_dir, "resource_samples.csv"),
            [
                "session_id",
                "timestamp",
                "memory_bytes",
                "cpu_percent",
                "temperature_celsius",
                "fps",
            ],
            sample_rows,
        )

        _write_svg_line(
            os.path.join(graphs_dir, "availability.svg"),
            "Operational availability",
            [
                (
                    metrics.session_id,
                    [(metrics.start_timestamp, metrics.operational_availability)]
                )
                for metrics in self.session_metrics
            ],
        )
        _write_svg_line(
            os.path.join(graphs_dir, "fps_stability.svg"),
            "FPS stability",
            [
                (
                    metrics.session_id,
                    [
                        (metrics.start_timestamp, metrics.fps_mean or 0),
                        (metrics.end_timestamp, metrics.fps_mean or 0),
                    ],
                )
                for metrics in self.session_metrics
            ],
        )
        _write_svg_line(
            os.path.join(graphs_dir, "memory_growth.svg"),
            "Memory growth",
            [
                (
                    metrics.session_id,
                    [
                        (metrics.start_timestamp, metrics.memory_start_bytes or 0),
                        (metrics.end_timestamp, metrics.memory_end_bytes or 0),
                    ],
                )
                for metrics in self.session_metrics
            ],
        )
        _write_svg_line(
            os.path.join(graphs_dir, "cpu_temperature.svg"),
            "CPU and temperature",
            [
                (
                    metrics.session_id,
                    [
                        (metrics.start_timestamp, metrics.cpu_mean_percent or 0),
                        (metrics.end_timestamp, metrics.cpu_mean_percent or 0),
                    ],
                )
                for metrics in self.session_metrics
            ],
        )


class ReliabilityEvaluator:
    def __init__(self, config: ReliabilityConfig) -> None:
        self.config = config

    def evaluate(
        self,
        sessions: List[SessionRecord],
    ) -> ReliabilityReport:
        session_metrics = [
            self._evaluate_session(session)
            for session in sessions
        ]
        periodic_summaries = []
        for session in sessions:
            periodic_summaries.extend(
                self._periodic_summaries(session)
            )
        aggregate = self._aggregate(session_metrics)
        return ReliabilityReport(
            config=self.config,
            sessions=sessions,
            session_metrics=session_metrics,
            periodic_summaries=periodic_summaries,
            aggregate=aggregate,
        )

    def _evaluate_session(
        self,
        session: SessionRecord,
    ) -> SessionMetrics:
        end_timestamp = session.end_timestamp
        if self.config.endurance_duration_seconds is not None:
            end_timestamp = min(
                end_timestamp,
                session.start_timestamp
                + self.config.endurance_duration_seconds,
            )
        duration = max(end_timestamp - session.start_timestamp, 0)
        events = sorted(
            (
                event
                for event in session.events
                if event.timestamp <= end_timestamp
            ),
            key=lambda event: event.timestamp,
        )
        samples = sorted(
            (
                sample
                for sample in session.samples
                if sample.timestamp <= end_timestamp
            ),
            key=lambda sample: sample.timestamp,
        )

        successful = sum(
            event.event_type == "inference_success"
            for event in events
        )
        failed = sum(
            event.event_type == "inference_failure"
            for event in events
        )
        camera_failures = sum(
            event.event_type == "camera_failure"
            for event in events
        )
        network_disconnections = sum(
            event.event_type == "network_disconnection"
            for event in events
        )
        reconnections = sum(
            event.event_type == "reconnection"
            for event in events
        )
        engine_crashes = sum(
            event.event_type == "engine_crash"
            for event in events
        )
        backend_failures = sum(
            event.event_type == "backend_failure"
            for event in events
        )
        telemetry_failures = sum(
            event.event_type == "telemetry_failure"
            for event in events
        )
        failure_events = [
            event
            for event in events
            if event.event_type in {
                "inference_failure",
                "camera_failure",
                "network_disconnection",
                "engine_crash",
                "backend_failure",
                "telemetry_failure",
            }
        ]
        recovery_durations = self._recovery_durations(
            failure_events,
            events,
            end_timestamp,
        )
        downtime = self._merged_downtime(
            failure_events,
            events,
            end_timestamp,
        )
        availability = (
            max(duration - downtime, 0) / duration
            if duration > 0
            else 0.0
        )
        transaction_total = successful + failed
        success_ratio = (
            successful / transaction_total
            if transaction_total > 0
            else 0.0
        )
        failure_frequency = (
            len(failure_events) / duration * 3600
            if duration > 0
            else 0.0
        )
        mtbf = (
            duration / len(failure_events)
            if failure_events
            else None
        )
        mttr = (
            sum(recovery_durations) / len(recovery_durations)
            if recovery_durations
            else None
        )

        memory_values = [
            sample.memory_bytes
            for sample in samples
            if sample.memory_bytes is not None
        ]
        memory_times = [
            sample.timestamp
            for sample in samples
            if sample.memory_bytes is not None
        ]
        memory_growth = _linear_slope(
            memory_times,
            memory_values,
        )
        cpu_values = [
            sample.cpu_percent
            for sample in samples
            if sample.cpu_percent is not None
        ]
        temperature_values = [
            sample.temperature_celsius
            for sample in samples
            if sample.temperature_celsius is not None
        ]
        fps_values = [
            sample.fps
            for sample in samples
            if sample.fps is not None
        ]
        cpu_stats = _statistics(cpu_values)
        temperature_stats = _statistics(temperature_values)
        fps_stats = _statistics(fps_values)
        fps_stability = (
            fps_stats[0] / fps_stats[3]
            if fps_stats[3] > 0
            else None
        )

        return SessionMetrics(
            session_id=session.session_id,
            start_timestamp=session.start_timestamp,
            end_timestamp=end_timestamp,
            operating_duration_seconds=duration,
            successful_transactions=successful,
            failed_transactions=failed,
            camera_failures=camera_failures,
            network_disconnections=network_disconnections,
            reconnection_events=reconnections,
            engine_crashes=engine_crashes,
            backend_failures=backend_failures,
            telemetry_failures=telemetry_failures,
            operational_availability=availability,
            successful_transaction_ratio=success_ratio,
            failure_frequency_per_hour=failure_frequency,
            mtbf_seconds=mtbf,
            mttr_seconds=mttr,
            memory_growth_rate_bytes_per_second=memory_growth,
            memory_start_bytes=memory_values[0] if memory_values else None,
            memory_end_bytes=memory_values[-1] if memory_values else None,
            cpu_mean_percent=cpu_stats[0],
            cpu_min_percent=cpu_stats[1],
            cpu_max_percent=cpu_stats[2],
            cpu_stddev_percent=cpu_stats[3],
            temperature_mean_celsius=temperature_stats[0],
            temperature_min_celsius=temperature_stats[1],
            temperature_max_celsius=temperature_stats[2],
            fps_mean=fps_stats[0],
            fps_min=fps_stats[1],
            fps_max=fps_stats[2],
            fps_stddev=fps_stats[3],
            fps_stability_ratio=fps_stability,
        )

    def _recovery_durations(
        self,
        failure_events: List[ReliabilityEvent],
        events: List[ReliabilityEvent],
        end_timestamp: float,
    ) -> List[float]:
        recovery_events = [
            event
            for event in events
            if event.event_type == "recovery"
        ]
        durations = []
        for failure in failure_events:
            candidates = [
                recovery
                for recovery in recovery_events
                if recovery.timestamp >= failure.timestamp
                and (
                    recovery.recovery_for is None
                    or recovery.recovery_for == failure.event_type
                )
            ]
            if candidates:
                durations.append(
                    candidates[0].timestamp - failure.timestamp
                )
        return durations

    def _merged_downtime(
        self,
        failure_events: List[ReliabilityEvent],
        events: List[ReliabilityEvent],
        end_timestamp: float,
    ) -> float:
        recovery_events = [
            event
            for event in events
            if event.event_type == "recovery"
        ]
        intervals = []
        for failure in failure_events:
            recovery = next(
                (
                    event
                    for event in recovery_events
                    if event.timestamp >= failure.timestamp
                    and (
                        event.recovery_for is None
                        or event.recovery_for == failure.event_type
                    )
                ),
                None,
            )
            recovery_timestamp = (
                recovery.timestamp if recovery is not None else end_timestamp
            )
            intervals.append(
                (failure.timestamp, max(recovery_timestamp, failure.timestamp))
            )
        if not intervals:
            return 0.0
        intervals.sort()
        merged = []
        for start, end in intervals:
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)
        return sum(end - start for start, end in merged)

    def _periodic_summaries(
        self,
        session: SessionRecord,
    ) -> List[PeriodicSummary]:
        end_timestamp = session.end_timestamp
        if self.config.endurance_duration_seconds is not None:
            end_timestamp = min(
                end_timestamp,
                session.start_timestamp
                + self.config.endurance_duration_seconds,
            )
        summaries = []
        cursor = session.start_timestamp
        while cursor < end_timestamp:
            interval_end = min(
                cursor + self.config.summary_interval_seconds,
                end_timestamp,
            )
            events = [
                event
                for event in session.events
                if cursor <= event.timestamp < interval_end
            ]
            samples = [
                sample
                for sample in session.samples
                if cursor <= sample.timestamp < interval_end
            ]
            successful = sum(
                event.event_type == "inference_success"
                for event in events
            )
            failed = sum(
                event.event_type == "inference_failure"
                for event in events
            )
            failure_events = [
                event
                for event in events
                if event.event_type in {
                    "inference_failure",
                    "camera_failure",
                    "network_disconnection",
                    "engine_crash",
                    "backend_failure",
                    "telemetry_failure",
                }
            ]
            downtime = self._merged_downtime(
                failure_events,
                events,
                interval_end,
            )
            interval_duration = interval_end - cursor
            availability = (
                max(interval_duration - downtime, 0) / interval_duration
                if interval_duration > 0
                else 0.0
            )
            cpu = _values(samples, "cpu_percent")
            memory = _values(samples, "memory_bytes")
            temperature = _values(samples, "temperature_celsius")
            fps = _values(samples, "fps")
            summaries.append(
                PeriodicSummary(
                    session_id=session.session_id,
                    start_timestamp=cursor,
                    end_timestamp=interval_end,
                    successful_transactions=successful,
                    failed_transactions=failed,
                    operational_availability=availability,
                    mean_cpu_percent=_mean(cpu),
                    mean_memory_bytes=_mean(memory),
                    mean_temperature_celsius=_mean(temperature),
                    mean_fps=_mean(fps),
                )
            )
            cursor = interval_end
        return summaries

    def _aggregate(
        self,
        session_metrics: List[SessionMetrics],
    ) -> AggregateMetrics:
        total_duration = sum(
            metrics.operating_duration_seconds
            for metrics in session_metrics
        )
        successes = sum(
            metrics.successful_transactions
            for metrics in session_metrics
        )
        failures = sum(
            metrics.failed_transactions
            for metrics in session_metrics
        )
        failure_count = sum(
            metrics.camera_failures
            + metrics.network_disconnections
            + metrics.engine_crashes
            + metrics.backend_failures
            + metrics.telemetry_failures
            + metrics.failed_transactions
            for metrics in session_metrics
        )
        availability = (
            sum(
                metrics.operational_availability
                * metrics.operating_duration_seconds
                for metrics in session_metrics
            )
            / total_duration
            if total_duration > 0
            else 0.0
        )
        success_ratio = (
            successes / (successes + failures)
            if successes + failures > 0
            else 0.0
        )
        failure_frequency = (
            failure_count / total_duration * 3600
            if total_duration > 0
            else 0.0
        )
        mtbf = (
            total_duration / failure_count
            if failure_count > 0
            else None
        )
        mttr_values = [
            metrics.mttr_seconds
            for metrics in session_metrics
            if metrics.mttr_seconds is not None
        ]
        mttr = (
            sum(mttr_values) / len(mttr_values)
            if mttr_values
            else None
        )
        growth_values = [
            metrics.memory_growth_rate_bytes_per_second
            for metrics in session_metrics
            if metrics.memory_growth_rate_bytes_per_second is not None
        ]
        cpu_values = [
            metrics.cpu_mean_percent
            for metrics in session_metrics
            if metrics.cpu_mean_percent is not None
        ]
        temperature_values = [
            metrics.temperature_mean_celsius
            for metrics in session_metrics
            if metrics.temperature_mean_celsius is not None
        ]
        fps_values = [
            metrics.fps_mean
            for metrics in session_metrics
            if metrics.fps_mean is not None
        ]
        fps_stddev_values = [
            metrics.fps_stddev
            for metrics in session_metrics
            if metrics.fps_stddev is not None
        ]
        mean_fps = _mean(fps_values)
        fps_stability = (
            mean_fps / _mean(fps_stddev_values)
            if mean_fps is not None
            and _mean(fps_stddev_values) not in (None, 0)
            else None
        )
        return AggregateMetrics(
            session_count=len(session_metrics),
            total_operating_duration_seconds=total_duration,
            successful_transactions=successes,
            failed_transactions=failures,
            operational_availability=availability,
            successful_transaction_ratio=success_ratio,
            failure_frequency_per_hour=failure_frequency,
            mtbf_seconds=mtbf,
            mttr_seconds=mttr,
            mean_memory_growth_rate_bytes_per_second=_mean(growth_values),
            mean_cpu_percent=_mean(cpu_values),
            mean_temperature_celsius=_mean(temperature_values),
            mean_fps=mean_fps,
            fps_stability_ratio=fps_stability,
        )


def _values(samples: List[ReliabilitySample], field_name: str) -> List[float]:
    values = []
    for sample in samples:
        value = getattr(sample, field_name)
        if value is not None:
            values.append(float(value))
    return values


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _statistics(values: List[float]) -> Tuple[
    Optional[float],
    Optional[float],
    Optional[float],
    Optional[float],
]:
    if not values:
        return None, None, None, None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return mean, min(values), max(values), math.sqrt(variance)


def _linear_slope(
    timestamps: List[float],
    values: List[float],
) -> Optional[float]:
    if len(timestamps) < 2 or len(timestamps) != len(values):
        return None
    x_mean = sum(timestamps) / len(timestamps)
    y_mean = sum(values) / len(values)
    denominator = sum((x - x_mean) ** 2 for x in timestamps)
    if denominator == 0:
        return None
    numerator = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(timestamps, values)
    )
    return numerator / denominator


def _write_csv(
    path: str,
    header: List[str],
    rows: List[List[Any]],
) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _write_svg_line(
    path: str,
    title: str,
    series: List[Tuple[str, List[Tuple[float, float]]]],
) -> None:
    width = 800
    height = 500
    left = 70
    top = 50
    plot_width = width - left - 30
    plot_height = height - top - 60
    colors = ["#1976D2", "#D32F2F", "#388E3C", "#F57C00"]
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">%s</text>"
        % (width // 2, escape(title)),
    ]
    all_points = [point for _, points in series for point in points]
    if all_points:
        x_min = min(point[0] for point in all_points)
        x_max = max(point[0] for point in all_points)
        y_min = min(point[1] for point in all_points)
        y_max = max(point[1] for point in all_points)
        x_range = x_max - x_min if x_max > x_min else 1
        y_range = y_max - y_min if y_max > y_min else 1
        for index, (label, points) in enumerate(series):
            coordinates = []
            for x, y in points:
                px = left + (x - x_min) / x_range * plot_width
                py = top + plot_height - (
                    (y - y_min) / y_range * plot_height
                )
                coordinates.append("%.2f,%.2f" % (px, py))
            parts.append(
                "<polyline points=\"%s\" fill=\"none\" "
                "stroke=\"%s\" stroke-width=\"2\"/>"
                % (
                    " ".join(coordinates),
                    colors[index % len(colors)],
                )
            )
            parts.append(
                "<text x=\"%d\" y=\"%d\" font-size=\"12\" "
                "fill=\"%s\">%s</text>"
                % (
                    left + 10,
                    top + 20 + index * 18,
                    colors[index % len(colors)],
                    escape(label),
                )
            )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def load_reliability_events_csv(path: str) -> List[ReliabilityEvent]:
    events = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            events.append(
                ReliabilityEvent(
                    timestamp=float(row["timestamp"]),
                    event_type=row["event_type"],
                    session_id=row["session_id"],
                    recovery_for=row.get("recovery_for") or None,
                )
            )
    return events


def load_reliability_samples_csv(path: str) -> List[ReliabilitySample]:
    samples = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            samples.append(
                ReliabilitySample(
                    timestamp=float(row["timestamp"]),
                    session_id=row["session_id"],
                    memory_bytes=_optional_float(row.get("memory_bytes")),
                    cpu_percent=_optional_float(row.get("cpu_percent")),
                    temperature_celsius=_optional_float(
                        row.get("temperature_celsius")
                    ),
                    fps=_optional_float(row.get("fps")),
                )
            )
    return samples


def build_session_records(
    session_specs: List[Tuple[str, float, float]],
    events: List[ReliabilityEvent],
    samples: List[ReliabilitySample],
) -> List[SessionRecord]:
    sessions = []
    for session_id, start_timestamp, end_timestamp in session_specs:
        sessions.append(
            SessionRecord(
                session_id=session_id,
                start_timestamp=start_timestamp,
                end_timestamp=end_timestamp,
                events=[
                    event
                    for event in events
                    if event.session_id == session_id
                ],
                samples=[
                    sample
                    for sample in samples
                    if sample.session_id == session_id
                ],
            )
        )
    return sessions


def _optional_float(value: Optional[str]) -> Optional[float]:
    if value in (None, ""):
        return None
    return float(value)
