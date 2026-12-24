"""Standalone FPS, throughput, and frame-flow analyzer."""

from collections import deque
from dataclasses import dataclass, replace
from typing import Any, Dict, Optional
import csv
import os
import sqlite3
import threading
import time

from instrumentation.config import TelemetryConfig
from instrumentation.telemetry import TelemetryCollector


def _parse_bool(value: str, default: bool) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    return default


@dataclass(frozen=True)
class FrameFlowAnalyzerConfig:
    enabled: bool = False
    interval_seconds: float = 1.0
    source_path: str = "instrumentation_output/telemetry.csv"
    source_format: str = "csv"
    source_table: str = "telemetry"
    max_frame_ids: int = 100000
    experiment_id: str = "defender"
    session_id: str = ""
    component: str = "frame-flow-analyzer"
    measurement_source: str = "telemetry_source"

    def __post_init__(self) -> None:
        if self.interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        if self.max_frame_ids < 1:
            raise ValueError("max_frame_ids must be at least 1")
        if self.source_format not in ("csv", "sqlite"):
            raise ValueError("source_format must be csv or sqlite")

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "FrameFlowAnalyzerConfig":
        env_enabled = _parse_bool(
            os.getenv("DEFENDER_FRAME_FLOW_ENABLED"), False
        )
        enabled_value = env_enabled or enabled is True
        return cls(
            enabled=enabled_value,
            interval_seconds=float(
                os.getenv(
                    "DEFENDER_FRAME_FLOW_INTERVAL_SECONDS", "1.0"
                )
            ),
            source_path=os.getenv(
                "DEFENDER_FRAME_FLOW_SOURCE_PATH",
                "instrumentation_output/telemetry.csv",
            ),
            source_format=os.getenv(
                "DEFENDER_FRAME_FLOW_SOURCE_FORMAT", "csv"
            ).lower(),
            source_table=os.getenv(
                "DEFENDER_FRAME_FLOW_SOURCE_TABLE", "telemetry"
            ),
            max_frame_ids=int(
                os.getenv(
                    "DEFENDER_FRAME_FLOW_MAX_FRAME_IDS", "100000"
                )
            ),
            experiment_id=os.getenv(
                "DEFENDER_FRAME_FLOW_EXPERIMENT_ID", "defender"
            ),
            session_id=os.getenv(
                "DEFENDER_FRAME_FLOW_SESSION_ID", ""
            ),
            component=os.getenv(
                "DEFENDER_FRAME_FLOW_COMPONENT", "frame-flow-analyzer"
            ),
            measurement_source=os.getenv(
                "DEFENDER_FRAME_FLOW_SOURCE", "telemetry_source"
            ),
        )


class _BoundedFrameIds:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.ids = deque(maxlen=capacity)
        self.seen = set()
        self.duplicate_count = 0

    def add(self, frame_id: int) -> None:
        if frame_id in self.seen:
            self.duplicate_count += 1
            return
        if len(self.ids) == self.capacity:
            old = self.ids.popleft()
            self.seen.remove(old)
        self.ids.append(frame_id)
        self.seen.add(frame_id)

    def sequence_stats(self) -> Optional[tuple]:
        if not self.seen:
            return None
        minimum = min(self.seen)
        maximum = max(self.seen)
        expected = maximum - minimum + 1
        gaps = max(expected - len(self.seen), 0)
        return gaps, minimum, maximum


class FrameFlowAnalyzer:
    EVENT_NAMES = (
        "frame_captured",
        "frame_submitted",
        "frame_processed",
        "frame_no_detections",
        "frame_detections",
        "frame_completed",
        "frame_interrupted",
        "frame_capture_failed",
        "frame_invalid_response",
    )

    def __init__(
        self,
        config: FrameFlowAnalyzerConfig,
        telemetry: TelemetryCollector,
    ) -> None:
        self.config = config
        self.telemetry = telemetry
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._started = False
        self._sample_count = 0
        self._unavailable_count = 0
        self._unavailable_emitted = set()
        self._source_csv_row_count = 0
        self._source_sqlite_record_id = 0
        self._event_counts = {
            event_name: 0 for event_name in self.EVENT_NAMES
        }
        self._event_frame_ids = {
            event_name: _BoundedFrameIds(config.max_frame_ids)
            for event_name in self.EVENT_NAMES
        }
        self._capture_timestamps = deque(maxlen=config.max_frame_ids)
        self._submitted_timestamps = deque(maxlen=config.max_frame_ids)
        self._processed_timestamps = deque(maxlen=config.max_frame_ids)
        self._completed_timestamps = deque(maxlen=config.max_frame_ids)
        self._last_source_row_count = 0

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "FrameFlowAnalyzer":
        analyzer_config = FrameFlowAnalyzerConfig.from_env(enabled)
        telemetry_config = TelemetryConfig.from_env()
        telemetry_config = replace(
            telemetry_config,
            enabled=analyzer_config.enabled,
            experiment_id=analyzer_config.experiment_id,
            session_id=(
                analyzer_config.session_id or telemetry_config.session_id
            ),
        )
        return cls(
            analyzer_config,
            TelemetryCollector(telemetry_config),
        )

    def start(self) -> None:
        if not self.config.enabled or self._thread is not None:
            return
        self.telemetry.start()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="defender-frame-flow-analyzer",
            daemon=False,
        )
        self._started = True
        self._thread.start()

    def stop(self) -> None:
        if not self.config.enabled or self._thread is None:
            return
        assert self._stop_event is not None
        self._stop_event.set()
        self._thread.join()
        self._thread = None
        self._stop_event = None
        self.collect_once()
        self.telemetry.stop()
        self._started = False

    def collect_once(self) -> None:
        if not self.config.enabled:
            return
        self._sample_count += 1
        rows = self._read_source()
        if rows is None:
            self._emit_unavailable(
                "frame_flow_source",
                self.config.source_path,
            )
            return
        self._process_rows(rows)
        self._emit_metrics()

    def _run(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            self.collect_once()
            if self._stop_event.wait(self.config.interval_seconds):
                break

    def _read_source(self) -> Optional[list]:
        if self.config.source_format == "csv":
            return self._read_source_csv()
        return self._read_source_sqlite()

    def _read_source_csv(self) -> Optional[list]:
        try:
            with open(
                self.config.source_path,
                "r",
                newline="",
                encoding="utf-8",
            ) as handle:
                rows = list(csv.DictReader(handle))
        except (OSError, UnicodeError):
            return None
        if len(rows) < self._source_csv_row_count:
            self._source_csv_row_count = 0
        new_rows = rows[self._source_csv_row_count:]
        self._source_csv_row_count = len(rows)
        return new_rows

    def _read_source_sqlite(self) -> Optional[list]:
        try:
            connection = sqlite3.connect(self.config.source_path)
            cursor = connection.execute(
                "SELECT record_id, metric_name, metric_value, timestamp, "
                "frame_id FROM %s WHERE record_id > ? "
                "ORDER BY record_id"
                % self.config.source_table,
                (self._source_sqlite_record_id,),
            )
            rows = cursor.fetchall()
            connection.close()
        except sqlite3.Error:
            return None
        if not rows:
            return []
        self._source_sqlite_record_id = rows[-1][0]
        return [
            {
                "metric_name": row[1],
                "metric_value": row[2],
                "timestamp": row[3],
                "frame_id": row[4],
            }
            for row in rows
        ]

    def _process_rows(self, rows: list) -> None:
        for row in rows:
            metric_name = row.get("metric_name")
            if metric_name not in self._event_counts:
                continue
            try:
                value = float(row.get("metric_value", 1))
            except (TypeError, ValueError):
                continue
            frame_id = row.get("frame_id")
            timestamp = row.get("timestamp")
            try:
                frame_id = int(frame_id) if frame_id not in (None, "") else None
            except (TypeError, ValueError):
                frame_id = None
            try:
                timestamp = (
                    float(timestamp) if timestamp not in (None, "") else None
                )
            except (TypeError, ValueError):
                timestamp = None

            self._event_counts[metric_name] += value
            if frame_id is not None:
                self._event_frame_ids[metric_name].add(frame_id)

            if metric_name == "frame_captured" and timestamp is not None:
                self._capture_timestamps.append(timestamp)
            elif metric_name == "frame_submitted" and timestamp is not None:
                self._submitted_timestamps.append(timestamp)
            elif metric_name == "frame_processed" and timestamp is not None:
                self._processed_timestamps.append(timestamp)
            elif metric_name == "frame_completed" and timestamp is not None:
                self._completed_timestamps.append(timestamp)

    def _emit_metrics(self) -> None:
        counts = self._event_counts
        metric_names = {
            "frame_captured": "camera_frames_captured",
            "frame_submitted": "frames_submitted_to_inference",
            "frame_processed": "frames_successfully_processed",
            "frame_no_detections": "frames_with_no_detections",
            "frame_detections": "frames_with_detections",
            "frame_completed": "frames_completed",
            "frame_interrupted": "frames_interrupted",
            "frame_capture_failed": "failed_frame_captures",
            "frame_invalid_response": "invalid_response_frames",
        }
        for metric_name, output_name in metric_names.items():
            self._emit_counter(
                output_name,
                self._unique_event_count(metric_name),
                "count",
            )

        captured = self._unique_event_count("frame_captured")
        submitted = self._unique_event_count("frame_submitted")
        processed = self._unique_event_count("frame_processed")
        completed = self._unique_event_count("frame_completed")

        duration = self._observation_duration()
        if duration is None:
            self._emit_unavailable(
                "frame_flow_fps",
                self.config.source_path,
            )
        else:
            average_fps = completed / duration
            sustained_fps = completed / duration
            self._emit_gauge(
                "average_fps",
                average_fps,
                "frames_per_second",
            )
            self._emit_gauge(
                "sustained_fps",
                sustained_fps,
                "frames_per_second",
            )
            self._emit_gauge(
                "processing_throughput",
                processed / duration,
                "frames_per_second",
            )
            self._emit_gauge(
                "end_to_end_transaction_throughput",
                completed / duration,
                "frames_per_second",
            )

        if self._completed_timestamps:
            latest = self._completed_timestamps[-1]
            window_start = latest - self.config.interval_seconds
            instant_count = sum(
                timestamp >= window_start
                for timestamp in self._completed_timestamps
            )
            self._emit_gauge(
                "instantaneous_fps",
                instant_count / self.config.interval_seconds,
                "frames_per_second",
            )
            buckets = {}
            for timestamp in self._completed_timestamps:
                bucket = int(timestamp / self.config.interval_seconds)
                buckets[bucket] = buckets.get(bucket, 0) + 1
            values = [
                value / self.config.interval_seconds
                for value in buckets.values()
            ]
            self._emit_gauge(
                "peak_fps",
                max(values),
                "frames_per_second",
            )
            self._emit_gauge(
                "minimum_fps",
                min(values),
                "frames_per_second",
            )
        else:
            self._emit_unavailable(
                "instantaneous_fps",
                self.config.source_path,
            )

        if captured > 0:
            self._emit_gauge(
                "frame_completion_ratio",
                completed / captured,
                "ratio",
            )
        else:
            self._emit_unavailable(
                "frame_completion_ratio",
                self.config.source_path,
            )

        sequence = self._event_frame_ids["frame_captured"].sequence_stats()
        if sequence is None:
            self._emit_unavailable(
                "observed_frame_loss",
                self.config.source_path,
            )
        else:
            gaps, minimum, maximum = sequence
            expected = maximum - minimum + 1
            self._emit_gauge(
                "frame_sequence_gap_count",
                gaps,
                "count",
            )
            self._emit_gauge(
                "observed_frame_loss_ratio",
                gaps / expected if expected > 0 else 0,
                "ratio",
            )

        duplicate_count = self._event_frame_ids[
            "frame_captured"
        ].duplicate_count
        self._emit_gauge(
            "duplicate_frame_id_count",
            duplicate_count,
            "count",
        )

        if submitted > 0:
            self._emit_gauge(
                "processing_backlog",
                max(submitted - completed, 0),
                "frames",
            )
        else:
            self._emit_unavailable(
                "processing_backlog",
                self.config.source_path,
            )

    def _unique_event_count(self, event_name: str) -> int:
        frame_ids = self._event_frame_ids[event_name]
        if frame_ids.seen:
            return len(frame_ids.seen)
        return int(self._event_counts[event_name])

    def _observation_duration(self) -> Optional[float]:
        if not self._capture_timestamps or not self._completed_timestamps:
            return None
        duration = (
            self._completed_timestamps[-1]
            - self._capture_timestamps[0]
        )
        if duration <= 0:
            return None
        return duration

    def _emit_gauge(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
    ) -> None:
        self.telemetry.record_gauge(
            metric_name,
            metric_value,
            metric_unit,
            component=self.config.component,
            measurement_source=self.config.measurement_source,
        )

    def _emit_counter(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
    ) -> None:
        self.telemetry.record_counter(
            metric_name,
            metric_value,
            metric_unit,
            component=self.config.component,
            measurement_source=self.config.measurement_source,
        )

    def _emit_unavailable(
        self,
        metric_name: str,
        source: str,
    ) -> None:
        if metric_name in self._unavailable_emitted:
            return
        self._unavailable_emitted.add(metric_name)
        self._unavailable_count += 1
        self.telemetry.record_gauge(
            metric_name + "_unavailable",
            1,
            "boolean",
            component=self.config.component,
            measurement_source=source,
        )

    def stats(self) -> Dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "started": self._started,
            "thread_alive": (
                self._thread is not None and self._thread.is_alive()
            ),
            "sample_count": self._sample_count,
            "unavailable_count": self._unavailable_count,
            "event_counts": dict(self._event_counts),
            "telemetry": self.telemetry.stats(),
        }


def main() -> None:
    analyzer = FrameFlowAnalyzer.from_env(enabled=True)
    analyzer.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        analyzer.stop()


if __name__ == "__main__":
    main()
