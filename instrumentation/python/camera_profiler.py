"""Optional synchronous camera-client and network profiler."""

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Deque, Dict, Optional, Tuple
import math
import os
import time

from instrumentation.config import TelemetryConfig
from instrumentation.telemetry import (
    MetricType,
    TelemetryCollector,
)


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
class CameraProfilerConfig:
    enabled: bool = False
    experiment_id: str = "defender"
    session_id: str = ""
    sample_every: int = 1
    aggregation_window: int = 256
    component: str = "camera-client"
    measurement_source: str = "perf_counter_ns"

    def __post_init__(self) -> None:
        if self.sample_every < 1:
            raise ValueError("sample_every must be at least 1")
        if self.aggregation_window < 1:
            raise ValueError("aggregation_window must be at least 1")

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "CameraProfilerConfig":
        env_enabled = _parse_bool(
            os.getenv("DEFENDER_CAMERA_PROFILER_ENABLED"), False
        )
        enabled_value = env_enabled or enabled is True
        return cls(
            enabled=enabled_value,
            experiment_id=os.getenv(
                "DEFENDER_CAMERA_PROFILER_EXPERIMENT_ID", "defender"
            ),
            session_id=os.getenv(
                "DEFENDER_CAMERA_PROFILER_SESSION_ID", ""
            ),
            sample_every=int(
                os.getenv("DEFENDER_CAMERA_PROFILER_SAMPLE_EVERY", "1")
            ),
            aggregation_window=int(
                os.getenv(
                    "DEFENDER_CAMERA_PROFILER_AGGREGATION_WINDOW", "256"
                )
            ),
            component=os.getenv(
                "DEFENDER_CAMERA_PROFILER_COMPONENT", "camera-client"
            ),
            measurement_source=os.getenv(
                "DEFENDER_CAMERA_PROFILER_SOURCE", "perf_counter_ns"
            ),
        )


class CameraStage(Enum):
    CAMERA_CAPTURE = "camera_capture"
    FRAME_RESIZE = "frame_resize"
    JPEG_ENCODING = "jpeg_encoding"
    TCP_TRANSMISSION = "tcp_transmission"
    RESPONSE_WAIT = "response_wait"
    COUNT_RECEPTION = "count_reception"
    BOX_RECEPTION = "box_reception"
    REQUEST_RESPONSE_TRANSACTION = "request_response_transaction"
    DISPLAY_PROCESSING = "display_processing"
    FRAME_PROCESSING = "frame_processing"


class _TimingContext:
    def __init__(
        self,
        profiler: "CameraProfiler",
        stage: CameraStage,
        frame_id: Optional[int],
    ) -> None:
        self.profiler = profiler
        self.stage = stage
        self.frame_id = frame_id
        self.start_ns = 0
        self.duration_seconds = 0.0

    def __enter__(self) -> "_TimingContext":
        self.start_ns = time.perf_counter_ns()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.duration_seconds = (
            time.perf_counter_ns() - self.start_ns
        ) / 1_000_000_000.0
        self.profiler.record_stage(
            self.stage,
            self.duration_seconds,
            self.frame_id,
        )
        return False


class _NullTimingContext:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


@dataclass
class _Accumulator:
    window: int
    values: Deque[Tuple[float, Optional[int]]] = None
    latest_frame_id: Optional[int] = None

    def __post_init__(self) -> None:
        self.values = deque(maxlen=self.window)

    def add(self, value: float, frame_id: Optional[int]) -> None:
        self.values.append((value, frame_id))
        if frame_id is not None:
            self.latest_frame_id = frame_id

    def ready(self) -> bool:
        return len(self.values) >= self.window

    def flush(self) -> Tuple[list, Optional[int]]:
        values = [item[0] for item in self.values]
        frame_id = self.latest_frame_id
        self.values.clear()
        self.latest_frame_id = None
        return values, frame_id


def _quantile(values: list, q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _aggregate(values: list) -> Dict[str, float]:
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return {
        "mean": mean,
        "minimum": min(values),
        "maximum": max(values),
        "p50": _quantile(values, 0.50),
        "p90": _quantile(values, 0.90),
        "p95": _quantile(values, 0.95),
        "p99": _quantile(values, 0.99),
        "stddev": math.sqrt(variance),
    }


class CameraProfiler:
    def __init__(
        self,
        config: CameraProfilerConfig,
        telemetry: TelemetryCollector,
    ) -> None:
        self.config = config
        self.telemetry = telemetry
        self._started = False
        self._frame_id = 0
        self._sample_counter = 0
        self._accepted_count = 0
        self._sampled_out_count = 0
        self._aggregated_count = 0
        self._emitted_count = 0
        self._capture_count = 0
        self._submitted_count = 0
        self._completed_count = 0
        self._interrupted_count = 0
        self._connection_failure_count = 0
        self._reconnection_count = 0
        self._failed_capture_count = 0
        self._invalid_response_count = 0
        self._waiting_for_reconnect = False
        self._tcp_bytes = 0
        self._tcp_send_seconds = 0.0
        self._start_time = time.perf_counter()
        self._accumulators = {
            stage: _Accumulator(config.aggregation_window)
            for stage in CameraStage
        }
        self._jpeg_sizes = _Accumulator(config.aggregation_window)

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "CameraProfiler":
        camera_config = CameraProfilerConfig.from_env(enabled)
        telemetry_config = TelemetryConfig.from_env()
        telemetry_config = replace(
            telemetry_config,
            enabled=camera_config.enabled,
            experiment_id=camera_config.experiment_id,
            session_id=(
                camera_config.session_id or telemetry_config.session_id
            ),
        )
        return cls(camera_config, TelemetryCollector(telemetry_config))

    def start(self) -> None:
        if not self.config.enabled or self._started:
            return
        self.telemetry.start()
        self._start_time = time.perf_counter()
        self._started = True

    def stop(self) -> None:
        if not self.config.enabled or not self._started:
            return
        self.flush()
        self.telemetry.stop()
        self._started = False

    def begin_frame(self) -> int:
        if not self.config.enabled:
            return 0
        self._frame_id += 1
        self.record_frame_event(
            "frame_captured",
            self._frame_id,
        )
        return self._frame_id

    def start_frame(self) -> Optional[int]:
        if not self.config.enabled:
            return None
        return time.perf_counter_ns()

    def start_transaction(self) -> Optional[int]:
        if not self.config.enabled:
            return None
        return time.perf_counter_ns()

    def measure(
        self,
        stage: CameraStage,
        frame_id: Optional[int] = None,
    ) -> Any:
        if not self.config.enabled or not self._started:
            return _NullTimingContext()
        return _TimingContext(self, stage, frame_id)

    def record_stage(
        self,
        stage: CameraStage,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled or not self._started:
            return False
        if stage == CameraStage.CAMERA_CAPTURE:
            self._capture_count += 1
        if (
            self.config.sample_every > 1
            and self._sample_counter % self.config.sample_every != 0
        ):
            self._sample_counter += 1
            self._sampled_out_count += 1
            return False
        self._sample_counter += 1
        self._accumulators[stage].add(
            float(duration_seconds), frame_id
        )
        self._accepted_count += 1
        if self._accumulators[stage].ready():
            self._flush_stage(stage)
        return True

    def record_capture(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled:
            return False
        return self.record_stage(
            CameraStage.CAMERA_CAPTURE,
            duration_seconds,
            frame_id,
        )

    def record_resize(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.FRAME_RESIZE,
            duration_seconds,
            frame_id,
        )

    def record_jpeg_encode(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.JPEG_ENCODING,
            duration_seconds,
            frame_id,
        )

    def record_jpeg_size(
        self,
        size_bytes: int,
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled or not self._started:
            return False
        self._jpeg_sizes.add(float(size_bytes), frame_id)
        if self._jpeg_sizes.ready():
            self._flush_jpeg_sizes()
        return True

    def record_tcp_send_bytes(
        self,
        duration_seconds: float,
        size_bytes: int,
    ) -> None:
        if not self.config.enabled or not self._started:
            return
        self._tcp_send_seconds += float(duration_seconds)
        self._tcp_bytes += int(size_bytes)

    def record_response_wait(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.RESPONSE_WAIT,
            duration_seconds,
            frame_id,
        )

    def record_count_reception(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.COUNT_RECEPTION,
            duration_seconds,
            frame_id,
        )

    def record_box_reception(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.BOX_RECEPTION,
            duration_seconds,
            frame_id,
        )

    def record_transaction_end(
        self,
        start_ns: Optional[int],
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled or start_ns is None:
            return False
        duration = (time.perf_counter_ns() - start_ns) / 1_000_000_000.0
        self._completed_count += 1
        return self.record_stage(
            CameraStage.REQUEST_RESPONSE_TRANSACTION,
            duration,
            frame_id,
        )

    def record_display(
        self,
        duration_seconds: float,
        frame_id: Optional[int] = None,
    ) -> bool:
        return self.record_stage(
            CameraStage.DISPLAY_PROCESSING,
            duration_seconds,
            frame_id,
        )

    def record_frame_processing(
        self,
        start_ns: Optional[int],
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled or start_ns is None:
            return False
        duration = (time.perf_counter_ns() - start_ns) / 1_000_000_000.0
        return self.record_stage(
            CameraStage.FRAME_PROCESSING,
            duration,
            frame_id,
        )

    def record_submission(
        self,
        frame_id: Optional[int] = None,
    ) -> None:
        if self.config.enabled:
            self._submitted_count += 1
            self.record_frame_event("frame_submitted", frame_id)

    def record_connection_failure(self) -> None:
        if not self.config.enabled:
            return
        self._connection_failure_count += 1
        self._waiting_for_reconnect = True

    def record_reconnection(self) -> None:
        if not self.config.enabled or not self._waiting_for_reconnect:
            return
        self._reconnection_count += 1
        self._waiting_for_reconnect = False

    def record_failed_capture(
        self,
        frame_id: Optional[int] = None,
    ) -> None:
        if self.config.enabled:
            self._failed_capture_count += 1
            self.record_frame_event("frame_capture_failed", frame_id)

    def record_invalid_response(
        self,
        frame_id: Optional[int] = None,
    ) -> None:
        if self.config.enabled:
            self._invalid_response_count += 1
            self.record_frame_event("frame_invalid_response", frame_id)

    def record_interrupted_transaction(
        self,
        frame_id: Optional[int] = None,
    ) -> None:
        if self.config.enabled:
            self._interrupted_count += 1
            self.record_frame_event("frame_interrupted", frame_id)

    def record_detection_count(
        self,
        detection_count: int,
        frame_id: Optional[int] = None,
    ) -> None:
        if not self.config.enabled or not self._started:
            return
        self.record_frame_event("frame_processed", frame_id)
        if detection_count == 0:
            self.record_frame_event("frame_no_detections", frame_id)
        else:
            self.record_frame_event("frame_detections", frame_id)
        self.telemetry.record_gauge(
            "frame_detection_count",
            detection_count,
            "count",
            component=self.config.component,
            measurement_source=self.config.measurement_source,
            frame_id=frame_id,
        )

    def record_frame_completed(
        self,
        frame_id: Optional[int] = None,
    ) -> None:
        self.record_frame_event("frame_completed", frame_id)

    def record_frame_event(
        self,
        metric_name: str,
        frame_id: Optional[int] = None,
    ) -> bool:
        if not self.config.enabled or not self._started:
            return False
        return self.telemetry.record_counter(
            metric_name,
            1,
            "count",
            component=self.config.component,
            measurement_source=self.config.measurement_source,
            frame_id=frame_id,
        )

    def flush(self) -> None:
        if not self.config.enabled:
            return
        for stage in CameraStage:
            if self._accumulators[stage].values:
                self._flush_stage(stage)
        if self._jpeg_sizes.values:
            self._flush_jpeg_sizes()
        self._emit_rates()
        self._emit_counters()

    def _flush_stage(self, stage: CameraStage) -> None:
        values, frame_id = self._accumulators[stage].flush()
        if not values:
            return
        aggregate = _aggregate(values)
        prefix = stage.value
        for suffix, value in aggregate.items():
            metric_name = "%s_%s_latency_ms" % (prefix, suffix)
            self.telemetry.record(
                metric_name,
                value * 1000.0,
                "milliseconds",
                MetricType.TIMING,
                component=self.config.component,
                measurement_source=self.config.measurement_source,
                frame_id=frame_id,
            )
        self._aggregated_count += 1
        self._emitted_count += len(aggregate)

    def _flush_jpeg_sizes(self) -> None:
        values, frame_id = self._jpeg_sizes.flush()
        if not values:
            return
        aggregate = _aggregate(values)
        for suffix, value in aggregate.items():
            self.telemetry.record(
                "average_jpeg_size_%s_bytes" % suffix,
                value,
                "bytes",
                MetricType.HISTOGRAM,
                component=self.config.component,
                measurement_source=self.config.measurement_source,
                frame_id=frame_id,
            )
        self._emitted_count += len(aggregate)

    def _emit_rates(self) -> None:
        elapsed = max(time.perf_counter() - self._start_time, 0.000001)
        rates = {
            "capture_fps": self._capture_count / elapsed,
            "submitted_fps": self._submitted_count / elapsed,
            "completed_fps": self._completed_count / elapsed,
        }
        for name, value in rates.items():
            self.telemetry.record_gauge(
                name,
                value,
                "frames_per_second",
                component=self.config.component,
                measurement_source=self.config.measurement_source,
            )
        if self._tcp_send_seconds > 0:
            self.telemetry.record_gauge(
                "network_transmission_throughput",
                self._tcp_bytes / self._tcp_send_seconds,
                "bytes_per_second",
                component=self.config.component,
                measurement_source=self.config.measurement_source,
            )
        self._emitted_count += len(rates)

    def _emit_counters(self) -> None:
        counters = {
            "connection_failures": self._connection_failure_count,
            "reconnection_count": self._reconnection_count,
            "failed_frame_captures": self._failed_capture_count,
            "invalid_response_count": self._invalid_response_count,
            "completed_transactions": self._completed_count,
            "interrupted_transactions": self._interrupted_count,
        }
        for name, value in counters.items():
            self.telemetry.record_counter(
                name,
                value,
                "count",
                component=self.config.component,
                measurement_source=self.config.measurement_source,
            )
        self._emitted_count += len(counters)

    def stats(self) -> Dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "accepted_count": self._accepted_count,
            "sampled_out_count": self._sampled_out_count,
            "aggregated_count": self._aggregated_count,
            "emitted_count": self._emitted_count,
            "capture_count": self._capture_count,
            "submitted_count": self._submitted_count,
            "completed_count": self._completed_count,
            "connection_failure_count": self._connection_failure_count,
            "reconnection_count": self._reconnection_count,
            "failed_capture_count": self._failed_capture_count,
            "invalid_response_count": self._invalid_response_count,
            "interrupted_count": self._interrupted_count,
            "max_accumulator_size": max(
                len(accumulator.values)
                for accumulator in self._accumulators.values()
            ),
        }
