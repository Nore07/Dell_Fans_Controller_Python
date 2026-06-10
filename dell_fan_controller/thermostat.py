"""根据 CPU 温度计算目标风扇策略。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Zone = Literal["auto", "high", "mid", "low", "no_data"]


@dataclass
class ThermostatDecision:
    target: int | Literal["auto"] | None
    zone: Zone
    description: str


def calculate_fan_speed(
    temp: float | None,
    *,
    promax: int,
    max_temp: int,
    min_temp: int,
    maxz: int,
    minz: int,
) -> ThermostatDecision:
    if temp is None:
        return ThermostatDecision(None, "no_data", "暂无温度数据")

    if temp >= promax:
        return ThermostatDecision(
            "auto",
            "auto",
            f"温度 {temp:.1f}°C ≥ {promax}°C，恢复 iDRAC 自动调速",
        )

    if temp >= max_temp:
        return ThermostatDecision(
            maxz,
            "high",
            f"温度 {temp:.1f}°C ≥ {max_temp}°C，固定 {maxz}%",
        )

    if temp <= min_temp:
        return ThermostatDecision(
            minz,
            "low",
            f"温度 {temp:.1f}°C ≤ {min_temp}°C，固定 {minz}%",
        )

    if max_temp <= min_temp:
        speed = maxz
    else:
        ratio = (temp - min_temp) / (max_temp - min_temp)
        speed = round(minz + ratio * (maxz - minz))

    speed = max(minz, min(maxz, speed))
    return ThermostatDecision(
        speed,
        "mid",
        f"温度 {temp:.1f}°C 处于 {min_temp}-{max_temp}°C，线性调速 {speed}%",
    )
