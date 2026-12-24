import csv
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from instrumentation.experiment_manager import (
    ExperimentManager,
    ExperimentManagerConfig,
    capture_system_metadata,
)


class ExperimentManagerTests(unittest.TestCase):
    def test_start_stop_result_association_and_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "model.ncnn.bin"
            model_path.write_bytes(b"model-data")
            manager = ExperimentManager(
                ExperimentManagerConfig(output_dir=directory)
            )
            manifest = manager.start(
                "experiment-1",
                session_id="session-1",
                config={
                    "model_filename": "model.ncnn.bin",
                    "model_input_resolution": "416x416",
                    "model_precision": "FP32",
                    "inference_threads": 4,
                    "confidence_threshold": 0.25,
                    "nms_threshold": 0.45,
                    "camera_resolution": "416x416",
                    "jpeg_quality": 80,
                    "monitoring_config": {"cpu": True, "memory": True},
                    "experiment_duration_seconds": 60,
                    "dataset_version": "dataset-v1",
                    "ncnn_version": "1.0",
                },
                model_path=str(model_path),
            )
            manager.associate_result(
                "session-1",
                "result.csv",
                "csv",
            )
            stopped = manager.stop("session-1")

            self.assertEqual(stopped.experiment_id, "experiment-1")
            self.assertEqual(stopped.session_id, "session-1")
            self.assertIsNotNone(stopped.stopped_at)
            self.assertGreaterEqual(stopped.duration_seconds, 0)
            self.assertEqual(
                stopped.metadata["model_sha256"],
                hashlib.sha256(b"model-data").hexdigest(),
            )
            self.assertEqual(
                stopped.metadata["model_input_resolution"], "416x416"
            )
            self.assertEqual(
                stopped.result_associations[0]["result_type"], "csv"
            )

            json_path = Path(directory) / "session-1.json"
            self.assertTrue(json_path.exists())
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["session_id"], "session-1")
            self.assertEqual(payload["ncnn_version"], "1.0")

            with open(
                Path(directory) / "experiments.csv",
                newline="",
                encoding="utf-8",
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["session_id"], "session-1")

            connection = sqlite3.connect(
                Path(directory) / "experiments.sqlite"
            )
            row = connection.execute(
                "SELECT session_id, model_sha256, ncnn_version "
                "FROM experiments"
            ).fetchone()
            connection.close()
            self.assertEqual(row[0], "session-1")
            self.assertEqual(
                row[1],
                hashlib.sha256(b"model-data").hexdigest(),
            )
            self.assertEqual(row[2], "1.0")

    def test_repeated_runs_and_load_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = ExperimentManager(
                ExperimentManagerConfig(output_dir=directory)
            )
            manager.start(
                "experiment-repeat",
                session_id="session-a",
                config={"model_precision": "FP32"},
            )
            manager.stop("session-a")
            manager.start(
                "experiment-repeat",
                session_id="session-b",
                config={"model_precision": "FP16"},
            )
            manager.stop("session-b")

            loaded = manager.load_manifest("session-b")
            self.assertEqual(loaded.experiment_id, "experiment-repeat")
            self.assertEqual(
                loaded.metadata["model_precision"], "FP16"
            )

            with open(
                Path(directory) / "experiments.csv",
                newline="",
                encoding="utf-8",
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)

    def test_system_metadata_capture(self):
        metadata = capture_system_metadata()
        self.assertIn("device_model", metadata)
        self.assertIn("cpu", metadata)
        self.assertIn("ram_bytes", metadata)
        self.assertIn("operating_system", metadata)
        self.assertIn("kernel_version", metadata)
        self.assertIn("python_version", metadata)


if __name__ == "__main__":
    unittest.main()
