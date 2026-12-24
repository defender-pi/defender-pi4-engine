import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from launch.controller import (
    LaunchController,
    load_profiles,
    validate_profile,
)


class LaunchControllerTests(unittest.TestCase):
    def make_config(self, directory):
        source = Path("launch/profiles.yaml")
        payload = json.loads(source.read_text(encoding="utf-8"))
        payload["output_dir"] = str(Path(directory) / "launch")
        path = Path(directory) / "profiles.yaml"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def test_all_profiles_load_and_validate(self):
        payload = load_profiles("launch/profiles.yaml")
        expected = {
            "normal",
            "lightweight",
            "performance",
            "accuracy",
            "endurance",
            "full_research",
        }
        self.assertEqual(set(payload["profiles"]), expected)
        for name in expected:
            controller = LaunchController(
                name,
                "launch/profiles.yaml",
                dry_run=True,
            )
            validate_profile(controller.profile, payload)

        normal = LaunchController(
            "normal",
            "launch/profiles.yaml",
            dry_run=True,
        )
        self.assertEqual(normal.profile.modules, ())

        lightweight = LaunchController(
            "lightweight",
            "launch/profiles.yaml",
            dry_run=True,
        )
        self.assertIn("cpp_profiler", lightweight.profile.modules)
        self.assertIn("camera_profiler", lightweight.profile.modules)

        performance = LaunchController(
            "performance",
            "launch/profiles.yaml",
            dry_run=True,
        )
        self.assertIn("frame_flow_analyzer", performance.profile.modules)

        full = LaunchController(
            "full_research",
            "launch/profiles.yaml",
            dry_run=True,
        )
        self.assertIn("accuracy_evaluator", full.profile.modules)
        self.assertIn("reporting", full.profile.modules)

    def test_dry_run_start_and_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            controller = LaunchController(
                "lightweight",
                config,
                dry_run=True,
            )
            summary = controller.start()
            self.assertEqual(summary["profile"], "lightweight")
            self.assertTrue(summary["experiment_id"])
            self.assertTrue(summary["session_id"])
            self.assertIn("camera_profiler", summary["active_modules"])
            controller.stop()

    def test_dry_run_run_returns_immediately(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            controller = LaunchController(
                "normal",
                config,
                dry_run=True,
            )
            controller.run()
            self.assertEqual(controller.summary()["profile"], "normal")

    def test_duplicate_pid_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.make_config(directory)
            controller = LaunchController(
                "normal",
                config,
                dry_run=True,
            )
            os.makedirs(controller.output_dir, exist_ok=True)
            with open(controller.pid_file, "w", encoding="utf-8") as handle:
                handle.write("12345")
            with patch(
                "launch.controller._pid_alive",
                return_value=True,
            ):
                with self.assertRaises(RuntimeError):
                    controller._prevent_duplicate()

    def test_defender_shell_script_exists(self):
        self.assertTrue(Path("launch/defender.sh").exists())
        self.assertTrue(Path("launch/profiles.yaml").exists())


if __name__ == "__main__":
    unittest.main()
