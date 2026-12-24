import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

from instrumentation.reporting import (
    ResearchReportConfig,
    ResearchReportGenerator,
)


class ResearchReportingTests(unittest.TestCase):
    def test_generate_from_csv_statistics_and_graph_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "telemetry.csv"
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "metric_name",
                        "metric_value",
                        "metric_unit",
                        "status",
                    ]
                )
                writer.writerow(
                    [
                        "total_engine_processing_mean_latency_ms",
                        10,
                        "milliseconds",
                        "measured",
                    ]
                )
                writer.writerow(
                    [
                        "total_engine_processing_mean_latency_ms",
                        20,
                        "milliseconds",
                        "measured",
                    ]
                )
                writer.writerow(
                    [
                        "estimated_metric",
                        3,
                        "ratio",
                        "estimated",
                    ]
                )

            config = ResearchReportConfig(
                experiment_id="exp1",
                conditions="daylight",
                output_dir=str(Path(directory) / "report"),
                expected_metrics=("missing_metric",),
            )
            report = ResearchReportGenerator(config).generate_from_csv(
                str(source),
                metadata={"device_model": "test-device"},
            )
            summary = {
                metric.metric_name: metric
                for metric in report.metrics
            }
            latency = summary[
                "total_engine_processing_mean_latency_ms"
            ]
            self.assertEqual(latency.observations, 2)
            self.assertAlmostEqual(latency.mean, 15)
            self.assertEqual(summary["estimated_metric"].status, "estimated")
            self.assertEqual(
                summary["missing_metric"].status, "unavailable"
            )

            with open(
                Path(directory) / "report/research_summary.csv",
                newline="",
                encoding="utf-8",
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(
                any(row["metric_name"] == "missing_metric" for row in rows)
            )

            graph = (
                Path(directory)
                / "report/graphs/performance_latency_distribution.svg"
            ).read_text(encoding="utf-8")
            self.assertIn(
                "Metric: total_engine_processing_mean_latency_ms",
                graph,
            )
            self.assertIn("Units: milliseconds", graph)
            self.assertIn("Experiment: exp1", graph)
            self.assertIn("Conditions: daylight", graph)

            connection = sqlite3.connect(
                Path(directory) / "report/research_report.sqlite"
            )
            count = connection.execute(
                "SELECT COUNT(*) FROM research_metrics"
            ).fetchone()[0]
            connection.close()
            self.assertGreater(count, 0)

    def test_generate_from_sqlite(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.sqlite"
            connection = sqlite3.connect(source)
            connection.execute(
                """
                CREATE TABLE telemetry (
                    metric_name TEXT,
                    metric_value REAL,
                    metric_unit TEXT,
                    status TEXT
                )
                """
            )
            connection.execute(
                "INSERT INTO telemetry VALUES (?, ?, ?, ?)",
                ("cpu_utilization_percent", 50, "percent", "measured"),
            )
            connection.commit()
            connection.close()

            config = ResearchReportConfig(
                experiment_id="exp2",
                output_dir=str(Path(directory) / "report"),
            )
            report = ResearchReportGenerator(config).generate_from_sqlite(
                str(source)
            )
            self.assertEqual(
                report.metrics[0].metric_name,
                "cpu_utilization_percent",
            )
            self.assertEqual(report.metrics[0].status, "measured")


if __name__ == "__main__":
    unittest.main()
