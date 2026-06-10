"""多维度温控：综合 CPU / 进风 / 排风计算目标转速。"""

from __future__ import annotations

from dataclasses import dataclass

from dell_fan_controller.config_manager import SourceThermostatConfig, ThermostatConfig
from dell_fan_controller.sensor_parser import (
    CpuTemperature,
    SensorReading,
    get_hottest_cpu_temperature,
    pick_exhaust_temperature,
    pick_inlet_temperature,
)
from dell_fan_controller.thermostat import ThermostatDecision, calculate_fan_speed


@dataclass
class MultiSourceSnapshot:
    cpu_max: float | None = None
    cpu_label: str | None = None
    inlet: float | None = None
    exhaust: float | None = None


@dataclass
class MultiSourceDecision:
    target: int | str | None
    description: str
    snapshot: MultiSourceSnapshot
    parts: list[ThermostatDecision]


def _merge_decisions(
    parts: list[ThermostatDecision],
    snapshot: MultiSourceSnapshot,
) -> MultiSourceDecision:
    if not parts:
        return MultiSourceDecision(
            None,
            "暂无可用温度数据",
            snapshot,
            parts,
        )

    if any(part.target == "auto" for part in parts):
        auto_parts = [part.description for part in parts if part.target == "auto"]
        return MultiSourceDecision(
            "auto",
            " · ".join(auto_parts),
            snapshot,
            parts,
        )

    numeric = [part.target for part in parts if isinstance(part.target, int)]
    if not numeric:
        return MultiSourceDecision(
            None,
            parts[0].description,
            snapshot,
            parts,
        )

    target = max(numeric)
    detail = " | ".join(
        f"{part.description} → {part.target}%"
        for part in parts
        if isinstance(part.target, int)
    )
    return MultiSourceDecision(
        target,
        f"综合取最高转速 {target}%（{detail}）",
        snapshot,
        parts,
    )


def calculate_multi_source_fan_speed(
    readings: list[SensorReading],
    cpu_temps: list[CpuTemperature],
    config: ThermostatConfig,
) -> MultiSourceDecision:
    snapshot = MultiSourceSnapshot()
    parts: list[ThermostatDecision] = []

    cpu_temp, hottest_cpu = get_hottest_cpu_temperature(cpu_temps)
    if hottest_cpu is not None:
        snapshot.cpu_max = cpu_temp
        snapshot.cpu_label = hottest_cpu.label

    snapshot.inlet = pick_inlet_temperature(readings)
    snapshot.exhaust = pick_exhaust_temperature(readings)

    if config.cpu.enabled and cpu_temp is not None:
        parts.append(
            calculate_fan_speed(
                cpu_temp,
                promax=config.cpu.promax,
                max_temp=config.cpu.max_temp,
                min_temp=config.cpu.min_temp,
                maxz=config.cpu.maxz,
                minz=config.cpu.minz,
            )
        )

    if config.inlet.enabled and snapshot.inlet is not None:
        parts.append(
            calculate_fan_speed(
                snapshot.inlet,
                promax=config.inlet.promax,
                max_temp=config.inlet.max_temp,
                min_temp=config.inlet.min_temp,
                maxz=config.inlet.maxz,
                minz=config.inlet.minz,
            )
        )

    if config.exhaust.enabled and snapshot.exhaust is not None:
        parts.append(
            calculate_fan_speed(
                snapshot.exhaust,
                promax=config.exhaust.promax,
                max_temp=config.exhaust.max_temp,
                min_temp=config.exhaust.min_temp,
                maxz=config.exhaust.maxz,
                minz=config.exhaust.minz,
            )
        )

    if not parts:
        return MultiSourceDecision(None, "暂无温度数据", snapshot, parts)

    labeled_parts: list[ThermostatDecision] = []
    labels = []
    if config.cpu.enabled and cpu_temp is not None:
        labels.append("CPU")
    if config.inlet.enabled and snapshot.inlet is not None:
        labels.append("进风")
    if config.exhaust.enabled and snapshot.exhaust is not None:
        labels.append("排风")

    for index, part in enumerate(parts):
        prefix = labels[index] if index < len(labels) else "来源"
        labeled_parts.append(
            ThermostatDecision(
                part.target,
                part.zone,
                f"[{prefix}] {part.description}",
            )
        )

    return _merge_decisions(labeled_parts, snapshot)
