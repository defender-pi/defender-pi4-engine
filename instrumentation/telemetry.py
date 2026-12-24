"""Common telemetry records and bounded asynchronous collector."""

from dataclasses import dataclass, field
from enum import Enum
from queue import Full, Queue
from typing import Any, Dict, Optional
import math
import threading
import time
import uuid

from .config import TelemetryConfig


class MetricType(Enum):
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    TIMING = "timing"


@dataclass(frozen=True)
class TelemetryRecord:
    experiment_id: str
    session_id: str
    frame_id: Optional[int]
    timestamp: float
    component: str
    metric_name: str
    metric_value: float
    metric_unit: str
    measurement_source: str
    metric_type: MetricType

    def __post_init__(self) -> None:
        if not self.experiment_id:
            raise ValueError("experiment_id cannot be empty")
        if not self.session_id:
            raise ValueError("session_id cannot be empty")
        if not self.component:
            raise ValueError("component cannot be empty")
        if not self.metric_name:
            raise ValueError("metric_name cannot be empty")
        if not self.metric_unit:
            raise ValueError("metric_unit cannot be empty")
        if not self.measurement_source:
            raise ValueError("measurement_source cannot be empty")
        if not isinstance(self.metric_type, MetricType):
            object.__setattr__(self, "metric_type", MetricType(self.metric_type))
        if not math.isfinite(float(self.metric_value)):
            raise ValueError("metric_value must be finite")
        if not math.isfinite(float(self.timestamp)):
            raise ValueError("timestamp must be finite")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "session_id": self.session_id,
            "frame_id": self.frame_id,
            "timestamp": float(self.timestamp),
            "component": self.component,
            "metric_name": self.metric_name,
            "metric_value": float(self.metric_value),
            "metric_unit": self.metric_unit,
            "measurement_source": self.measurement_source,
            "metric_type": self.metric_type.value,
        }


@dataclass
class TelemetryStats:
    emitted_count: int = 0
    persisted_count: int = 0
    dropped_count: int = 0
    overflow_count: int = 0
    sampled_out_count: int = 0
    failure_count: int = 0
    failure_dropped_count: int = 0
    writer_failure_count: int = 0


@dataclass
class _SamplingPolicy:
    interval_seconds: float
    max_keys: int
    last_emitted: Dict[Any, float] = field(default_factory=dict)

    def should_emit(self, record: TelemetryRecord, now: float) -> bool:
        if self.interval_seconds <= 0:
            return True
        key = (record.component, record.metric_name)
        previous = self.last_emitted.get(key)
        if previous is None:
            if len(self.last_emitted) >= self.max_keys:
                return True
            self.last_emitted[key] = now
            return True
        if now - previous < self.interval_seconds:
            return False
        self.last_emitted[key] = now
        return True


class TelemetryCollector:
    """Non-blocking producer with a bounded queue and background writer."""

    def __init__(self, config: Optional[TelemetryConfig] = None) -> None:
        self.config = config or TelemetryConfig()
        self._session_id = self.config.session_id or str(uuid.uuid4())
        self._queue: Optional[Queue] = None
        self._failure_queue: Optional[Queue] = None
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._stats = TelemetryStats()
        self._sampling = _SamplingPolicy(
            interval_seconds=self.config.sampling_interval_seconds,
            max_keys=self.config.max_sampling_keys,
        )

    def start(self) -> None:
        if not self.config.enabled or self._thread is not None:
            return
        self._queue = Queue(maxsize=self.config.queue_capacity)
        self._failure_queue = Queue(
            maxsize=self.config.failure_queue_capacity
        )
        self._stop_event = threading.Event()

        from .writers import TelemetryWorker

        worker = TelemetryWorker(
            config=self.config,
            record_queue=self._queue,
            failure_queue=self._failure_queue,
            stop_event=self._stop_event,
            stats=self._stats,
        )
        self._thread = threading.Thread(
            target=worker.run,
            name="defender-telemetry",
            daemon=False,
        )
        self._thread.start()

    def stop(self) -> None:
        if not self.config.enabled or self._thread is None:
            return
        assert self._stop_event is not None
        assert self._queue is not None
        self._stop_event.set()
        self._queue.put(None)
        self._thread.join()
        self._thread = None
        self._stop_event = None

    def record(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        metric_type: MetricType,
        *,
        component: Optional[str] = None,
        measurement_source: Optional[str] = None,
        frame_id: Optional[int] = None,
        timestamp: Optional[float] = None,
    ) -> bool:
        if not self.config.enabled or self._thread is None:
            return False
        record = TelemetryRecord(
            experiment_id=self.config.experiment_id,
            session_id=self._session_id,
            frame_id=frame_id,
            timestamp=time.time() if timestamp is None else timestamp,
            component=component or self.config.default_component,
            metric_name=metric_name,
            metric_value=float(metric_value),
            metric_unit=metric_unit,
            measurement_source=(
                measurement_source or self.config.default_measurement_source
            ),
            metric_type=metric_type,
        )
        return self.emit(record)

    def record_counter(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        **kwargs: Any,
    ) -> bool:
        return self.record(
            metric_name,
            metric_value,
            metric_unit,
            MetricType.COUNTER,
            **kwargs,
        )

    def record_gauge(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        **kwargs: Any,
    ) -> bool:
        return self.record(
            metric_name,
            metric_value,
            metric_unit,
            MetricType.GAUGE,
            **kwargs,
        )

    def record_histogram(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        **kwargs: Any,
    ) -> bool:
        return self.record(
            metric_name,
            metric_value,
            metric_unit,
            MetricType.HISTOGRAM,
            **kwargs,
        )

    def record_timing(
        self,
        metric_name: str,
        duration_seconds: float,
        **kwargs: Any,
    ) -> bool:
        return self.record(
            metric_name,
            duration_seconds,
            "seconds",
            MetricType.TIMING,
            **kwargs,
        )

    def emit(self, record: TelemetryRecord) -> bool:
        if not self.config.enabled or self._thread is None:
            return False
        if not self._sampling.should_emit(record, time.monotonic()):
            self._stats.sampled_out_count += 1
            return False
        assert self._queue is not None
        try:
            self._queue.put_nowait(record)
        except Full:
            self._stats.dropped_count += 1
            self._stats.overflow_count += 1
            self._record_failure(
                "queue_overflow",
                "telemetry queue capacity exceeded",
                record,
            )
            return False
        self._stats.emitted_count += 1
        return True

    def _record_failure(
        self,
        failure_type: str,
        message: str,
        record: Optional[TelemetryRecord] = None,
    ) -> None:
        self._stats.failure_count += 1
        assert self._failure_queue is not None
        event = {
            "timestamp": time.time(),
            "failure_type": failure_type,
            "message": message,
            "record_payload": record.to_dict() if record is not None else None,
            "dropped_count": self._stats.dropped_count,
            "overflow_count": self._stats.overflow_count,
        }
        try:
            self._failure_queue.put_nowait(event)
        except Full:
            self._stats.failure_dropped_count += 1

    def record_failure(
        self,
        failure_type: str,
        message: str,
        record: Optional[TelemetryRecord] = None,
    ) -> bool:
        if not self.config.enabled or self._thread is None:
            return False
        self._record_failure(failure_type, message, record)
        return True

    def stats(self) -> Dict[str, Any]:
        queue_size = 0 if self._queue is None else self._queue.qsize()
        failure_queue_size = (
            0 if self._failure_queue is None else self._failure_queue.qsize()
        )
        return {
            "enabled": self.config.enabled,
            "session_id": self._session_id,
            "queue_capacity": self.config.queue_capacity,
            "queue_size": queue_size,
            "failure_queue_capacity": self.config.failure_queue_capacity,
            "failure_queue_size": failure_queue_size,
            "emitted_count": self._stats.emitted_count,
            "persisted_count": self._stats.persisted_count,
            "dropped_count": self._stats.dropped_count,
            "overflow_count": self._stats.overflow_count,
            "sampled_out_count": self._stats.sampled_out_count,
            "failure_count": self._stats.failure_count,
            "failure_dropped_count": self._stats.failure_dropped_count,
            "writer_failure_count": self._stats.writer_failure_count,
        }

    def __enter__(self) -> "TelemetryCollector":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()
