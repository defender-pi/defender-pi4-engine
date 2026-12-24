"""Reproducible experiment manifest manager."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import hashlib
import csv
import json
import os
import platform
import sqlite3
import subprocess
import time
import uuid


@dataclass(frozen=True)
class ExperimentManagerConfig:
    output_dir: str = "instrumentation_output/experiments"
    csv_filename: str = "experiments.csv"
    sqlite_filename: str = "experiments.sqlite"
    auto_capture_system: bool = True


@dataclass(frozen=True)
class ExperimentManifest:
    experiment_id: str
    session_id: str
    started_at: float
    stopped_at: Optional[float]
    duration_seconds: Optional[float]
    metadata: Dict[str, Any]
    result_associations: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        metadata = self.metadata
        return {
            "experiment_id": self.experiment_id,
            "session_id": self.session_id,
            "started_at": self.started_at,
            "started_at_iso": _iso_timestamp(self.started_at),
            "stopped_at": self.stopped_at,
            "stopped_at_iso": (
                _iso_timestamp(self.stopped_at)
                if self.stopped_at is not None
                else None
            ),
            "duration_seconds": self.duration_seconds,
            "device_model": metadata.get("device_model"),
            "cpu": metadata.get("cpu"),
            "ram_bytes": metadata.get("ram_bytes"),
            "operating_system": metadata.get("operating_system"),
            "kernel_version": metadata.get("kernel_version"),
            "compiler_version": metadata.get("compiler_version"),
            "cmake_version": metadata.get("cmake_version"),
            "ncnn_version": metadata.get("ncnn_version"),
            "opencv_version": metadata.get("opencv_version"),
            "python_version": metadata.get("python_version"),
            "model_filename": metadata.get("model_filename"),
            "model_sha256": metadata.get("model_sha256"),
            "model_input_resolution": metadata.get(
                "model_input_resolution"
            ),
            "model_precision": metadata.get("model_precision"),
            "inference_threads": metadata.get("inference_threads"),
            "confidence_threshold": metadata.get("confidence_threshold"),
            "nms_threshold": metadata.get("nms_threshold"),
            "camera_resolution": metadata.get("camera_resolution"),
            "jpeg_quality": metadata.get("jpeg_quality"),
            "monitoring_config": json.dumps(
                metadata.get("monitoring_config", {}),
                sort_keys=True,
            ),
            "experiment_duration_seconds": metadata.get(
                "experiment_duration_seconds"
            ),
            "dataset_version": metadata.get("dataset_version"),
            "configuration_snapshot": json.dumps(
                metadata,
                sort_keys=True,
            ),
            "result_associations": json.dumps(
                self.result_associations,
                sort_keys=True,
            ),
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ExperimentManifest":
        metadata = json.loads(payload.get("configuration_snapshot", "{}"))
        result_associations = json.loads(
            payload.get("result_associations", "[]")
        )
        return cls(
            experiment_id=payload["experiment_id"],
            session_id=payload["session_id"],
            started_at=float(payload["started_at"]),
            stopped_at=(
                float(payload["stopped_at"])
                if payload.get("stopped_at") is not None
                else None
            ),
            duration_seconds=(
                float(payload["duration_seconds"])
                if payload.get("duration_seconds") is not None
                else None
            ),
            metadata=metadata,
            result_associations=result_associations,
        )


class ExperimentManager:
    def __init__(self, config: ExperimentManagerConfig) -> None:
        self.config = config
        self._manifests: Dict[str, ExperimentManifest] = {}
        self._active: Dict[str, ExperimentManifest] = {}
        os.makedirs(self.config.output_dir, exist_ok=True)

    def start(
        self,
        experiment_id: str,
        session_id: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
        model_path: Optional[str] = None,
    ) -> ExperimentManifest:
        if not experiment_id:
            raise ValueError("experiment_id cannot be empty")
        session_id = session_id or str(uuid.uuid4())
        metadata = dict(config or {})
        if self.config.auto_capture_system:
            captured = capture_system_metadata()
            for key, value in captured.items():
                metadata.setdefault(key, value)
        if model_path:
            metadata.setdefault(
                "model_filename",
                os.path.basename(model_path),
            )
            metadata.setdefault(
                "model_sha256",
                sha256_file(model_path),
            )
        manifest = ExperimentManifest(
            experiment_id=experiment_id,
            session_id=session_id,
            started_at=time.time(),
            stopped_at=None,
            duration_seconds=None,
            metadata=metadata,
            result_associations=[],
        )
        self._manifests[session_id] = manifest
        self._active[session_id] = manifest
        self._save()
        return manifest

    def stop(
        self,
        session_id: str,
        result_paths: Optional[List[Dict[str, Any]]] = None,
    ) -> ExperimentManifest:
        manifest = self._active.get(session_id)
        if manifest is None:
            raise KeyError("session is not active: %s" % session_id)
        stopped_at = time.time()
        associations = list(manifest.result_associations)
        for result in result_paths or []:
            associations.append(dict(result))
        stopped = ExperimentManifest(
            experiment_id=manifest.experiment_id,
            session_id=manifest.session_id,
            started_at=manifest.started_at,
            stopped_at=stopped_at,
            duration_seconds=max(
                stopped_at - manifest.started_at,
                0,
            ),
            metadata=manifest.metadata,
            result_associations=associations,
        )
        self._manifests[session_id] = stopped
        self._active.pop(session_id, None)
        self._save()
        return stopped

    def associate_result(
        self,
        session_id: str,
        result_path: str,
        result_type: str,
    ) -> ExperimentManifest:
        manifest = self._manifests.get(session_id)
        if manifest is None:
            raise KeyError("session not found: %s" % session_id)
        associations = list(manifest.result_associations)
        associations.append(
            {
                "result_type": result_type,
                "result_path": result_path,
                "associated_at": time.time(),
            }
        )
        updated = ExperimentManifest(
            experiment_id=manifest.experiment_id,
            session_id=manifest.session_id,
            started_at=manifest.started_at,
            stopped_at=manifest.stopped_at,
            duration_seconds=manifest.duration_seconds,
            metadata=manifest.metadata,
            result_associations=associations,
        )
        self._manifests[session_id] = updated
        if session_id in self._active:
            self._active[session_id] = updated
        self._save()
        return updated

    def load_manifest(self, session_id: str) -> ExperimentManifest:
        path = os.path.join(
            self.config.output_dir,
            "%s.json" % session_id,
        )
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return ExperimentManifest.from_dict(payload)

    def _save(self) -> None:
        for manifest in self._manifests.values():
            path = os.path.join(
                self.config.output_dir,
                "%s.json" % manifest.session_id,
            )
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(
                    manifest.to_dict(),
                    handle,
                    sort_keys=True,
                    indent=2,
                )
        self._write_csv()
        self._write_sqlite()

    def _write_csv(self) -> None:
        path = os.path.join(
            self.config.output_dir,
            self.config.csv_filename,
        )
        manifests = sorted(
            self._manifests.values(),
            key=lambda manifest: manifest.started_at,
        )
        if not manifests:
            return
        header = list(manifests[0].to_dict().keys())
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            for manifest in manifests:
                writer.writerow(manifest.to_dict())

    def _write_sqlite(self) -> None:
        path = os.path.join(
            self.config.output_dir,
            self.config.sqlite_filename,
        )
        connection = sqlite3.connect(path)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS experiments (
                session_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                started_at REAL NOT NULL,
                started_at_iso TEXT,
                stopped_at REAL,
                stopped_at_iso TEXT,
                duration_seconds REAL,
                device_model TEXT,
                cpu TEXT,
                ram_bytes INTEGER,
                operating_system TEXT,
                kernel_version TEXT,
                compiler_version TEXT,
                cmake_version TEXT,
                ncnn_version TEXT,
                opencv_version TEXT,
                python_version TEXT,
                model_filename TEXT,
                model_sha256 TEXT,
                model_input_resolution TEXT,
                model_precision TEXT,
                inference_threads INTEGER,
                confidence_threshold REAL,
                nms_threshold REAL,
                camera_resolution TEXT,
                jpeg_quality INTEGER,
                monitoring_config TEXT,
                experiment_duration_seconds REAL,
                dataset_version TEXT,
                configuration_snapshot TEXT,
                result_associations TEXT
            )
            """
        )
        connection.execute(
            "DELETE FROM experiments"
        )
        rows = []
        for manifest in self._manifests.values():
            payload = manifest.to_dict()
            rows.append(
                tuple(payload[key] for key in EXPERIMENT_COLUMNS)
            )
        connection.executemany(
            """
            INSERT INTO experiments (
                session_id,
                experiment_id,
                started_at,
                started_at_iso,
                stopped_at,
                stopped_at_iso,
                duration_seconds,
                device_model,
                cpu,
                ram_bytes,
                operating_system,
                kernel_version,
                compiler_version,
                cmake_version,
                ncnn_version,
                opencv_version,
                python_version,
                model_filename,
                model_sha256,
                model_input_resolution,
                model_precision,
                inference_threads,
                confidence_threshold,
                nms_threshold,
                camera_resolution,
                jpeg_quality,
                monitoring_config,
                experiment_duration_seconds,
                dataset_version,
                configuration_snapshot,
                result_associations
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            rows,
        )
        connection.commit()
        connection.close()


EXPERIMENT_COLUMNS = [
    "session_id",
    "experiment_id",
    "started_at",
    "started_at_iso",
    "stopped_at",
    "stopped_at_iso",
    "duration_seconds",
    "device_model",
    "cpu",
    "ram_bytes",
    "operating_system",
    "kernel_version",
    "compiler_version",
    "cmake_version",
    "ncnn_version",
    "opencv_version",
    "python_version",
    "model_filename",
    "model_sha256",
    "model_input_resolution",
    "model_precision",
    "inference_threads",
    "confidence_threshold",
    "nms_threshold",
    "camera_resolution",
    "jpeg_quality",
    "monitoring_config",
    "experiment_duration_seconds",
    "dataset_version",
    "configuration_snapshot",
    "result_associations",
]


def capture_system_metadata() -> Dict[str, Any]:
    metadata = {
        "device_model": platform.node() or platform.machine(),
        "cpu": platform.processor() or _read_cpu_model(),
        "ram_bytes": _read_ram_bytes(),
        "operating_system": platform.platform(),
        "kernel_version": platform.release(),
        "compiler_version": _run_version("c++", "--version"),
        "cmake_version": _run_version("cmake", "--version"),
        "ncnn_version": None,
        "opencv_version": _opencv_version(),
        "python_version": platform.python_version(),
    }
    return metadata


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_cpu_model() -> Optional[str]:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def _read_ram_bytes() -> Optional[int]:
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def _run_version(command: str, argument: str) -> Optional[str]:
    try:
        output = subprocess.check_output(
            [command, argument],
            stderr=subprocess.STDOUT,
            timeout=5,
        )
    except (
        OSError,
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
    ):
        return None
    return output.decode("utf-8", errors="replace").splitlines()[0]


def _opencv_version() -> Optional[str]:
    try:
        import cv2
    except ImportError:
        return None
    return getattr(cv2, "__version__", None)


def _iso_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(
        timestamp,
        timezone.utc,
    ).isoformat()
