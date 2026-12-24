"""Central DEFENDER experimental instrumentation launcher."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import uuid

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

from instrumentation.experiment_manager import (
    ExperimentManager,
    ExperimentManagerConfig,
)


@dataclass(frozen=True)
class ProfileConfig:
    name: str
    modules: tuple
    production: bool
    production_command: tuple
    production_port: int
    output_dir: str


MODULE_COMMANDS = {
    "camera_profiler": (
        "python3",
        "run_on_windows_to_test/live-cam.py",
        "--profile",
    ),
    "system_monitor": (
        "python3",
        "-m",
        "instrumentation.python.system_monitor",
    ),
    "network_monitor": (
        "python3",
        "-m",
        "instrumentation.python.network_monitor",
    ),
    "frame_flow_analyzer": (
        "python3",
        "-m",
        "instrumentation.python.frame_flow_analyzer",
    ),
}

SUPPORTED_MODULES = {
    "cpp_profiler",
    "camera_profiler",
    "system_monitor",
    "network_monitor",
    "frame_flow_analyzer",
    "accuracy_evaluator",
    "robustness_evaluator",
    "reliability_evaluator",
    "power_evaluator",
    "reporting",
    "experiment_manager",
}


def load_profiles(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if "profiles" not in payload:
        raise ValueError("profiles.yaml must contain a profiles object")
    return payload


def validate_profile(
    profile: ProfileConfig,
    payload: Dict[str, Any],
) -> None:
    unsupported = set(profile.modules) - SUPPORTED_MODULES
    if unsupported:
        raise ValueError(
            "unsupported modules: %s" % sorted(unsupported)
        )
    if profile.production and not profile.production_command:
        raise ValueError("production profile requires production_command")
    if profile.production_port < 1 or profile.production_port > 65535:
        raise ValueError("production_port must be valid")
    if not profile.output_dir:
        raise ValueError("output_dir cannot be empty")
    if "output_dir" not in payload:
        raise ValueError("profiles.yaml must contain output_dir")


class LaunchController:
    def __init__(
        self,
        profile_name: str,
        config_path: str,
        dry_run: bool = False,
    ) -> None:
        self.profile_name = profile_name
        self.config_path = config_path
        self.dry_run = dry_run
        self.payload = load_profiles(config_path)
        self.profile = self._parse_profile(profile_name)
        validate_profile(self.profile, self.payload)
        self.output_dir = self.profile.output_dir
        self.pid_file = os.path.join(
            self.output_dir,
            "defender-controller.pid",
        )
        self.processes: Dict[str, subprocess.Popen] = {}
        self.production_process: Optional[subprocess.Popen] = None
        self.started_production = False
        self.experiment_id = ""
        self.session_id = ""
        self.experiment_manager: Optional[ExperimentManager] = None
        self.manifest = None

    def _parse_profile(self, profile_name: str) -> ProfileConfig:
        profiles = self.payload["profiles"]
        if profile_name not in profiles:
            raise ValueError("unknown profile: %s" % profile_name)
        profile = profiles[profile_name]
        modules = tuple(profile.get("modules", []))
        production = bool(profile.get("production", True))
        command = tuple(
            profile.get(
                "production_command",
                self.payload.get("production_command", []),
            )
        )
        return ProfileConfig(
            name=profile_name,
            modules=modules,
            production=production,
            production_command=command,
            production_port=int(
                profile.get(
                    "production_port",
                    self.payload.get("production_port", 8888),
                )
            ),
            output_dir=self.payload.get(
                "output_dir",
                "instrumentation_output/launch",
            ),
        )

    def start(self) -> Dict[str, Any]:
        self._verify_output_dir()
        self._verify_dependencies()
        self._prevent_duplicate()
        self._assign_ids()
        self._start_production()
        self._start_modules()
        self._write_pid_file()
        self._write_summary()
        return self.summary()

    def stop(self) -> None:
        for name, process in self.processes.items():
            if process.poll() is None:
                process.terminate()
        for name, process in self.processes.items():
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        self.processes.clear()

        if self.started_production and self.production_process:
            if self.production_process.poll() is None:
                self.production_process.terminate()
                try:
                    self.production_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.production_process.kill()
                    self.production_process.wait(timeout=5)
            self.production_process = None
            self.started_production = False

        if self.experiment_manager and self.session_id:
            self.experiment_manager.stop(self.session_id)
        if os.path.exists(self.pid_file):
            os.remove(self.pid_file)

    def run(self) -> None:
        self.start()
        if self.dry_run:
            return
        try:
            while True:
                failed = [
                    name
                    for name, process in self.processes.items()
                    if process.poll() is not None
                ]
                if failed:
                    raise RuntimeError(
                        "instrumentation process terminated unexpectedly: %s"
                        % failed
                    )
                time.sleep(0.25)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def summary(self) -> Dict[str, Any]:
        return {
            "profile": self.profile_name,
            "experiment_id": self.experiment_id,
            "session_id": self.session_id,
            "production": self.profile.production,
            "production_started": self.started_production,
            "active_modules": list(self.profile.modules),
            "process_modules": sorted(self.processes.keys()),
            "output_dir": self.output_dir,
        }

    def _verify_output_dir(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)

    def _verify_dependencies(self) -> None:
        if self.dry_run:
            return
        if subprocess.call(
            ["python3", "--version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) != 0:
            raise RuntimeError("python3 is required")
        if "camera_profiler" in self.profile.modules:
            try:
                import cv2
            except ImportError as exc:
                raise RuntimeError(
                    "camera_profiler requires cv2"
                ) from exc

    def _prevent_duplicate(self) -> None:
        if not os.path.exists(self.pid_file):
            return
        try:
            with open(self.pid_file, "r", encoding="utf-8") as handle:
                pid = int(handle.read().strip())
        except (OSError, ValueError):
            os.remove(self.pid_file)
            return
        if _pid_alive(pid):
            raise RuntimeError(
                "DEFENDER controller already running with pid %d" % pid
            )
        os.remove(self.pid_file)

    def _assign_ids(self) -> None:
        self.experiment_id = (
            self.payload.get("experiment_id")
            or "defender-%d" % int(time.time())
        )
        self.session_id = (
            self.payload.get("session_id")
            or str(uuid.uuid4())
        )
        if self.dry_run:
            return
        self.experiment_manager = ExperimentManager(
            ExperimentManagerConfig(output_dir=self.output_dir)
        )
        self.manifest = self.experiment_manager.start(
            self.experiment_id,
            session_id=self.session_id,
            config={
                "monitoring_config": {
                    "profile": self.profile_name,
                    "modules": list(self.profile.modules),
                },
                "experiment_duration_seconds": self.payload.get(
                    "experiment_duration_seconds"
                ),
                "dataset_version": self.payload.get("dataset_version"),
            },
        )

    def _start_production(self) -> None:
        if not self.profile.production or self.dry_run:
            return
        if _port_open(self.profile.production_port):
            return
        self.production_process = subprocess.Popen(
            list(self.profile.production_command),
            cwd=self.payload.get("repository_root", os.getcwd()),
        )
        self.started_production = True

    def _start_modules(self) -> None:
        if self.dry_run:
            return
        env = os.environ.copy()
        env.update(
            {
                "DEFENDER_TELEMETRY_ENABLED": "1",
                "DEFENDER_TELEMETRY_EXPERIMENT_ID": self.experiment_id,
                "DEFENDER_TELEMETRY_SESSION_ID": self.session_id,
                "DEFENDER_TELEMETRY_FORMATS": "both",
                "DEFENDER_TELEMETRY_CSV_PATH": os.path.join(
                    self.output_dir,
                    "telemetry.csv",
                ),
                "DEFENDER_TELEMETRY_SQLITE_PATH": os.path.join(
                    self.output_dir,
                    "telemetry.sqlite",
                ),
                "DEFENDER_TELEMETRY_FAILURE_LOG_PATH": os.path.join(
                    self.output_dir,
                    "collector_failures.jsonl",
                ),
            }
        )
        for module in self.profile.modules:
            if module in MODULE_COMMANDS:
                env_key = {
                    "camera_profiler": "DEFENDER_CAMERA_PROFILER_ENABLED",
                    "system_monitor": "DEFENDER_SYSTEM_MONITOR_ENABLED",
                    "network_monitor": "DEFENDER_NETWORK_MONITOR_ENABLED",
                    "frame_flow_analyzer": "DEFENDER_FRAME_FLOW_ENABLED",
                }[module]
                module_env = env.copy()
                module_env[env_key] = "1"
                process = subprocess.Popen(
                    list(MODULE_COMMANDS[module]),
                    cwd=self.payload.get("repository_root", os.getcwd()),
                    env=module_env,
                )
                self.processes[module] = process

    def _write_pid_file(self) -> None:
        if self.dry_run:
            return
        with open(self.pid_file, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))

    def _write_summary(self) -> None:
        path = os.path.join(self.output_dir, "active_modules.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.summary(), handle, indent=2, sort_keys=True)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _port_open(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.2)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    finally:
        sock.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DEFENDER experimental instrumentation launcher"
    )
    parser.add_argument("--profile", required=True)
    parser.add_argument(
        "--config",
        default="launch/profiles.yaml",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    controller = LaunchController(
        args.profile,
        args.config,
        dry_run=args.dry_run,
    )
    controller.run()


if __name__ == "__main__":
    main()
