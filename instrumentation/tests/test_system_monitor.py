import csv
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.python.system_monitor import (
    SystemMonitor,
    SystemMonitorConfig,
)
from instrumentation.telemetry import TelemetryCollector


class SystemMonitorTests(unittest.TestCase):
    def make_fake_root(self, directory):
        root = Path(directory)
        proc = root / "proc"
        sys = root / "sys"
        pid = proc / "123"
        fd = pid / "fd"
        fd.mkdir(parents=True)
        (fd / "0").touch()
        (fd / "1").touch()

        (proc / "stat").write_text(
            "cpu 100 0 50 800 50 0 0 0 0 0\n"
            "cpu0 50 0 25 400 25 0 0 0 0 0\n"
            "cpu1 50 0 25 400 25 0 0 0 0 0\n"
            "btime 1000\n",
            encoding="utf-8",
        )
        (proc / "loadavg").write_text(
            "0.10 0.20 0.30 1/100 123\n",
            encoding="utf-8",
        )
        (proc / "meminfo").write_text(
            "MemTotal: 100000 kB\n"
            "MemAvailable: 60000 kB\n",
            encoding="utf-8",
        )
        (pid / "stat").write_text(
            "123 (python) R 0 0 0 0 0 0 0 0 0 0 "
            "10 20 0 0 0 0 0 0 1000 0 0 0\n",
            encoding="utf-8",
        )
        (pid / "status").write_text(
            "State:\tS (sleeping)\n"
            "VmRSS:\t1000 kB\n"
            "VmSize:\t2000 kB\n"
            "VmHWM:\t1200 kB\n"
            "Threads:\t3\n",
            encoding="utf-8",
        )

        thermal = sys / "class/thermal/thermal_zone0"
        thermal.mkdir(parents=True)
        (thermal / "temp").write_text("45000\n", encoding="utf-8")
        (thermal / "type").write_text("cpu-thermal\n", encoding="utf-8")

        cooling = sys / "class/thermal/cooling_device0"
        cooling.mkdir(parents=True)
        (cooling / "cur_state").write_text("1\n", encoding="utf-8")
        (cooling / "max_state").write_text("3\n", encoding="utf-8")

        freq = sys / "devices/system/cpu/cpu0/cpufreq"
        freq.mkdir(parents=True)
        (freq / "scaling_cur_freq").write_text(
            "1500000\n", encoding="utf-8"
        )

        throttling = sys / "throttled"
        throttling.write_text(
            "0x0\n", encoding="utf-8"
        )
        return proc, sys, throttling

    def make_telemetry(self, directory, enabled=True):
        return TelemetryCollector(
            TelemetryConfig(
                enabled=enabled,
                experiment_id="system-test",
                session_id="system-session",
                queue_capacity=4096,
                batch_size=64,
                flush_interval_seconds=0.01,
                output_formats=("csv",),
                csv_path=str(Path(directory) / "telemetry.csv"),
                sqlite_path=str(Path(directory) / "telemetry.sqlite"),
                failure_log_path=str(Path(directory) / "failures.jsonl"),
            )
        )

    def test_collects_linux_system_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            proc, sys, throttling = self.make_fake_root(directory)
            telemetry = self.make_telemetry(directory)
            monitor = SystemMonitor(
                SystemMonitorConfig(
                    enabled=True,
                    interval_seconds=0.01,
                    pid=123,
                    proc_root=str(proc),
                    sys_root=str(sys),
                    throttling_path=str(throttling),
                    ticks_per_second=100,
                ),
                telemetry,
            )
            monitor.start()
            time.sleep(0.02)
            (proc / "stat").write_text(
                "cpu 110 0 55 850 55 0 0 0 0 0\n"
                "cpu0 55 0 27 425 27 0 0 0 0 0\n"
                "cpu1 55 0 27 425 27 0 0 0 0 0\n"
                "btime 1000\n",
                encoding="utf-8",
            )
            (proc / "123/stat").write_text(
                "123 (python) R 0 0 0 0 0 0 0 0 0 0 "
                "11 21 0 0 0 0 0 0 1000 0 0 0\n",
                encoding="utf-8",
            )
            time.sleep(0.20)
            monitor.stop()

            self.assertGreaterEqual(monitor.stats()["sample_count"], 2)
            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            names = {row["metric_name"] for row in rows}
            expected = {
                "cpu_utilization_percent",
                "cpu_core_0_utilization_percent",
                "cpu_core_0_frequency_mhz",
                "load_average_1m",
                "memory_total_bytes",
                "memory_available_bytes",
                "memory_used_bytes",
                "process_cpu_utilization_percent",
                "process_cpu_time_seconds",
                "process_uptime_seconds",
                "process_rss_bytes",
                "process_virtual_memory_bytes",
                "process_peak_rss_bytes",
                "process_thread_count",
                "process_fd_count",
                "process_state_code",
                "thermal_zone0_temperature_celsius",
                "cooling_device0_current_state",
                "cooling_device0_max_state",
                "raspberry_pi_throttled_flags",
            }
            self.assertTrue(expected.issubset(names))

    def test_unavailable_metrics_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / "missing_proc"
            sys = root / "missing_sys"
            telemetry = self.make_telemetry(directory)
            monitor = SystemMonitor(
                SystemMonitorConfig(
                    enabled=True,
                    interval_seconds=0.01,
                    pid=999,
                    proc_root=str(proc),
                    sys_root=str(sys),
                ),
                telemetry,
            )
            monitor.start()
            time.sleep(0.03)
            monitor.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            unavailable = {
                row["metric_name"]: float(row["metric_value"])
                for row in rows
                if row["metric_name"].endswith("_unavailable")
            }
            self.assertEqual(
                unavailable["cpu_utilization_unavailable"], 1
            )
            self.assertEqual(
                unavailable["process_rss_unavailable"], 1
            )
            self.assertEqual(
                unavailable["thermal_temperature_unavailable"], 1
            )
            self.assertEqual(
                unavailable["raspberry_pi_throttled_flags_unavailable"],
                1,
            )

    def test_disabled_mode_has_no_worker_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory, enabled=False)
            monitor = SystemMonitor(
                SystemMonitorConfig(enabled=False),
                telemetry,
            )
            monitor.start()
            monitor.collect_once()
            monitor.stop()
            self.assertEqual(monitor.stats()["sample_count"], 0)
            self.assertFalse(Path(telemetry.config.csv_path).exists())

    def test_overhead_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            proc, sys, throttling = self.make_fake_root(directory)
            telemetry = self.make_telemetry(directory)
            monitor = SystemMonitor(
                SystemMonitorConfig(
                    enabled=True,
                    interval_seconds=1,
                    pid=123,
                    proc_root=str(proc),
                    sys_root=str(sys),
                    throttling_path=str(throttling),
                    ticks_per_second=100,
                ),
                telemetry,
            )
            telemetry.start()
            tracemalloc.start()
            start = time.perf_counter()
            for _ in range(100):
                monitor.collect_once()
            elapsed = time.perf_counter() - start
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            telemetry.stop()

            self.assertLess(elapsed, 3.0)
            self.assertLess(peak_bytes, 16 * 1024 * 1024)
            print(
                "system monitor overhead: elapsed=%.6fs peak=%d bytes"
                % (elapsed, peak_bytes)
            )


if __name__ == "__main__":
    unittest.main()
