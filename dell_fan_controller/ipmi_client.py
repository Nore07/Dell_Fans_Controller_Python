# Copyright 2026 Dell Fans Controller Python Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# IPMI raw 命令序列参考自 cw1997/dell_fans_controller (Apache 2.0):
# https://github.com/cw1997/dell_fans_controller
"""通过 ipmitool 与 Dell iDRAC 通信。"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from dell_fan_controller.paths import resolve_ipmitool_path


@dataclass
class IpmiResult:
    ok: bool
    stdout: str
    stderr: str
    returncode: int


class IpmiClient:
    def __init__(
        self,
        ip: str,
        user: str,
        password: str,
        ipmitool_path: Path | None = None,
    ) -> None:
        self.ip = ip
        self.user = user
        self.password = password
        self.ipmitool_path = Path(ipmitool_path or resolve_ipmitool_path())

    def is_available(self) -> bool:
        return self.ipmitool_path.is_file()

    def ipmitool_display_path(self) -> str:
        return str(self.ipmitool_path)

    def _run(self, args: list[str], timeout: int = 45) -> IpmiResult:
        if not self.is_available():
            return IpmiResult(
                ok=False,
                stdout="",
                stderr=f"未找到 ipmitool: {self.ipmitool_path}",
                returncode=-1,
            )

        cmd = [
            str(self.ipmitool_path),
            "-I",
            "lanplus",
            "-H",
            self.ip,
            "-U",
            self.user,
            "-P",
            self.password,
            *args,
        ]
        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return IpmiResult(ok=False, stdout="", stderr="IPMI 命令超时", returncode=-1)
        except OSError as exc:
            return IpmiResult(ok=False, stdout="", stderr=str(exc), returncode=-1)

        return IpmiResult(
            ok=completed.returncode == 0,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            returncode=completed.returncode,
        )

    def get_sensors(self) -> IpmiResult:
        return self._run(["sensor"])

    def get_sdr_temperature(self) -> IpmiResult:
        return self._run(["sdr", "type", "temperature"])

    def disable_auto_mode(self) -> IpmiResult:
        return self._run(["raw", "0x30", "0x30", "0x01", "0x00"])

    def enable_auto_mode(self) -> IpmiResult:
        return self._run(["raw", "0x30", "0x30", "0x01", "0x01"])

    def set_fan_speed(self, percent: int) -> IpmiResult:
        value = max(0, min(100, int(percent)))
        return self._run(["raw", "0x30", "0x30", "0x02", "0xff", f"0x{value:02x}"])
