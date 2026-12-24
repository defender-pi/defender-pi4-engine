"""Background persistence workers for telemetry."""

from queue import Empty, Full, Queue
from typing import Any, Dict, List, Optional
import csv
import json
import os
import sqlite3
import sys
import threading
import time

from .config import TelemetryConfig
from .telemetry import TelemetryRecord, TelemetryStats


FIELD_NAMES = [
    "experiment_id",
    "session_id",
    "frame_id",
    "timestamp",
    "component",
    "metric_name",
    "metric_value",
    "metric_unit",
    "measurement_source",
    "metric_type",
]


class CSVWriter:
    def __init__(self, path: str) -> None:
        self.path = path
        self._handle = None
        self._writer = None

    def open(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        self._handle = open(self.path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._handle, fieldnames=FIELD_NAMES)
        if os.path.getsize(self.path) == 0:
            self._writer.writeheader()

    def write_batch(self, records: List[TelemetryRecord]) -> None:
        assert self._writer is not None
        self._writer.writerows(record.to_dict() for record in records)
        self._handle.flush()

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()


class SQLiteWriter:
    def __init__(self, path: str) -> None:
        self.path = path
        self._connection: Optional[sqlite3.Connection] = None

    def open(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                frame_id INTEGER,
                timestamp REAL NOT NULL,
                component TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                metric_value REAL NOT NULL,
                metric_unit TEXT NOT NULL,
                measurement_source TEXT NOT NULL,
                metric_type TEXT NOT NULL
            )
            """
        )
        self._connection.commit()

    def write_batch(self, records: List[TelemetryRecord]) -> None:
        assert self._connection is not None
        rows = [
            (
                record.experiment_id,
                record.session_id,
                record.frame_id,
                record.timestamp,
                record.component,
                record.metric_name,
                record.metric_value,
                record.metric_unit,
                record.measurement_source,
                record.metric_type.value,
            )
            for record in records
        ]
        self._connection.executemany(
            """
            INSERT INTO telemetry (
                experiment_id,
                session_id,
                frame_id,
                timestamp,
                component,
                metric_name,
                metric_value,
                metric_unit,
                measurement_source,
                metric_type
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()


class FailureWriter:
    def __init__(self, path: str) -> None:
        self.path = path
        self._handle = None

    def open(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        self._handle = open(self.path, "a", encoding="utf-8")

    def write(self, event: Dict[str, Any]) -> None:
        assert self._handle is not None
        self._handle.write(json.dumps(event, sort_keys=True) + "\n")
        self._handle.flush()

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()


class TelemetryWorker:
    def __init__(
        self,
        config: TelemetryConfig,
        record_queue: Queue,
        failure_queue: Queue,
        stop_event: threading.Event,
        stats: TelemetryStats,
    ) -> None:
        self.config = config
        self.record_queue = record_queue
        self.failure_queue = failure_queue
        self.stop_event = stop_event
        self.stats = stats
        self._sinks = []
        self._failure_writer = FailureWriter(config.failure_log_path)

    def run(self) -> None:
        self._open_sinks()
        try:
            self._consume_records()
        finally:
            self._drain_failures()
            self._close_sinks()

    def _open_sinks(self) -> None:
        for output_format in self.config.output_formats:
            if output_format == "csv":
                sink = CSVWriter(self.config.csv_path)
            else:
                sink = SQLiteWriter(self.config.sqlite_path)
            try:
                sink.open()
                self._sinks.append(sink)
            except Exception as exc:
                try:
                    sink.close()
                except Exception:
                    pass
                self._record_failure(
                    "sink_open_failed",
                    "failed to open %s sink: %s" % (output_format, exc),
                )
        try:
            self._failure_writer.open()
        except Exception as exc:
            sys.stderr.write(
                "DEFENDER telemetry failure log open failed: %s\n" % exc
            )

    def _consume_records(self) -> None:
        while True:
            try:
                item = self.record_queue.get(
                    timeout=self.config.flush_interval_seconds
                )
            except Empty:
                if self.stop_event.is_set():
                    break
                continue

            if item is None:
                self.record_queue.task_done()
                break

            batch = [item]
            deadline = time.monotonic() + self.config.flush_interval_seconds
            while len(batch) < self.config.batch_size:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    item = self.record_queue.get(timeout=remaining)
                except Empty:
                    break
                if item is None:
                    self.record_queue.task_done()
                    sentinel_seen = True
                    break
                batch.append(item)
                sentinel_seen = False

            self._write_batch(batch)
            for _ in batch:
                self.record_queue.task_done()

            if "sentinel_seen" in locals() and sentinel_seen:
                break

    def _write_batch(self, records: List[TelemetryRecord]) -> None:
        success = False
        for sink in self._sinks:
            try:
                sink.write_batch(records)
                success = True
            except Exception as exc:
                self.stats.writer_failure_count += 1
                self._record_failure(
                    "sink_write_failed",
                    "failed to write telemetry batch: %s" % exc,
                )
        if success:
            self.stats.persisted_count += len(records)

    def _record_failure(self, failure_type: str, message: str) -> None:
        self.stats.failure_count += 1
        event = {
            "timestamp": time.time(),
            "failure_type": failure_type,
            "message": message,
            "record_payload": None,
            "dropped_count": self.stats.dropped_count,
            "overflow_count": self.stats.overflow_count,
        }
        try:
            self.failure_queue.put_nowait(event)
        except Full:
            self.stats.failure_dropped_count += 1

    def _drain_failures(self) -> None:
        while True:
            try:
                event = self.failure_queue.get_nowait()
            except Empty:
                break
            try:
                self._failure_writer.write(event)
            except Exception as exc:
                sys.stderr.write(
                    "DEFENDER telemetry failure log write failed: %s\n" % exc
                )
            finally:
                self.failure_queue.task_done()

    def _close_sinks(self) -> None:
        for sink in self._sinks:
            try:
                sink.close()
            except Exception as exc:
                sys.stderr.write(
                    "DEFENDER telemetry sink close failed: %s\n" % exc
                )
        try:
            self._failure_writer.close()
        except Exception as exc:
            sys.stderr.write(
                "DEFENDER telemetry failure log close failed: %s\n" % exc
            )
