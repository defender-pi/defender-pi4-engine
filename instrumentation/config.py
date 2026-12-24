"""Configuration for the DEFENDER telemetry subsystem."""

from dataclasses import dataclass
from typing import Tuple
import os


def _parse_bool(value: str, default: bool) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    return default


def _parse_formats(value: str) -> Tuple[str, ...]:
    normalized = value.strip().lower()
    if normalized == "both":
        return ("csv", "sqlite")
    if normalized == "csv":
        return ("csv",)
    if normalized == "sqlite":
        return ("sqlite",)
    return ("csv", "sqlite")


@dataclass(frozen=True)
class TelemetryConfig:
    enabled: bool = False
    experiment_id: str = "defender"
    session_id: str = ""
    default_component: str = "defender"
    default_measurement_source: str = "application"
    queue_capacity: int = 4096
    failure_queue_capacity: int = 256
    batch_size: int = 128
    flush_interval_seconds: float = 1.0
    sampling_interval_seconds: float = 0.0
    max_sampling_keys: int = 256
    output_formats: Tuple[str, ...] = ("csv", "sqlite")
    csv_path: str = "instrumentation_output/telemetry.csv"
    sqlite_path: str = "instrumentation_output/telemetry.sqlite"
    failure_log_path: str = "instrumentation_output/collector_failures.jsonl"

    def __post_init__(self) -> None:
        if self.queue_capacity < 1:
            raise ValueError("queue_capacity must be at least 1")
        if self.failure_queue_capacity < 1:
            raise ValueError("failure_queue_capacity must be at least 1")
        if self.batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        if self.flush_interval_seconds < 0:
            raise ValueError("flush_interval_seconds cannot be negative")
        if self.sampling_interval_seconds < 0:
            raise ValueError("sampling_interval_seconds cannot be negative")
        if self.max_sampling_keys < 1:
            raise ValueError("max_sampling_keys must be at least 1")
        if not self.experiment_id:
            raise ValueError("experiment_id cannot be empty")
        if not self.output_formats:
            raise ValueError("output_formats cannot be empty")
        unsupported = set(self.output_formats) - {"csv", "sqlite"}
        if unsupported:
            raise ValueError("unsupported output formats: %s" % sorted(unsupported))
        if not self.csv_path:
            raise ValueError("csv_path cannot be empty")
        if not self.sqlite_path:
            raise ValueError("sqlite_path cannot be empty")
        if not self.failure_log_path:
            raise ValueError("failure_log_path cannot be empty")

    @classmethod
    def from_env(cls) -> "TelemetryConfig":
        return cls(
            enabled=_parse_bool(os.getenv("DEFENDER_TELEMETRY_ENABLED"), False),
            experiment_id=os.getenv(
                "DEFENDER_TELEMETRY_EXPERIMENT_ID", "defender"
            ),
            session_id=os.getenv("DEFENDER_TELEMETRY_SESSION_ID", ""),
            default_component=os.getenv(
                "DEFENDER_TELEMETRY_COMPONENT", "defender"
            ),
            default_measurement_source=os.getenv(
                "DEFENDER_TELEMETRY_SOURCE", "application"
            ),
            queue_capacity=int(
                os.getenv("DEFENDER_TELEMETRY_QUEUE_CAPACITY", "4096")
            ),
            failure_queue_capacity=int(
                os.getenv("DEFENDER_TELEMETRY_FAILURE_QUEUE_CAPACITY", "256")
            ),
            batch_size=int(
                os.getenv("DEFENDER_TELEMETRY_BATCH_SIZE", "128")
            ),
            flush_interval_seconds=float(
                os.getenv("DEFENDER_TELEMETRY_FLUSH_INTERVAL_SECONDS", "1.0")
            ),
            sampling_interval_seconds=float(
                os.getenv("DEFENDER_TELEMETRY_SAMPLING_INTERVAL_SECONDS", "0.0")
            ),
            max_sampling_keys=int(
                os.getenv("DEFENDER_TELEMETRY_MAX_SAMPLING_KEYS", "256")
            ),
            output_formats=_parse_formats(
                os.getenv("DEFENDER_TELEMETRY_FORMATS", "both")
            ),
            csv_path=os.getenv(
                "DEFENDER_TELEMETRY_CSV_PATH",
                "instrumentation_output/telemetry.csv",
            ),
            sqlite_path=os.getenv(
                "DEFENDER_TELEMETRY_SQLITE_PATH",
                "instrumentation_output/telemetry.sqlite",
            ),
            failure_log_path=os.getenv(
                "DEFENDER_TELEMETRY_FAILURE_LOG_PATH",
                "instrumentation_output/collector_failures.jsonl",
            ),
        )
