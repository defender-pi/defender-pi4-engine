import csv
import tempfile
import unittest
from pathlib import Path

from instrumentation.offline.power_energy import (
    PowerEnergyConfig,
    PowerEnergyEvaluator,
    PowerReading,
    load_power_readings_csv,
)


class PowerEnergyTests(unittest.TestCase):
    def test_external_power_meter_integration(self):
        config = PowerEnergyConfig(
            frame_count=20,
            successful_inference_count=10,
            duration_seconds=2,
            source_name="external-meter",
            source_type="external_meter",
            scope="whole_device",
            measurement_interval_seconds=1,
        )
        readings = [
            PowerReading(
                0,
                "external_meter",
                "external-meter",
                "whole_device",
                power_watts=10,
                measurement_interval_seconds=1,
            ),
            PowerReading(
                1,
                "external_meter",
                "external-meter",
                "whole_device",
                power_watts=20,
                measurement_interval_seconds=1,
            ),
            PowerReading(
                2,
                "external_meter",
                "external-meter",
                "whole_device",
                power_watts=30,
                measurement_interval_seconds=1,
            ),
        ]
        report = PowerEnergyEvaluator(config).evaluate(readings)
        result = report.result
        self.assertAlmostEqual(result.average_power_watts, 20)
        self.assertAlmostEqual(result.peak_power_watts, 30)
        self.assertAlmostEqual(result.minimum_power_watts, 10)
        self.assertAlmostEqual(result.total_energy_joules, 40)
        self.assertAlmostEqual(result.energy_per_frame_joules, 2)
        self.assertAlmostEqual(
            result.energy_per_successful_inference_joules, 4
        )
        self.assertAlmostEqual(result.throughput_per_watt, 0.5)
        self.assertEqual(result.scope, "whole_device")

    def test_platform_energy_counter(self):
        config = PowerEnergyConfig(
            frame_count=10,
            successful_inference_count=5,
            duration_seconds=2,
            source_name="platform-counter",
            source_type="platform_counter",
            scope="cpu_only",
        )
        readings = [
            PowerReading(
                0,
                "platform_counter",
                "platform-counter",
                "cpu_only",
                energy_joules=0,
            ),
            PowerReading(
                2,
                "platform_counter",
                "platform-counter",
                "cpu_only",
                energy_joules=20,
            ),
        ]
        result = PowerEnergyEvaluator(config).evaluate(readings).result
        self.assertAlmostEqual(result.average_power_watts, 10)
        self.assertAlmostEqual(result.total_energy_joules, 20)
        self.assertAlmostEqual(result.energy_per_frame_joules, 2)
        self.assertEqual(result.scope, "cpu_only")

    def test_missing_readings_are_unavailable(self):
        config = PowerEnergyConfig(
            frame_count=10,
            successful_inference_count=5,
            duration_seconds=2,
        )
        result = PowerEnergyEvaluator(config).evaluate([]).result
        self.assertIsNone(result.average_power_watts)
        self.assertIsNone(result.total_energy_joules)
        self.assertIsNone(result.energy_per_frame_joules)
        self.assertEqual(result.readings_count, 0)

    def test_export_and_csv_loading(self):
        config = PowerEnergyConfig(
            frame_count=10,
            successful_inference_count=5,
            duration_seconds=2,
            source_name="meter",
            source_type="external_meter",
            scope="whole_device",
        )
        readings = [
            PowerReading(
                0,
                "external_meter",
                "meter",
                "whole_device",
                power_watts=10,
                measurement_interval_seconds=1,
            ),
            PowerReading(
                1,
                "external_meter",
                "meter",
                "whole_device",
                power_watts=20,
                measurement_interval_seconds=1,
            ),
        ]
        report = PowerEnergyEvaluator(config).evaluate(readings)
        with tempfile.TemporaryDirectory() as directory:
            report.export(directory)
            self.assertTrue(
                (Path(directory) / "power_energy.csv").exists()
            )
            self.assertTrue(
                (Path(directory) / "power_readings.csv").exists()
            )
            graphs = Path(directory) / "graphs"
            self.assertTrue((graphs / "power_timeline.svg").exists())
            self.assertTrue((graphs / "energy_breakdown.svg").exists())

            csv_path = Path(directory) / "input.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(
                    [
                        "timestamp",
                        "source_type",
                        "source_name",
                        "scope",
                        "power_watts",
                        "energy_joules",
                        "measurement_interval_seconds",
                    ]
                )
                writer.writerow(
                    [0, "external_meter", "meter", "whole_device", 10, "", 1]
                )
            loaded = load_power_readings_csv(str(csv_path))
            self.assertEqual(len(loaded), 1)
            self.assertAlmostEqual(loaded[0].power_watts, 10)


if __name__ == "__main__":
    unittest.main()
