"""Standalone Linux/Raspberry Pi system resource monitor."""

from dataclasses import dataclass, replace
from typing import Any, Dict, Optional, Tuple
import glob
import os
import threading
import time

from instrumentation.config import TelemetryConfig
from instrumentation.telemetry import MetricType, TelemetryCollector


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
class SystemMonitorConfig:
    enabled: bool = False
    interval_seconds: float = 1.0
    pid: Optional[int] = None
    proc_root: str = "/proc"
    sys_root: str = "/sys"
    throttling_path: str = ""
    ticks_per_second: int = 100
    experiment_id: str = "defender"
    session_id: str = ""
    component: str = "system-monitor"
    measurement_source: str = "/proc"

    def __post_init__(self) -> None:
        if self.interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        if self.ticks_per_second <= 0:
            raise ValueError("ticks_per_second must be positive")

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "SystemMonitorConfig":
        env_enabled = _parse_bool(
            os.getenv("DEFENDER_SYSTEM_MONITOR_ENABLED"), False
        )
        enabled_value = env_enabled or enabled is True
        pid_value = os.getenv("DEFENDER_SYSTEM_MONITOR_PID")
        ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        return cls(
            enabled=enabled_value,
            interval_seconds=float(
                os.getenv(
                    "DEFENDER_SYSTEM_MONITOR_INTERVAL_SECONDS", "1.0"
                )
            ),
            pid=int(pid_value) if pid_value else None,
            proc_root=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_PROC_ROOT", "/proc"
            ),
            sys_root=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_SYS_ROOT", "/sys"
            ),
            throttling_path=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_THROTTLING_PATH", ""
            ),
            ticks_per_second=int(
                os.getenv(
                    "DEFENDER_SYSTEM_MONITOR_TICKS_PER_SECOND",
                    str(ticks),
                )
            ),
            experiment_id=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_EXPERIMENT_ID", "defender"
            ),
            session_id=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_SESSION_ID", ""
            ),
            component=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_COMPONENT", "system-monitor"
            ),
            measurement_source=os.getenv(
                "DEFENDER_SYSTEM_MONITOR_SOURCE", "/proc"
            ),
        )


class SystemMonitor:
    def __init__(
        self,
        config: SystemMonitorConfig,
        telemetry: TelemetryCollector,
    ) -> None:
        self.config = config
        self.telemetry = telemetry
        self._pid = config.pid or os.getpid()
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._started = False
        self._sample_count = 0
        self._unavailable_count = 0
        self._cpu_previous: Dict[str, Tuple[int, int]] = {}
        self._process_previous_ticks: Optional[int] = None
        self._process_previous_time: Optional[float] = None
        self._unavailable_emitted = set()

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "SystemMonitor":
        monitor_config = SystemMonitorConfig.from_env(enabled)
        telemetry_config = TelemetryConfig.from_env()
        telemetry_config = replace(
            telemetry_config,
            enabled=monitor_config.enabled,
            experiment_id=monitor_config.experiment_id,
            session_id=(
                monitor_config.session_id or telemetry_config.session_id
            ),
        )
        return cls(monitor_config, TelemetryCollector(telemetry_config))

    def start(self) -> None:
        if not self.config.enabled or self._thread is not None:
            return
        self.telemetry.start()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="defender-system-monitor",
            daemon=False,
        )
        self._started = True
        self._thread.start()

    def stop(self) -> None:
        if not self.config.enabled or self._thread is None:
            return
        assert self._stop_event is not None
        self._stop_event.set()
        self._thread.join()
        self._thread = None
        self._stop_event = None
        self.telemetry.stop()
        self._started = False

    def collect_once(self) -> None:
        if not self.config.enabled:
            return
        self._sample_count += 1
        self._collect_cpu()
        self._collect_memory()
        self._collect_process()
        self._collect_thermal()
        self._collect_throttling()

    def _run(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            self.collect_once()
            if self._stop_event.wait(self.config.interval_seconds):
                break

    def _collect_cpu(self) -> None:
        proc_stat = self._read_proc_stat()
        if proc_stat is None:
            self._emit_unavailable(
                "cpu_utilization",
                os.path.join(self.config.proc_root, "stat"),
            )
            self._emit_unavailable(
                "cpu_frequency",
                os.path.join(self.config.sys_root, "devices/system/cpu"),
            )
            self._emit_unavailable(
                "load_average",
                os.path.join(self.config.proc_root, "loadavg"),
            )
            return

        overall, cores, _ = proc_stat
        now = time.monotonic()
        previous = self._cpu_previous.get("cpu")
        if previous is None:
            self._emit_unavailable(
                "cpu_utilization",
                os.path.join(self.config.proc_root, "stat"),
            )
        else:
            delta_total = overall[0] - previous[0]
            delta_idle = overall[1] - previous[1]
            if delta_total > 0:
                utilization = (
                    (delta_total - delta_idle) / delta_total * 100.0
                )
                self._emit_gauge(
                    "cpu_utilization_percent",
                    utilization,
                    "percent",
                    os.path.join(self.config.proc_root, "stat"),
                )
            else:
                self._emit_unavailable(
                    "cpu_utilization",
                    os.path.join(self.config.proc_root, "stat"),
                )
        self._cpu_previous["cpu"] = overall

        for core_index, core_ticks in cores.items():
            key = "cpu%d" % core_index
            previous = self._cpu_previous.get(key)
            if previous is None:
                self._emit_unavailable(
                    "cpu_core_%d_utilization" % core_index,
                    os.path.join(self.config.proc_root, "stat"),
                )
            else:
                delta_total = core_ticks[0] - previous[0]
                delta_idle = core_ticks[1] - previous[1]
                if delta_total > 0:
                    utilization = (
                        (delta_total - delta_idle) / delta_total * 100.0
                    )
                    self._emit_gauge(
                        "cpu_core_%d_utilization_percent" % core_index,
                        utilization,
                        "percent",
                        os.path.join(self.config.proc_root, "stat"),
                    )
                else:
                    self._emit_unavailable(
                        "cpu_core_%d_utilization" % core_index,
                        os.path.join(self.config.proc_root, "stat"),
                    )
            self._cpu_previous[key] = core_ticks

        self._collect_cpu_frequency()
        self._collect_load_average()

    def _collect_cpu_frequency(self) -> None:
        pattern = os.path.join(
            self.config.sys_root,
            "devices/system/cpu/cpu*/cpufreq/scaling_cur_freq",
        )
        paths = sorted(glob.glob(pattern))
        if not paths:
            pattern = os.path.join(
                self.config.sys_root,
                "devices/system/cpu/cpu*/cpufreq/cpuinfo_cur_freq",
            )
            paths = sorted(glob.glob(pattern))
        if not paths:
            self._emit_unavailable(
                "cpu_frequency",
                os.path.join(
                    self.config.sys_root,
                    "devices/system/cpu",
                ),
            )
            return

        for path in paths:
            text = self._read_text(path)
            if text is None:
                continue
            try:
                frequency_khz = int(text.strip())
            except ValueError:
                continue
            cpu_name = os.path.basename(os.path.dirname(
                os.path.dirname(path)
            ))
            cpu_index = cpu_name.replace("cpu", "")
            self._emit_gauge(
                "cpu_core_%s_frequency_mhz" % cpu_index,
                frequency_khz / 1000.0,
                "MHz",
                path,
            )

    def _collect_load_average(self) -> None:
        loadavg = self._read_loadavg()
        if loadavg is None:
            self._emit_unavailable(
                "load_average",
                os.path.join(self.config.proc_root, "loadavg"),
            )
            return
        for name, value in zip(
            ("load_average_1m", "load_average_5m", "load_average_15m"),
            loadavg,
        ):
            self._emit_gauge(
                name,
                value,
                "load",
                os.path.join(self.config.proc_root, "loadavg"),
            )

    def _collect_memory(self) -> None:
        meminfo = self._read_meminfo()
        if meminfo is None:
            self._emit_unavailable(
                "memory",
                os.path.join(self.config.proc_root, "meminfo"),
            )
            return
        total = meminfo.get("MemTotal")
        available = meminfo.get("MemAvailable")
        if available is None:
            available = (
                meminfo.get("MemFree", 0)
                + meminfo.get("Buffers", 0)
                + meminfo.get("Cached", 0)
            )
        if total is None:
            self._emit_unavailable(
                "memory_total",
                os.path.join(self.config.proc_root, "meminfo"),
            )
            return
        if available is None:
            self._emit_unavailable(
                "memory_available",
                os.path.join(self.config.proc_root, "meminfo"),
            )
            return

        total_bytes = total * 1024
        available_bytes = available * 1024
        source = os.path.join(self.config.proc_root, "meminfo")
        self._emit_gauge(
            "memory_total_bytes", total_bytes, "bytes", source
        )
        self._emit_gauge(
            "memory_available_bytes", available_bytes, "bytes", source
        )
        self._emit_gauge(
            "memory_used_bytes",
            max(total_bytes - available_bytes, 0),
            "bytes",
            source,
        )

    def _collect_process(self) -> None:
        proc_path = os.path.join(
            self.config.proc_root, str(self._pid)
        )
        process_stat = self._read_process_stat(
            os.path.join(proc_path, "stat")
        )
        status = self._read_status(os.path.join(proc_path, "status"))
        now = time.monotonic()

        if process_stat is None:
            self._emit_unavailable(
                "process_cpu_utilization",
                os.path.join(proc_path, "stat"),
            )
            self._emit_unavailable(
                "process_cpu_time",
                os.path.join(proc_path, "stat"),
            )
            self._emit_unavailable(
                "process_uptime",
                os.path.join(proc_path, "stat"),
            )
        else:
            _, utime, stime, start_ticks = process_stat
            process_ticks = utime + stime
            cpu_time = process_ticks / self.config.ticks_per_second
            self._emit_counter(
                "process_cpu_time_seconds",
                cpu_time,
                "seconds",
                os.path.join(proc_path, "stat"),
            )
            if self._process_previous_ticks is None:
                self._emit_unavailable(
                    "process_cpu_utilization",
                    os.path.join(proc_path, "stat"),
                )
            else:
                elapsed = now - self._process_previous_time
                delta_ticks = process_ticks - self._process_previous_ticks
                if elapsed > 0:
                    utilization = (
                        delta_ticks
                        / self.config.ticks_per_second
                        / elapsed
                        * 100.0
                    )
                    self._emit_gauge(
                        "process_cpu_utilization_percent",
                        utilization,
                        "percent",
                        os.path.join(proc_path, "stat"),
                    )
            self._process_previous_ticks = process_ticks
            self._process_previous_time = now

            btime = self._read_btime()
            if btime is None:
                self._emit_unavailable(
                    "process_uptime",
                    os.path.join(self.config.proc_root, "stat"),
                )
            else:
                start_epoch = (
                    btime + start_ticks / self.config.ticks_per_second
                )
                self._emit_gauge(
                    "process_uptime_seconds",
                    max(time.time() - start_epoch, 0),
                    "seconds",
                    os.path.join(proc_path, "stat"),
                )

        if status is None:
            for metric_name in (
                "process_rss",
                "process_virtual_memory",
                "process_peak_rss",
                "process_thread_count",
                "process_state",
            ):
                self._emit_unavailable(
                    metric_name,
                    os.path.join(proc_path, "status"),
                )
        else:
            source = os.path.join(proc_path, "status")
            rss_kb = status.get("VmRSS")
            vm_kb = status.get("VmSize")
            peak_kb = status.get("VmHWM")
            threads = status.get("Threads")
            state = status.get("State")
            if rss_kb is not None:
                self._emit_gauge(
                    "process_rss_bytes",
                    rss_kb * 1024,
                    "bytes",
                    source,
                )
            else:
                self._emit_unavailable("process_rss", source)
            if vm_kb is not None:
                self._emit_gauge(
                    "process_virtual_memory_bytes",
                    vm_kb * 1024,
                    "bytes",
                    source,
                )
            else:
                self._emit_unavailable(
                    "process_virtual_memory", source
                )
            if peak_kb is not None:
                self._emit_gauge(
                    "process_peak_rss_bytes",
                    peak_kb * 1024,
                    "bytes",
                    source,
                )
            else:
                self._emit_unavailable("process_peak_rss", source)
            if threads is not None:
                self._emit_gauge(
                    "process_thread_count",
                    threads,
                    "count",
                    source,
                )
            else:
                self._emit_unavailable("process_thread_count", source)
            if state is not None:
                state_code = {
                    "R": 1,
                    "S": 2,
                    "D": 3,
                    "Z": 4,
                    "T": 5,
                    "t": 6,
                    "X": 7,
                    "I": 8,
                }.get(state.split()[0])
                if state_code is None:
                    self._emit_unavailable("process_state", source)
                else:
                    self._emit_gauge(
                        "process_state_code",
                        state_code,
                        "code",
                        source,
                    )
            else:
                self._emit_unavailable("process_state", source)

        fd_path = os.path.join(proc_path, "fd")
        try:
            fd_count = len(os.listdir(fd_path))
        except OSError:
            fd_count = None
        if fd_count is None:
            self._emit_unavailable("process_fd_count", fd_path)
        else:
            self._emit_gauge(
                "process_fd_count",
                fd_count,
                "count",
                fd_path,
            )

    def _collect_thermal(self) -> None:
        zone_pattern = os.path.join(
            self.config.sys_root,
            "class/thermal/thermal_zone*/temp",
        )
        zone_paths = sorted(glob.glob(zone_pattern))
        if not zone_paths:
            self._emit_unavailable(
                "thermal_temperature",
                os.path.join(
                    self.config.sys_root,
                    "class/thermal",
                ),
            )
        for path in zone_paths:
            text = self._read_text(path)
            if text is None:
                continue
            try:
                temperature = int(text.strip()) / 1000.0
            except ValueError:
                continue
            zone_name = os.path.basename(os.path.dirname(path))
            self._emit_gauge(
                "%s_temperature_celsius" % zone_name,
                temperature,
                "celsius",
                path,
            )

        cooling_pattern = os.path.join(
            self.config.sys_root,
            "class/thermal/cooling_device*/cur_state",
        )
        cooling_paths = sorted(glob.glob(cooling_pattern))
        if not cooling_paths:
            self._emit_unavailable(
                "cooling_devices",
                os.path.join(
                    self.config.sys_root,
                    "class/thermal",
                ),
            )
        for path in cooling_paths:
            current = self._read_text(path)
            maximum = self._read_text(
                os.path.join(os.path.dirname(path), "max_state")
            )
            if current is None or maximum is None:
                continue
            try:
                current_value = int(current.strip())
                maximum_value = int(maximum.strip())
            except ValueError:
                continue
            device_name = os.path.basename(os.path.dirname(path))
            self._emit_gauge(
                "%s_current_state" % device_name,
                current_value,
                "state",
                path,
            )
            self._emit_gauge(
                "%s_max_state" % device_name,
                maximum_value,
                "state",
                os.path.join(os.path.dirname(path), "max_state"),
            )

    def _collect_throttling(self) -> None:
        path = self.config.throttling_path or os.path.join(
            self.config.sys_root,
            "devices/platform/soc/soc:firmware/get_throttled",
        )
        text = self._read_text(path)
        if text is None:
            self._emit_unavailable(
                "raspberry_pi_throttled_flags",
                path,
            )
            return
        try:
            value = int(text.strip(), 16)
        except ValueError:
            self._emit_unavailable(
                "raspberry_pi_throttled_flags",
                path,
            )
            return
        self._emit_gauge(
            "raspberry_pi_throttled_flags",
            value,
            "flags",
            path,
        )

    def _read_proc_stat(self) -> Optional[
        Tuple[Tuple[int, int], Dict[int, Tuple[int, int]], Optional[int]]
    ]:
        text = self._read_text(os.path.join(self.config.proc_root, "stat"))
        if text is None:
            return None
        overall = None
        cores = {}
        btime = None
        try:
            for line in text.splitlines():
                fields = line.split()
                if not fields:
                    continue
                if fields[0] == "cpu":
                    ticks = [int(value) for value in fields[1:9]]
                    overall = (
                        sum(ticks),
                        ticks[3] + ticks[4],
                    )
                elif fields[0].startswith("cpu") and fields[0][3:].isdigit():
                    core_index = int(fields[0][3:])
                    ticks = [int(value) for value in fields[1:9]]
                    cores[core_index] = (
                        sum(ticks),
                        ticks[3] + ticks[4],
                    )
                elif fields[0] == "btime":
                    btime = int(fields[1])
        except (ValueError, IndexError):
            return None
        if overall is None:
            return None
        return overall, cores, btime

    def _read_process_stat(
        self,
        path: str,
    ) -> Optional[Tuple[str, int, int, int]]:
        text = self._read_text(path)
        if text is None:
            return None
        close_paren = text.rfind(")")
        if close_paren < 0:
            return None
        fields = text[close_paren + 2:].split()
        if len(fields) < 20:
            return None
        try:
            return (
                fields[0],
                int(fields[11]),
                int(fields[12]),
                int(fields[19]),
            )
        except (ValueError, IndexError):
            return None

    def _read_status(self, path: str) -> Optional[Dict[str, Any]]:
        text = self._read_text(path)
        if text is None:
            return None
        status = {}
        for line in text.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            value = value.strip()
            try:
                if key in ("VmRSS", "VmSize", "VmHWM"):
                    status[key] = int(value.split()[0])
                elif key == "Threads":
                    status[key] = int(value)
                elif key == "State":
                    status[key] = value
            except (ValueError, IndexError):
                continue
        return status

    def _read_meminfo(self) -> Optional[Dict[str, int]]:
        text = self._read_text(
            os.path.join(self.config.proc_root, "meminfo")
        )
        if text is None:
            return None
        values = {}
        for line in text.splitlines():
            fields = line.split()
            if len(fields) < 2:
                continue
            try:
                values[fields[0].rstrip(":")] = int(fields[1])
            except ValueError:
                continue
        return values

    def _read_loadavg(self) -> Optional[Tuple[float, float, float]]:
        text = self._read_text(
            os.path.join(self.config.proc_root, "loadavg")
        )
        if text is None:
            return None
        fields = text.split()
        if len(fields) < 3:
            return None
        try:
            return (
                float(fields[0]),
                float(fields[1]),
                float(fields[2]),
            )
        except ValueError:
            return None

    def _read_btime(self) -> Optional[int]:
        proc_stat = self._read_proc_stat()
        if proc_stat is None:
            return None
        return proc_stat[2]

    def _read_text(self, path: str) -> Optional[str]:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
        except (OSError, UnicodeError):
            return None

    def _emit_gauge(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        source: str,
    ) -> None:
        self.telemetry.record_gauge(
            metric_name,
            metric_value,
            metric_unit,
            component=self.config.component,
            measurement_source=source,
        )

    def _emit_counter(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        source: str,
    ) -> None:
        self.telemetry.record_counter(
            metric_name,
            metric_value,
            metric_unit,
            component=self.config.component,
            measurement_source=source,
        )

    def _emit_unavailable(
        self,
        metric_name: str,
        source: str,
    ) -> None:
        if metric_name in self._unavailable_emitted:
            return
        self._unavailable_emitted.add(metric_name)
        self._unavailable_count += 1
        self.telemetry.record_gauge(
            metric_name + "_unavailable",
            1,
            "boolean",
            component=self.config.component,
            measurement_source=source,
        )

    def stats(self) -> Dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "started": self._started,
            "thread_alive": (
                self._thread is not None and self._thread.is_alive()
            ),
            "sample_count": self._sample_count,
            "unavailable_count": self._unavailable_count,
            "telemetry": self.telemetry.stats(),
        }


def main() -> None:
    monitor = SystemMonitor.from_env(enabled=True)
    monitor.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        monitor.stop()


if __name__ == "__main__":
    main()
