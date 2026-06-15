"""读写 config.ini 配置。"""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path

from dell_fan_controller.paths import get_app_root


@dataclass
class IpmiConfig:
    ip: str = "127.0.0.1"
    user: str = "root"
    password: str = "calvin"


@dataclass
class SourceThermostatConfig:
    enabled: bool = True
    promax: int = 70
    max_temp: int = 65
    min_temp: int = 55
    maxz: int = 30
    minz: int = 15


@dataclass
class ThermostatConfig:
    cpu: SourceThermostatConfig
    inlet: SourceThermostatConfig
    exhaust: SourceThermostatConfig
    interval: int = 10


@dataclass
class MonitoringConfig:
    fan_min_rpm: int = 360


@dataclass
class LoggingConfig:
    enabled: bool = True
    retention_days: int = 30


@dataclass
class AppConfig:
    ipmi: IpmiConfig
    thermostat: ThermostatConfig
    monitoring: MonitoringConfig
    logging: LoggingConfig
    mode: str = "thermostat"
    autostart: bool = False
    auto_monitor: bool = False
    silent_start: bool = False


def _parse_bool(value: str, default: bool = False) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _load_source(section: dict, defaults: SourceThermostatConfig) -> SourceThermostatConfig:
    enabled_raw = section.get("enabled")
    return SourceThermostatConfig(
        enabled=_parse_bool(enabled_raw, defaults.enabled) if enabled_raw is not None else defaults.enabled,
        promax=int(section.get("promax", defaults.promax)),
        max_temp=int(section.get("max", defaults.max_temp)),
        min_temp=int(section.get("min", defaults.min_temp)),
        maxz=int(section.get("maxz", defaults.maxz)),
        minz=int(section.get("minz", defaults.minz)),
    )


class ConfigManager:
    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or (get_app_root() / "config.ini")
        self._parser = configparser.ConfigParser()

    def load(self) -> AppConfig:
        if self.config_path.exists():
            self._parser.read(self.config_path, encoding="utf-8")
        else:
            self._parser.read_dict(self._default_sections())
            self.save(self._default_app_config())

        thermo = self._parser["thermostat"] if "thermostat" in self._parser else {}
        sources = self._parser["thermostat_sources"] if "thermostat_sources" in self._parser else {}
        inlet = self._parser["inlet_thermostat"] if "inlet_thermostat" in self._parser else {}
        exhaust = self._parser["exhaust_thermostat"] if "exhaust_thermostat" in self._parser else {}
        monitoring = self._parser["monitoring"] if "monitoring" in self._parser else {}
        logging_cfg = self._parser["logging"] if "logging" in self._parser else {}
        ipmi = self._parser["ipmi"] if "ipmi" in self._parser else {}
        settings = self._parser["settings"] if "settings" in self._parser else {}

        cpu_defaults = SourceThermostatConfig(
            enabled=True,
            promax=int(thermo.get("promax", 70)),
            max_temp=int(thermo.get("max", 65)),
            min_temp=int(thermo.get("min", 55)),
            maxz=int(thermo.get("maxz", 30)),
            minz=int(thermo.get("minz", 15)),
        )
        cpu_enabled = sources.get("cpu")
        if cpu_enabled is not None:
            cpu_defaults.enabled = _parse_bool(cpu_enabled, True)

        autostart_val = _parse_bool(settings.get("autostart", "0"), False)
        auto_monitor_raw = settings.get("auto_monitor")
        if auto_monitor_raw is None:
            auto_monitor_val = autostart_val
        else:
            auto_monitor_val = _parse_bool(auto_monitor_raw, False)

        silent_start_raw = settings.get("silent_start")
        if silent_start_raw is None:
            silent_start_val = autostart_val
        else:
            silent_start_val = _parse_bool(silent_start_raw, False)

        return AppConfig(
            ipmi=IpmiConfig(
                ip=ipmi.get("ip", "127.0.0.1"),
                user=ipmi.get("user", "root"),
                password=ipmi.get("password", "calvin"),
            ),
            thermostat=ThermostatConfig(
                cpu=_load_source({**thermo, "enabled": str(int(cpu_defaults.enabled))}, cpu_defaults),
                inlet=_load_source(
                    {
                        **inlet,
                        "enabled": sources.get("inlet", "0"),
                        "promax": inlet.get("promax", "45"),
                        "max": inlet.get("max", "38"),
                        "min": inlet.get("min", "22"),
                        "maxz": inlet.get("maxz", "35"),
                        "minz": inlet.get("minz", "15"),
                    },
                    SourceThermostatConfig(
                        enabled=False,
                        promax=45,
                        max_temp=38,
                        min_temp=22,
                        maxz=35,
                        minz=15,
                    ),
                ),
                exhaust=_load_source(
                    {
                        **exhaust,
                        "enabled": sources.get("exhaust", "0"),
                        "promax": exhaust.get("promax", "65"),
                        "max": exhaust.get("max", "55"),
                        "min": exhaust.get("min", "35"),
                        "maxz": exhaust.get("maxz", "40"),
                        "minz": exhaust.get("minz", "20"),
                    },
                    SourceThermostatConfig(
                        enabled=False,
                        promax=65,
                        max_temp=55,
                        min_temp=35,
                        maxz=40,
                        minz=20,
                    ),
                ),
                interval=int(thermo.get("interval", 10)),
            ),
            monitoring=MonitoringConfig(
                fan_min_rpm=int(monitoring.get("fan_min_rpm", 360)),
            ),
            logging=LoggingConfig(
                enabled=_parse_bool(logging_cfg.get("enabled", "1"), True),
                retention_days=int(logging_cfg.get("retention_days", 30)),
            ),
            mode=settings.get("mode", "thermostat"),
            autostart=autostart_val,
            auto_monitor=auto_monitor_val,
            silent_start=silent_start_val,
        )

    def _default_sections(self) -> dict:
        return {
            "ipmi": {"ip": "127.0.0.1", "user": "root", "password": "calvin"},
            "thermostat": {
                "promax": "70",
                "max": "65",
                "min": "55",
                "maxz": "30",
                "minz": "15",
                "interval": "10",
            },
            "thermostat_sources": {"cpu": "1", "inlet": "0", "exhaust": "0"},
            "inlet_thermostat": {
                "promax": "45",
                "max": "38",
                "min": "22",
                "maxz": "35",
                "minz": "15",
            },
            "exhaust_thermostat": {
                "promax": "65",
                "max": "55",
                "min": "35",
                "maxz": "40",
                "minz": "20",
            },
            "monitoring": {"fan_min_rpm": "360"},
            "logging": {"enabled": "1", "retention_days": "30"},
            "settings": {
                "mode": "thermostat",
                "autostart": "0",
                "auto_monitor": "0",
                "silent_start": "0",
            },
        }

    def _default_app_config(self) -> AppConfig:
        return AppConfig(
            ipmi=IpmiConfig(),
            thermostat=ThermostatConfig(
                cpu=SourceThermostatConfig(),
                inlet=SourceThermostatConfig(
                    enabled=False,
                    promax=45,
                    max_temp=38,
                    min_temp=22,
                    maxz=35,
                    minz=15,
                ),
                exhaust=SourceThermostatConfig(
                    enabled=False,
                    promax=65,
                    max_temp=55,
                    min_temp=35,
                    maxz=40,
                    minz=20,
                ),
            ),
            monitoring=MonitoringConfig(),
            logging=LoggingConfig(),
        )

    def save(self, config: AppConfig) -> None:
        self._parser["ipmi"] = {
            "ip": config.ipmi.ip,
            "user": config.ipmi.user,
            "password": config.ipmi.password,
        }
        self._parser["thermostat"] = {
            "promax": str(config.thermostat.cpu.promax),
            "max": str(config.thermostat.cpu.max_temp),
            "min": str(config.thermostat.cpu.min_temp),
            "maxz": str(config.thermostat.cpu.maxz),
            "minz": str(config.thermostat.cpu.minz),
            "interval": str(config.thermostat.interval),
        }
        self._parser["thermostat_sources"] = {
            "cpu": "1" if config.thermostat.cpu.enabled else "0",
            "inlet": "1" if config.thermostat.inlet.enabled else "0",
            "exhaust": "1" if config.thermostat.exhaust.enabled else "0",
        }
        self._parser["inlet_thermostat"] = {
            "promax": str(config.thermostat.inlet.promax),
            "max": str(config.thermostat.inlet.max_temp),
            "min": str(config.thermostat.inlet.min_temp),
            "maxz": str(config.thermostat.inlet.maxz),
            "minz": str(config.thermostat.inlet.minz),
        }
        self._parser["exhaust_thermostat"] = {
            "promax": str(config.thermostat.exhaust.promax),
            "max": str(config.thermostat.exhaust.max_temp),
            "min": str(config.thermostat.exhaust.min_temp),
            "maxz": str(config.thermostat.exhaust.maxz),
            "minz": str(config.thermostat.exhaust.minz),
        }
        self._parser["monitoring"] = {
            "fan_min_rpm": str(config.monitoring.fan_min_rpm),
        }
        self._parser["logging"] = {
            "enabled": "1" if config.logging.enabled else "0",
            "retention_days": str(config.logging.retention_days),
        }
        self._parser["settings"] = {
            "mode": config.mode,
            "autostart": "1" if config.autostart else "0",
            "auto_monitor": "1" if config.auto_monitor else "0",
            "silent_start": "1" if config.silent_start else "0",
        }
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with self.config_path.open("w", encoding="utf-8") as handle:
            self._parser.write(handle)
