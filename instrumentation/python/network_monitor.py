"""Standalone network performance monitor for DEFENDER."""

from dataclasses import dataclass, replace
from typing import Any, Dict, Optional, Tuple
import csv
import os
import sqlite3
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
class NetworkMonitorConfig:
    enabled: bool = False
    interval_seconds: float = 1.0
    proc_root: str = "/proc"
    sys_root: str = "/sys"
    interface: str = ""
    remote_port: int = 8888
    local_port: int = 0
    source_path: str = "instrumentation_output/telemetry.csv"
    source_format: str = "csv"
    source_table: str = "telemetry"
    experiment_id: str = "defender"
    session_id: str = ""
    component: str = "network-monitor"
    measurement_source: str = "/proc/net"

    def __post_init__(self) -> None:
        if self.interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        if self.remote_port < 0 or self.remote_port > 65535:
            raise ValueError("remote_port must be valid")
        if self.local_port < 0 or self.local_port > 65535:
            raise ValueError("local_port must be valid")
        if self.source_format not in ("csv", "sqlite"):
            raise ValueError("source_format must be csv or sqlite")

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "NetworkMonitorConfig":
        env_enabled = _parse_bool(
            os.getenv("DEFENDER_NETWORK_MONITOR_ENABLED"), False
        )
        enabled_value = env_enabled or enabled is True
        return cls(
            enabled=enabled_value,
            interval_seconds=float(
                os.getenv(
                    "DEFENDER_NETWORK_MONITOR_INTERVAL_SECONDS", "1.0"
                )
            ),
            proc_root=os.getenv(
                "DEFENDER_NETWORK_MONITOR_PROC_ROOT", "/proc"
            ),
            sys_root=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SYS_ROOT", "/sys"
            ),
            interface=os.getenv(
                "DEFENDER_NETWORK_MONITOR_INTERFACE", ""
            ),
            remote_port=int(
                os.getenv(
                    "DEFENDER_NETWORK_MONITOR_REMOTE_PORT", "8888"
                )
            ),
            local_port=int(
                os.getenv(
                    "DEFENDER_NETWORK_MONITOR_LOCAL_PORT", "0"
                )
            ),
            source_path=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SOURCE_PATH",
                "instrumentation_output/telemetry.csv",
            ),
            source_format=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SOURCE_FORMAT", "csv"
            ).lower(),
            source_table=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SOURCE_TABLE", "telemetry"
            ),
            experiment_id=os.getenv(
                "DEFENDER_NETWORK_MONITOR_EXPERIMENT_ID", "defender"
            ),
            session_id=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SESSION_ID", ""
            ),
            component=os.getenv(
                "DEFENDER_NETWORK_MONITOR_COMPONENT", "network-monitor"
            ),
            measurement_source=os.getenv(
                "DEFENDER_NETWORK_MONITOR_SOURCE", "/proc/net"
            ),
        )


class NetworkMonitor:
    def __init__(
        self,
        config: NetworkMonitorConfig,
        telemetry: TelemetryCollector,
    ) -> None:
        self.config = config
        self.telemetry = telemetry
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._started = False
        self._sample_count = 0
        self._unavailable_count = 0
        self._unavailable_emitted = set()
        self._interface_previous: Optional[Tuple[int, int, float]] = None
        self._tcp_retransmission_previous: Optional[int] = None
        self._connection_was_present = False
        self._connection_seen_at: Dict[str, float] = {}
        self._connection_failures = 0
        self._reconnection_events = 0
        self._application_metrics: Dict[str, float] = {}
        self._application_csv_row_count = 0
        self._application_sqlite_record_id = 0

    @classmethod
    def from_env(
        cls,
        enabled: Optional[bool] = None,
    ) -> "NetworkMonitor":
        monitor_config = NetworkMonitorConfig.from_env(enabled)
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
            name="defender-network-monitor",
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
        self._collect_interface()
        self._collect_tcp_counters()
        self._collect_connection()
        self._collect_application_metrics()

    def _run(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            self.collect_once()
            if self._stop_event.wait(self.config.interval_seconds):
                break

    def _collect_interface(self) -> None:
        path = os.path.join(self.config.proc_root, "net/dev")
        interfaces = self._read_interface_stats(path)
        if interfaces is None:
            self._emit_unavailable(
                "network_interface_stats",
                path,
            )
            return

        interface = self.config.interface
        if not interface:
            interface = next(
                (
                    name
                    for name in interfaces
                    if name != "lo"
                ),
                "",
            )
        if not interface or interface not in interfaces:
            self._emit_unavailable(
                "network_interface_stats",
                path,
            )
            return

        rx_bytes, tx_bytes = interfaces[interface]
        source = path
        self._emit_counter(
            "network_interface_bytes_received",
            rx_bytes,
            "bytes",
            source,
        )
        self._emit_counter(
            "network_interface_bytes_transmitted",
            tx_bytes,
            "bytes",
            source,
        )

        now = time.monotonic()
        if self._interface_previous is None:
            self._emit_unavailable(
                "network_interface_throughput",
                source,
            )
        else:
            previous_rx, previous_tx, previous_time = (
                self._interface_previous
            )
            elapsed = now - previous_time
            if elapsed > 0:
                rx_bps = (rx_bytes - previous_rx) / elapsed
                tx_bps = (tx_bytes - previous_tx) / elapsed
                self._emit_gauge(
                    "network_interface_rx_throughput_bps",
                    max(rx_bps, 0),
                    "bytes_per_second",
                    source,
                )
                self._emit_gauge(
                    "network_interface_tx_throughput_bps",
                    max(tx_bps, 0),
                    "bytes_per_second",
                    source,
                )
                speed_mbps = self._read_interface_speed(interface)
                if speed_mbps is None or speed_mbps <= 0:
                    self._emit_unavailable(
                        "network_interface_utilization",
                        os.path.join(
                            self.config.sys_root,
                            "class/net",
                            interface,
                            "speed",
                        ),
                    )
                else:
                    utilization = (
                        (rx_bps + tx_bps)
                        * 8.0
                        / (speed_mbps * 1_000_000)
                        * 100.0
                    )
                    self._emit_gauge(
                        "network_interface_utilization_percent",
                        utilization,
                        "percent",
                        os.path.join(
                            self.config.sys_root,
                            "class/net",
                            interface,
                            "speed",
                        ),
                    )
        self._interface_previous = (rx_bytes, tx_bytes, now)

    def _collect_tcp_counters(self) -> None:
        snmp_path = os.path.join(self.config.proc_root, "net/snmp")
        netstat_path = os.path.join(self.config.proc_root, "net/netstat")
        tcp_values = self._read_tcp_table_values(
            snmp_path,
            "Tcp:",
        )
        netstat_values = self._read_tcp_table_values(
            netstat_path,
            "TcpExt:",
        )

        retransmissions = None
        if netstat_values is not None:
            retransmissions = netstat_values.get("TCPRetransSegs")
        if retransmissions is None and tcp_values is not None:
            retransmissions = tcp_values.get("RetransSegs")

        if retransmissions is None:
            self._emit_unavailable(
                "tcp_retransmission_counter",
                netstat_path,
            )
        else:
            self._emit_counter(
                "tcp_retransmission_counter",
                retransmissions,
                "segments",
                netstat_path,
            )
            if self._tcp_retransmission_previous is None:
                self._emit_unavailable(
                    "tcp_retransmission_delta",
                    netstat_path,
                )
            else:
                self._emit_counter(
                    "tcp_retransmission_delta",
                    max(
                        retransmissions
                        - self._tcp_retransmission_previous,
                        0,
                    ),
                    "segments",
                    netstat_path,
                )
            self._tcp_retransmission_previous = retransmissions

        if tcp_values is not None:
            current_established = tcp_values.get("CurrEstab")
            attempt_fails = tcp_values.get("AttemptFails")
            if current_established is not None:
                self._emit_gauge(
                    "tcp_current_established_connections",
                    current_established,
                    "connections",
                    snmp_path,
                )
            if attempt_fails is not None:
                self._emit_counter(
                    "tcp_attempt_fails",
                    attempt_fails,
                    "connections",
                    snmp_path,
                )

    def _collect_connection(self) -> None:
        connections = self._read_tcp_connections()
        if connections is None:
            self._emit_unavailable(
                "tcp_connection_table",
                os.path.join(self.config.proc_root, "net/tcp"),
            )
            return

        now = time.monotonic()
        current = set()
        matched_uptime = None
        for connection in connections:
            local_port, remote_port, state, inode = connection
            if state != "01":
                continue
            if remote_port != self.config.remote_port:
                continue
            if (
                self.config.local_port > 0
                and local_port != self.config.local_port
            ):
                continue
            key = "%d:%d:%s" % (local_port, remote_port, inode)
            current.add(key)
            if key not in self._connection_seen_at:
                self._connection_seen_at[key] = now
            matched_uptime = now - self._connection_seen_at[key]

        if current:
            if not self._connection_was_present:
                if self._connection_failures > 0:
                    self._reconnection_events += 1
            self._connection_was_present = True
        else:
            if self._connection_was_present:
                self._connection_failures += 1
            self._connection_was_present = False

        self._connection_seen_at = {
            key: seen_at
            for key, seen_at in self._connection_seen_at.items()
            if key in current
        }

        if matched_uptime is None:
            self._emit_unavailable(
                "connection_uptime",
                os.path.join(self.config.proc_root, "net/tcp"),
            )
        else:
            self._emit_gauge(
                "connection_uptime_seconds",
                matched_uptime,
                "seconds",
                os.path.join(self.config.proc_root, "net/tcp"),
            )
        self._emit_counter(
            "connection_failures",
            self._connection_failures,
            "count",
            os.path.join(self.config.proc_root, "net/tcp"),
        )
        self._emit_counter(
            "reconnection_events",
            self._reconnection_events,
            "count",
            os.path.join(self.config.proc_root, "net/tcp"),
        )

    def _collect_application_metrics(self) -> None:
        if self.config.source_format == "csv":
            rows = self._read_application_csv()
        else:
            rows = self._read_application_sqlite()
        if rows is None:
            self._emit_unavailable(
                "application_timing_source",
                self.config.source_path,
            )
            return

        for row in rows:
            metric_name = row.get("metric_name")
            metric_value = row.get("metric_value")
            if metric_name is None or metric_value is None:
                continue
            try:
                self._application_metrics[metric_name] = float(
                    metric_value
                )
            except ValueError:
                continue

        mappings = {
            "tcp_transmission_mean_latency_ms":
                ("application_tcp_transmission_duration_mean_ms", "timing"),
            "request_response_transaction_mean_latency_ms":
                ("application_request_response_latency_mean_ms", "timing"),
            "request_response_transaction_p50_latency_ms":
                ("round_trip_transaction_latency_p50_ms", "timing"),
            "request_response_transaction_p90_latency_ms":
                ("round_trip_transaction_latency_p90_ms", "timing"),
            "request_response_transaction_p95_latency_ms":
                ("round_trip_transaction_latency_p95_ms", "timing"),
            "request_response_transaction_p99_latency_ms":
                ("round_trip_transaction_latency_p99_ms", "timing"),
            "network_transmission_throughput":
                ("application_network_throughput_bps", "gauge"),
            "connection_failures":
                ("connection_failures", "counter"),
            "reconnection_count":
                ("reconnection_events", "counter"),
            "completed_transactions":
                ("completed_transactions", "counter"),
            "interrupted_transactions":
                ("interrupted_transactions", "counter"),
        }
        matched = False
        for source_name, (target_name, metric_type) in mappings.items():
            if source_name not in self._application_metrics:
                continue
            matched = True
            value = self._application_metrics[source_name]
            if metric_type == "timing":
                self._emit_timing(
                    target_name,
                    value,
                    "milliseconds",
                    self.config.source_path,
                )
            elif metric_type == "counter":
                self._emit_counter(
                    target_name,
                    value,
                    "count",
                    self.config.source_path,
                )
            else:
                self._emit_gauge(
                    target_name,
                    value,
                    "bytes_per_second",
                    self.config.source_path,
                )
        if not matched:
            self._emit_unavailable(
                "application_transaction_timing",
                self.config.source_path,
            )

    def _read_application_csv(self) -> Optional[list]:
        try:
            with open(
                self.config.source_path,
                "r",
                newline="",
                encoding="utf-8",
            ) as handle:
                rows = list(csv.DictReader(handle))
        except (OSError, UnicodeError):
            return None
        if len(rows) < self._application_csv_row_count:
            self._application_csv_row_count = 0
        new_rows = rows[self._application_csv_row_count:]
        self._application_csv_row_count = len(rows)
        return new_rows

    def _read_application_sqlite(self) -> Optional[list]:
        try:
            connection = sqlite3.connect(self.config.source_path)
            cursor = connection.execute(
                "SELECT record_id, metric_name, metric_value "
                "FROM %s WHERE record_id > ? ORDER BY record_id"
                % self.config.source_table,
                (self._application_sqlite_record_id,),
            )
            rows = cursor.fetchall()
            connection.close()
        except sqlite3.Error:
            return None
        if not rows:
            return []
        self._application_sqlite_record_id = rows[-1][0]
        return [
            {
                "metric_name": row[1],
                "metric_value": row[2],
            }
            for row in rows
        ]

    def _read_interface_stats(
        self,
        path: str,
    ) -> Optional[Dict[str, Tuple[int, int]]]:
        text = self._read_text(path)
        if text is None:
            return None
        interfaces = {}
        for line in text.splitlines():
            if ":" not in line:
                continue
            name, values = line.split(":", 1)
            fields = values.split()
            if len(fields) < 9:
                continue
            try:
                interfaces[name.strip()] = (
                    int(fields[0]),
                    int(fields[8]),
                )
            except ValueError:
                continue
        return interfaces

    def _read_interface_speed(self, interface: str) -> Optional[float]:
        path = os.path.join(
            self.config.sys_root,
            "class/net",
            interface,
            "speed",
        )
        text = self._read_text(path)
        if text is None:
            return None
        try:
            return float(text.strip())
        except ValueError:
            return None

    def _read_tcp_table_values(
        self,
        path: str,
        table_name: str,
    ) -> Optional[Dict[str, int]]:
        text = self._read_text(path)
        if text is None:
            return None
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not line.startswith(table_name):
                continue
            header = line.split()
            if index + 1 >= len(lines):
                return None
            values = lines[index + 1].split()
            if len(values) < 2:
                return None
            values = values[1:]
            if len(header) != len(values) + 1:
                continue
            result = {}
            for name, value in zip(header[1:], values):
                try:
                    result[name] = int(value)
                except ValueError:
                    continue
            return result
        return None

    def _read_tcp_connections(self) -> Optional[list]:
        connections = []
        found = False
        for table_name in ("tcp", "tcp6"):
            path = os.path.join(
                self.config.proc_root,
                "net",
                table_name,
            )
            text = self._read_text(path)
            if text is None:
                continue
            found = True
            for line in text.splitlines()[1:]:
                fields = line.split()
                if len(fields) < 10:
                    continue
                try:
                    local_port = int(fields[1].split(":")[1], 16)
                    remote_port = int(fields[2].split(":")[1], 16)
                    state = fields[3]
                    inode = fields[9]
                except (ValueError, IndexError):
                    continue
                connections.append(
                    (local_port, remote_port, state, inode)
                )
        return connections if found else None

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

    def _emit_timing(
        self,
        metric_name: str,
        metric_value: float,
        metric_unit: str,
        source: str,
    ) -> None:
        self.telemetry.record(
            metric_name,
            metric_value,
            metric_unit,
            MetricType.TIMING,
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
            "connection_failures": self._connection_failures,
            "reconnection_events": self._reconnection_events,
            "telemetry": self.telemetry.stats(),
        }


def main() -> None:
    monitor = NetworkMonitor.from_env(enabled=True)
    monitor.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        monitor.stop()


if __name__ == "__main__":
    main()
