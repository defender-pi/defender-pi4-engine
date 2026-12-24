import csv
import sqlite3
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from instrumentation.config import TelemetryConfig
from instrumentation.python.network_monitor import (
    NetworkMonitor,
    NetworkMonitorConfig,
)
from instrumentation.telemetry import TelemetryCollector


class NetworkMonitorTests(unittest.TestCase):
    def make_fake_root(self, directory):
        root = Path(directory)
        proc = root / "proc"
        sys = root / "sys"
        net = proc / "net"
        net.mkdir(parents=True)
        (net / "dev").write_text(
            "Inter-| Receive | Transmit\n"
            " face |bytes packets errs drop fifo frame compressed multicast"
            " bytes packets errs drop fifo colls carrier compressed\n"
            "lo: 1000 10 0 0 0 0 0 0 1000 10 0 0 0 0 0 0\n"
            "eth0: 10000 100 0 0 0 0 0 0 20000 200 0 0 0 0 0 0\n",
            encoding="utf-8",
        )
        (net / "snmp").write_text(
            "Tcp: RtoAlgorithm RtoMin RtoMax MaxConn ActiveOpens "
            "PassiveOpens AttemptFails EstabResets CurrEstab InSegs "
            "OutSegs RetransSegs InErrs InCsumErrors\n"
            "Tcp: 1 200 120000 -1 10 20 3 4 5 100 200 7 0 0\n",
            encoding="utf-8",
        )
        (net / "netstat").write_text(
            "TcpExt: TCPRetransSegs TCPTimeouts\n"
            "TcpExt: 7 2\n",
            encoding="utf-8",
        )
        (net / "tcp").write_text(
            "  sl local_address rem_address st tx_queue rx_queue tr "
            "tm->when retrnsmt uid timeout inode\n"
            "0: 0100007F:1F90 0100007F:22B8 01 00000000:00000000 "
            "00:00000000 00000000 0 0 1234\n",
            encoding="utf-8",
        )
        (net / "tcp6").write_text(
            "  sl local_address rem_address st tx_queue rx_queue tr "
            "tm->when retrnsmt uid timeout inode\n",
            encoding="utf-8",
        )

        speed = sys / "class/net/eth0"
        speed.mkdir(parents=True)
        (speed / "speed").write_text("1000\n", encoding="utf-8")

        source = root / "camera_telemetry.csv"
        source.write_text(
            "metric_name,metric_value\n"
            "tcp_transmission_mean_latency_ms,1.5\n"
            "request_response_transaction_mean_latency_ms,12.0\n"
            "request_response_transaction_p50_latency_ms,11.0\n"
            "request_response_transaction_p90_latency_ms,14.0\n"
            "request_response_transaction_p95_latency_ms,15.0\n"
            "request_response_transaction_p99_latency_ms,16.0\n"
            "network_transmission_throughput,500.0\n"
            "connection_failures,1.0\n"
            "reconnection_count,1.0\n"
            "completed_transactions,5.0\n"
            "interrupted_transactions,1.0\n",
            encoding="utf-8",
        )
        return proc, sys, source

    def make_telemetry(self, directory, enabled=True):
        return TelemetryCollector(
            TelemetryConfig(
                enabled=enabled,
                experiment_id="network-test",
                session_id="network-session",
                queue_capacity=4096,
                batch_size=64,
                flush_interval_seconds=0.01,
                output_formats=("csv", "sqlite"),
                csv_path=str(Path(directory) / "network.csv"),
                sqlite_path=str(Path(directory) / "network.sqlite"),
                failure_log_path=str(Path(directory) / "failures.jsonl"),
            )
        )

    def test_collects_os_and_application_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            proc, sys, source = self.make_fake_root(directory)
            telemetry = self.make_telemetry(directory)
            monitor = NetworkMonitor(
                NetworkMonitorConfig(
                    enabled=True,
                    interval_seconds=0.01,
                    proc_root=str(proc),
                    sys_root=str(sys),
                    interface="eth0",
                    remote_port=8888,
                    local_port=8080,
                    source_path=str(source),
                    source_format="csv",
                ),
                telemetry,
            )
            monitor.start()
            time.sleep(0.02)
            (proc / "net/dev").write_text(
                "Inter-| Receive | Transmit\n"
                " face |bytes packets errs drop fifo frame compressed multicast"
                " bytes packets errs drop fifo colls carrier compressed\n"
                "lo: 1000 10 0 0 0 0 0 0 1000 10 0 0 0 0 0 0\n"
                "eth0: 11000 110 0 0 0 0 0 0 22000 220 0 0 0 0 0 0\n",
                encoding="utf-8",
            )
            time.sleep(0.20)
            monitor.stop()

            with open(telemetry.config.csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            names = {row["metric_name"] for row in rows}
            expected = {
                "network_interface_bytes_received",
                "network_interface_bytes_transmitted",
                "network_interface_rx_throughput_bps",
                "network_interface_tx_throughput_bps",
                "network_interface_utilization_percent",
                "tcp_retransmission_counter",
                "tcp_retransmission_delta",
                "tcp_current_established_connections",
                "tcp_attempt_fails",
                "connection_uptime_seconds",
                "connection_failures",
                "reconnection_events",
                "application_tcp_transmission_duration_mean_ms",
                "application_request_response_latency_mean_ms",
                "round_trip_transaction_latency_p95_ms",
                "application_network_throughput_bps",
                "completed_transactions",
                "interrupted_transactions",
            }
            self.assertTrue(expected.issubset(names))

            connection = sqlite3.connect(telemetry.config.sqlite_path)
            sqlite_names = {
                row[0]
                for row in connection.execute(
                    "SELECT metric_name FROM telemetry"
                )
            }
            connection.close()
            self.assertTrue(expected.issubset(sqlite_names))

    def test_unavailable_metrics_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            telemetry = self.make_telemetry(directory)
            monitor = NetworkMonitor(
                NetworkMonitorConfig(
                    enabled=True,
                    interval_seconds=0.01,
                    proc_root=str(root / "missing_proc"),
                    sys_root=str(root / "missing_sys"),
                    source_path=str(root / "missing_source.csv"),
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
                unavailable["network_interface_stats_unavailable"], 1
            )
            self.assertEqual(
                unavailable["tcp_retransmission_counter_unavailable"], 1
            )
            self.assertEqual(
                unavailable["tcp_connection_table_unavailable"], 1
            )
            self.assertEqual(
                unavailable["application_timing_source_unavailable"], 1
            )

    def test_disabled_mode_has_no_worker_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            telemetry = self.make_telemetry(directory, enabled=False)
            monitor = NetworkMonitor(
                NetworkMonitorConfig(enabled=False),
                telemetry,
            )
            monitor.start()
            monitor.collect_once()
            monitor.stop()
            self.assertEqual(monitor.stats()["sample_count"], 0)
            self.assertFalse(Path(telemetry.config.csv_path).exists())

    def test_overhead_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            proc, sys, source = self.make_fake_root(directory)
            telemetry = self.make_telemetry(directory)
            monitor = NetworkMonitor(
                NetworkMonitorConfig(
                    enabled=True,
                    interval_seconds=1,
                    proc_root=str(proc),
                    sys_root=str(sys),
                    interface="eth0",
                    remote_port=8888,
                    local_port=8080,
                    source_path=str(source),
                    source_format="csv",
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
                "network monitor overhead: elapsed=%.6fs peak=%d bytes"
                % (elapsed, peak_bytes)
            )


if __name__ == "__main__":
    unittest.main()
