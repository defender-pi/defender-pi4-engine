"""Offline power and energy evaluation module."""

from dataclasses import dataclass
from html import escape
from typing import Any, List, Optional, Tuple
import csv
import os


@dataclass(frozen=True)
class PowerReading:
    timestamp: float
    source_type: str
    source_name: str
    scope: str
    power_watts: Optional[float] = None
    energy_joules: Optional[float] = None
    measurement_interval_seconds: Optional[float] = None

    def __post_init__(self) -> None:
        if self.source_type not in (
            "external_meter",
            "onboard_sensor",
            "platform_counter",
        ):
            raise ValueError("unsupported power source_type")
        if self.scope not in ("cpu_only", "whole_device"):
            raise ValueError("scope must be cpu_only or whole_device")
        if self.power_watts is None and self.energy_joules is None:
            raise ValueError("power_watts or energy_joules is required")


@dataclass(frozen=True)
class PowerEnergyConfig:
    frame_count: int
    successful_inference_count: int
    duration_seconds: float
    source_name: str = "unknown"
    source_type: str = "external_meter"
    scope: str = "whole_device"
    measurement_interval_seconds: Optional[float] = None

    def __post_init__(self) -> None:
        if self.frame_count < 0:
            raise ValueError("frame_count cannot be negative")
        if self.successful_inference_count < 0:
            raise ValueError(
                "successful_inference_count cannot be negative"
            )
        if self.duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive")
        if self.source_type not in (
            "external_meter",
            "onboard_sensor",
            "platform_counter",
        ):
            raise ValueError("unsupported power source_type")
        if self.scope not in ("cpu_only", "whole_device"):
            raise ValueError("scope must be cpu_only or whole_device")


@dataclass(frozen=True)
class PowerEnergyResult:
    average_power_watts: Optional[float]
    peak_power_watts: Optional[float]
    minimum_power_watts: Optional[float]
    total_energy_joules: Optional[float]
    energy_per_frame_joules: Optional[float]
    energy_per_successful_inference_joules: Optional[float]
    throughput_per_watt: Optional[float]
    source_type: str
    source_name: str
    scope: str
    measurement_interval_seconds: Optional[float]
    readings_count: int


@dataclass(frozen=True)
class PowerEnergyReport:
    config: PowerEnergyConfig
    result: PowerEnergyResult
    readings: List[PowerReading]

    def export(self, output_dir: str) -> None:
        os.makedirs(output_dir, exist_ok=True)
        graphs_dir = os.path.join(output_dir, "graphs")
        os.makedirs(graphs_dir, exist_ok=True)

        _write_csv(
            os.path.join(output_dir, "power_energy.csv"),
            [
                "source_type",
                "source_name",
                "scope",
                "measurement_interval_seconds",
                "readings_count",
                "average_power_watts",
                "peak_power_watts",
                "minimum_power_watts",
                "total_energy_joules",
                "energy_per_frame_joules",
                "energy_per_successful_inference_joules",
                "throughput_per_watt",
            ],
            [
                [
                    self.result.source_type,
                    self.result.source_name,
                    self.result.scope,
                    self.result.measurement_interval_seconds,
                    self.result.readings_count,
                    self.result.average_power_watts,
                    self.result.peak_power_watts,
                    self.result.minimum_power_watts,
                    self.result.total_energy_joules,
                    self.result.energy_per_frame_joules,
                    self.result.energy_per_successful_inference_joules,
                    self.result.throughput_per_watt,
                ]
            ],
        )
        _write_csv(
            os.path.join(output_dir, "power_readings.csv"),
            [
                "timestamp",
                "source_type",
                "source_name",
                "scope",
                "power_watts",
                "energy_joules",
                "measurement_interval_seconds",
            ],
            [
                [
                    reading.timestamp,
                    reading.source_type,
                    reading.source_name,
                    reading.scope,
                    reading.power_watts,
                    reading.energy_joules,
                    reading.measurement_interval_seconds,
                ]
                for reading in self.readings
            ],
        )
        _write_power_timeline(
            os.path.join(graphs_dir, "power_timeline.svg"),
            self.readings,
        )
        _write_energy_breakdown(
            os.path.join(graphs_dir, "energy_breakdown.svg"),
            self.result,
        )


class PowerEnergyEvaluator:
    def __init__(self, config: PowerEnergyConfig) -> None:
        self.config = config

    def evaluate(
        self,
        readings: List[PowerReading],
    ) -> PowerEnergyReport:
        sorted_readings = sorted(readings, key=lambda item: item.timestamp)
        power_values = [
            reading.power_watts
            for reading in sorted_readings
            if reading.power_watts is not None
        ]
        average_power = (
            sum(power_values) / len(power_values)
            if power_values
            else None
        )
        peak_power = max(power_values) if power_values else None
        minimum_power = min(power_values) if power_values else None

        total_energy = self._total_energy(
            sorted_readings,
            average_power,
        )
        if (
            total_energy is None
            and average_power is not None
            and self.config.duration_seconds > 0
        ):
            total_energy = average_power * self.config.duration_seconds
        if (
            average_power is None
            and total_energy is not None
            and self.config.duration_seconds > 0
        ):
            average_power = total_energy / self.config.duration_seconds

        energy_per_frame = (
            total_energy / self.config.frame_count
            if total_energy is not None and self.config.frame_count > 0
            else None
        )
        energy_per_success = (
            total_energy / self.config.successful_inference_count
            if total_energy is not None
            and self.config.successful_inference_count > 0
            else None
        )
        throughput_per_watt = None
        if (
            average_power is not None
            and average_power > 0
            and self.config.duration_seconds > 0
        ):
            throughput_per_watt = (
                self.config.frame_count
                / self.config.duration_seconds
                / average_power
            )

        source = sorted_readings[0] if sorted_readings else None
        source_type = source.source_type if source else self.config.source_type
        source_name = source.source_name if source else self.config.source_name
        scope = source.scope if source else self.config.scope
        interval = (
            source.measurement_interval_seconds
            if source is not None
            and source.measurement_interval_seconds is not None
            else self.config.measurement_interval_seconds
        )
        result = PowerEnergyResult(
            average_power_watts=average_power,
            peak_power_watts=peak_power,
            minimum_power_watts=minimum_power,
            total_energy_joules=total_energy,
            energy_per_frame_joules=energy_per_frame,
            energy_per_successful_inference_joules=energy_per_success,
            throughput_per_watt=throughput_per_watt,
            source_type=source_type,
            source_name=source_name,
            scope=scope,
            measurement_interval_seconds=interval,
            readings_count=len(sorted_readings),
        )
        return PowerEnergyReport(
            config=self.config,
            result=result,
            readings=sorted_readings,
        )

    def _total_energy(
        self,
        readings: List[PowerReading],
        average_power: Optional[float],
    ) -> Optional[float]:
        energy_readings = [
            reading
            for reading in readings
            if reading.energy_joules is not None
        ]
        if len(energy_readings) >= 2:
            return max(
                energy_readings[-1].energy_joules
                - energy_readings[0].energy_joules,
                0,
            )

        power_readings = [
            reading
            for reading in readings
            if reading.power_watts is not None
        ]
        if len(power_readings) >= 2:
            total = 0.0
            for previous, current in zip(
                power_readings,
                power_readings[1:],
            ):
                duration = current.timestamp - previous.timestamp
                if duration <= 0:
                    continue
                total += (
                    (previous.power_watts + current.power_watts)
                    / 2.0
                    * duration
                )
            return total

        if len(power_readings) == 1:
            interval = (
                power_readings[0].measurement_interval_seconds
                or self.config.measurement_interval_seconds
            )
            if interval is not None:
                return power_readings[0].power_watts * interval
        return None


def load_power_readings_csv(path: str) -> List[PowerReading]:
    readings = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            readings.append(
                PowerReading(
                    timestamp=float(row["timestamp"]),
                    source_type=row["source_type"],
                    source_name=row["source_name"],
                    scope=row["scope"],
                    power_watts=_optional_float(row.get("power_watts")),
                    energy_joules=_optional_float(row.get("energy_joules")),
                    measurement_interval_seconds=_optional_float(
                        row.get("measurement_interval_seconds")
                    ),
                )
            )
    return readings


def _optional_float(value: Optional[str]) -> Optional[float]:
    if value in (None, ""):
        return None
    return float(value)


def _write_csv(
    path: str,
    header: List[str],
    rows: List[List[Any]],
) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _write_power_timeline(
    path: str,
    readings: List[PowerReading],
) -> None:
    power_readings = [
        reading
        for reading in readings
        if reading.power_watts is not None
    ]
    width = 800
    height = 500
    left = 70
    top = 50
    plot_width = width - left - 30
    plot_height = height - top - 60
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">Power timeline</text>"
        % (width // 2),
    ]
    if power_readings:
        x_min = power_readings[0].timestamp
        x_max = power_readings[-1].timestamp
        y_min = min(reading.power_watts for reading in power_readings)
        y_max = max(reading.power_watts for reading in power_readings)
        x_range = x_max - x_min if x_max > x_min else 1
        y_range = y_max - y_min if y_max > y_min else 1
        coordinates = []
        for reading in power_readings:
            x = left + (
                (reading.timestamp - x_min) / x_range * plot_width
            )
            y = top + plot_height - (
                (reading.power_watts - y_min) / y_range * plot_height
            )
            coordinates.append("%.2f,%.2f" % (x, y))
        parts.append(
            "<polyline points=\"%s\" fill=\"none\" "
            "stroke=\"#1976D2\" stroke-width=\"2\"/>"
            % " ".join(coordinates)
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def _write_energy_breakdown(
    path: str,
    result: PowerEnergyResult,
) -> None:
    width = 800
    height = 500
    left = 70
    top = 50
    plot_width = width - left - 30
    plot_height = height - top - 60
    values = [
        result.total_energy_joules or 0,
        result.energy_per_frame_joules or 0,
        result.energy_per_successful_inference_joules or 0,
    ]
    labels = ["total", "per_frame", "per_success"]
    maximum = max(values) if values else 1
    parts = [
        "<svg xmlns=\"http://www.w3.org/2000/svg\" "
        "width=\"%d\" height=\"%d\">" % (width, height),
        "<rect width=\"100%%\" height=\"100%%\" fill=\"#ffffff\"/>",
        "<text x=\"%d\" y=\"25\" font-size=\"20\" "
        "text-anchor=\"middle\">Energy breakdown</text>"
        % (width // 2),
    ]
    bar_width = plot_width / 3
    for index, (label, value) in enumerate(zip(labels, values)):
        height_value = value / maximum * plot_height if maximum > 0 else 0
        x = left + index * bar_width
        y = top + plot_height - height_value
        parts.append(
            "<rect x=\"%.2f\" y=\"%.2f\" width=\"%.2f\" "
            "height=\"%.2f\" fill=\"#1976D2\"/>"
            % (x, y, bar_width - 2, height_value)
        )
        parts.append(
            "<text x=\"%.2f\" y=\"%d\" font-size=\"12\" "
            "text-anchor=\"middle\">%s</text>"
            % (x + bar_width / 2, top + plot_height + 20, escape(label))
        )
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))
