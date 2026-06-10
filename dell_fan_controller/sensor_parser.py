"""解析 ipmitool sensor 输出。"""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass
class SensorReading:
    name: str
    value: str
    unit: str
    status: str
    fault_min: str = ""
    warning_min: str = ""
    warning_max: str = ""
    fault_max: str = ""


@dataclass(frozen=True)
class CpuTemperature:
    name: str
    label: str
    temperature: float | None
    sort_key: int
    available: bool


@dataclass(frozen=True)
class FanReading:
    name: str
    rpm: float | None
    status: str
    available: bool
    low_speed: bool


@dataclass(frozen=True)
class AmbientTemperature:
    label: str
    name: str
    temperature: float | None
    available: bool


CPU_INDEX_PATTERNS = (
    re.compile(r"cpu\s*(\d+)", re.IGNORECASE),
    re.compile(r"(\d+)\s*cpu", re.IGNORECASE),
    re.compile(r"processor\s*(\d+)", re.IGNORECASE),
    re.compile(r"proc\s*(\d+)", re.IGNORECASE),
)

# 仅排除明确不是 CPU 本体温度的传感器
NON_CPU_TEMP_KEYWORDS = (
    "inlet",
    "exhaust",
    "ambient",
    "room",
    "liquid",
    "coolant",
)


def _is_table_sensor(name: str) -> bool:
    lowered = name.lower()
    return any(
        keyword in lowered
        for keyword in ("temp", "rpm", "voltage", "current", "fan", "thermal")
    )


def parse_sensor_line(line: str) -> SensorReading | None:
    stripped = line.strip()
    if not stripped or stripped.lower().startswith("sensor"):
        return None

    parts = [part.strip() for part in stripped.split("|")]
    if len(parts) < 4:
        return None

    reading = SensorReading(
        name=parts[0],
        value=parts[1],
        unit=parts[2],
        status=parts[3],
    )
    if len(parts) > 4:
        reading.fault_min = parts[4]
    if len(parts) > 5:
        reading.warning_min = parts[5]
    if len(parts) > 6:
        reading.warning_max = parts[6]
    if len(parts) > 7:
        reading.fault_max = parts[7]
    return reading


def parse_sensors(output: str) -> list[SensorReading]:
    readings: list[SensorReading] = []
    for line in output.splitlines():
        reading = parse_sensor_line(line)
        if reading is None:
            continue
        if not _is_table_sensor(reading.name):
            continue
        readings.append(reading)
    return readings


def _parse_numeric(value: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group())
    except ValueError:
        return None


def _cpu_sort_key(name: str) -> int:
    for pattern in CPU_INDEX_PATTERNS:
        match = pattern.search(name)
        if match:
            return int(match.group(1))
    return 999


def _format_cpu_label(name: str, sort_key: int) -> str:
    if sort_key != 999:
        return f"CPU {sort_key}"
    trimmed = name.replace(" Temp", "").replace(" temp", "").strip()
    return trimmed or name


def is_cpu_temperature_sensor(name: str) -> bool:
    """判断是否为 CPU 相关温度传感器（与开源版逻辑一致，仅排除进/排风等）。"""
    lowered = name.lower()
    if "temp" not in lowered and "temperature" not in lowered and "thermal" not in lowered:
        return False
    if any(keyword in lowered for keyword in NON_CPU_TEMP_KEYWORDS):
        return False
    return "cpu" in lowered or "processor" in lowered or re.search(
        r"\bproc\s*\d", lowered
    ) is not None


def _looks_like_cpu_temp_thresholds(reading: SensorReading) -> bool:
    """Dell CPU 温度阈值通常明显高于进风/排风（约 82/87°C）。"""
    warning_max = _parse_numeric(reading.warning_max)
    fault_max = _parse_numeric(reading.fault_max)
    if warning_max is None or fault_max is None:
        return False
    return warning_max >= 75 and fault_max >= 80


def _is_degrees_unit(unit: str) -> bool:
    lowered = unit.lower()
    return "degree" in lowered or lowered in {"c", "deg c", "celsius"}


def _pick_explicit_cpu_temps(readings: list[SensorReading]) -> list[CpuTemperature]:
    cpu_temps: list[CpuTemperature] = []
    seen_names: set[str] = set()

    for reading in readings:
        if not is_cpu_temperature_sensor(reading.name):
            continue
        if reading.name in seen_names:
            continue
        seen_names.add(reading.name)

        temperature = _parse_numeric(reading.value)
        sort_key = _cpu_sort_key(reading.name)
        cpu_temps.append(
            CpuTemperature(
                name=reading.name,
                label=_format_cpu_label(reading.name, sort_key),
                temperature=temperature,
                sort_key=sort_key,
                available=temperature is not None,
            )
        )

    cpu_temps.sort(key=lambda item: (item.sort_key, item.name))
    return cpu_temps


def _pick_dell_generic_cpu_temps(readings: list[SensorReading]) -> list[CpuTemperature]:
    """Dell ipmitool 常把 CPU 温度报成重复名称 Temp（与 iDRAC Web 的 CPU1/CPU2 对应）。"""
    cpu_temps: list[CpuTemperature] = []
    cpu_index = 0

    for reading in readings:
        if reading.name.strip().lower() != "temp":
            continue
        if not _is_degrees_unit(reading.unit):
            continue
        if not _looks_like_cpu_temp_thresholds(reading):
            continue

        cpu_index += 1
        temperature = _parse_numeric(reading.value)
        cpu_temps.append(
            CpuTemperature(
                name=f"CPU{cpu_index} Temp",
                label=f"CPU {cpu_index}",
                temperature=temperature,
                sort_key=cpu_index,
                available=temperature is not None,
            )
        )

    return cpu_temps


def parse_sdr_temperature_line(line: str) -> CpuTemperature | None:
    """解析 `ipmitool sdr type temperature` 输出，按 Processor 实体识别 CPU。"""
    stripped = line.strip()
    if not stripped or "|" not in stripped:
        return None

    parts = [part.strip() for part in stripped.split("|")]
    if len(parts) < 5:
        return None

    entity = parts[3]
    entity_match = re.match(r"(\d+)\.(\d+)", entity)
    if not entity_match:
        return None

    entity_type = int(entity_match.group(1))
    entity_instance = int(entity_match.group(2))
    if entity_type != 3:
        return None

    temperature = _parse_numeric(parts[4])
    return CpuTemperature(
        name=f"CPU{entity_instance} Temp",
        label=f"CPU {entity_instance}",
        temperature=temperature,
        sort_key=entity_instance,
        available=temperature is not None,
    )


def pick_cpu_temperatures_from_sdr(output: str) -> list[CpuTemperature]:
    cpu_temps: list[CpuTemperature] = []
    for line in output.splitlines():
        cpu = parse_sdr_temperature_line(line)
        if cpu is not None:
            cpu_temps.append(cpu)
    cpu_temps.sort(key=lambda item: (item.sort_key, item.name))
    return cpu_temps


def pick_cpu_temperatures(
    readings: list[SensorReading],
    sdr_output: str | None = None,
) -> list[CpuTemperature]:
    explicit = _pick_explicit_cpu_temps(readings)
    if explicit:
        return explicit

    generic = _pick_dell_generic_cpu_temps(readings)
    if generic:
        return generic

    if sdr_output:
        sdr_cpus = pick_cpu_temperatures_from_sdr(sdr_output)
        if sdr_cpus:
            return sdr_cpus

    return []


def get_hottest_cpu_temperature(
    cpu_temps: list[CpuTemperature],
) -> tuple[float | None, CpuTemperature | None]:
    available = [item for item in cpu_temps if item.available and item.temperature is not None]
    if not available:
        return None, None
    hottest = max(available, key=lambda item: item.temperature)  # type: ignore[arg-type, return-value]
    return hottest.temperature, hottest


def pick_cpu_temperature(readings: list[SensorReading]) -> tuple[float | None, str | None]:
    cpu_temps = pick_cpu_temperatures(readings)
    control_temp, hottest = get_hottest_cpu_temperature(cpu_temps)
    if hottest is not None:
        return control_temp, hottest.name

    for reading in readings:
        lowered = reading.name.lower()
        if "inlet temp" in lowered or "system board inlet" in lowered:
            return _parse_numeric(reading.value), reading.name

    return None, None


def classify_sensor_status(status: str) -> str:
    lowered = status.strip().lower()
    if lowered in {"ok", "0x0180", "0x0080"}:
        return "ok"
    if lowered in {"nc", "na", "ns", "no reading"}:
        return "unknown"
    if "cr" in lowered or "critical" in lowered or lowered in {"0x0140", "0x0240"}:
        return "critical"
    if "nr" in lowered or "warning" in lowered or lowered in {"0x0100", "0x0200"}:
        return "warning"
    return "unknown"


_FAN_STATUS_KEYWORDS = (
    "redundancy",
    "present",
    "status",
    "health",
    "member",
    "probe",
    "count",
)


def _is_physical_fan_rpm_sensor(name: str, unit: str) -> bool:
    """仅保留带编号的物理风扇 RPM 传感器，排除 Fan Redundancy 等状态项。"""
    lowered = name.lower()
    unit_lower = unit.lower()
    if "percent" in unit_lower or "usage" in lowered:
        return False
    if any(keyword in lowered for keyword in _FAN_STATUS_KEYWORDS):
        return False
    if re.search(r"fan\s*\d+", lowered):
        return True
    if "rpm" in lowered and re.search(r"\d+", lowered):
        return True
    return False


def pick_fan_readings(readings: list[SensorReading], *, min_rpm: float = 360) -> list[FanReading]:
    fans: list[FanReading] = []
    for reading in readings:
        if not _is_physical_fan_rpm_sensor(reading.name, reading.unit):
            continue
        rpm = _parse_numeric(reading.value)
        low_speed = rpm is not None and rpm < min_rpm
        fans.append(
            FanReading(
                name=reading.name.strip(),
                rpm=rpm,
                status=reading.status.strip(),
                available=rpm is not None,
                low_speed=low_speed,
            )
        )

    def fan_sort_key(item: FanReading) -> tuple[int, str]:
        match = re.search(r"fan\s*(\d+)", item.name, re.IGNORECASE)
        if match:
            return int(match.group(1)), item.name
        return 999, item.name

    fans.sort(key=fan_sort_key)
    return fans


def average_fan_rpm(fans: list[FanReading]) -> float | None:
    values = [fan.rpm for fan in fans if fan.rpm is not None]
    if not values:
        return None
    return sum(values) / len(values)


def pick_inlet_temperature(readings: list[SensorReading]) -> float | None:
    for reading in readings:
        lowered = reading.name.lower()
        if "inlet" in lowered and _is_degrees_unit(reading.unit):
            return _parse_numeric(reading.value)
    return None


def pick_exhaust_temperature(readings: list[SensorReading]) -> float | None:
    for reading in readings:
        lowered = reading.name.lower()
        if "exhaust" in lowered and _is_degrees_unit(reading.unit):
            return _parse_numeric(reading.value)
    return None


def pick_ambient_temperatures(readings: list[SensorReading]) -> list[AmbientTemperature]:
    result: list[AmbientTemperature] = []
    for label, keyword in (("进风", "inlet"), ("排风", "exhaust")):
        for reading in readings:
            lowered = reading.name.lower()
            if keyword in lowered and _is_degrees_unit(reading.unit):
                temp = _parse_numeric(reading.value)
                result.append(
                    AmbientTemperature(
                        label=label,
                        name=reading.name.strip(),
                        temperature=temp,
                        available=temp is not None,
                    )
                )
                break
    return result
