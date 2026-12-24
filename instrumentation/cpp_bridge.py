"""Import C++ profiler JSONL records into the common telemetry collector."""

from typing import Optional
import json
import os
import threading
import time

from .telemetry import TelemetryCollector, TelemetryRecord


class CppTelemetryBridge:
    def __init__(
        self,
        collector: TelemetryCollector,
        input_path: str,
        poll_interval_seconds: float = 0.05,
        start_at_end: bool = False,
    ) -> None:
        self.collector = collector
        self.input_path = input_path
        self.poll_interval_seconds = poll_interval_seconds
        self.start_at_end = start_at_end
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="defender-cpp-telemetry-bridge",
            daemon=False,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._thread is None:
            return
        assert self._stop_event is not None
        self._stop_event.set()
        self._thread.join()
        self._thread = None
        self._stop_event = None

    def _run(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            if os.path.exists(self.input_path):
                break
            time.sleep(self.poll_interval_seconds)

        if not os.path.exists(self.input_path):
            return

        with open(self.input_path, "r", encoding="utf-8") as handle:
            if self.start_at_end:
                handle.seek(0, os.SEEK_END)
            while True:
                line = handle.readline()
                if line:
                    self._ingest(line)
                    continue
                if self._stop_event.is_set():
                    break
                time.sleep(self.poll_interval_seconds)

    def _ingest(self, line: str) -> None:
        try:
            payload = json.loads(line)
            record = TelemetryRecord(
                experiment_id=payload["experiment_id"],
                session_id=payload["session_id"],
                frame_id=payload["frame_id"],
                timestamp=float(payload["timestamp"]),
                component=payload["component"],
                metric_name=payload["metric_name"],
                metric_value=float(payload["metric_value"]),
                metric_unit=payload["metric_unit"],
                measurement_source=payload["measurement_source"],
                metric_type=payload["metric_type"],
            )
            self.collector.emit(record)
        except Exception as exc:
            self.collector.record_failure(
                "cpp_bridge_invalid_record",
                "failed to import C++ telemetry record: %s" % exc,
            )

    def __enter__(self) -> "CppTelemetryBridge":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()
