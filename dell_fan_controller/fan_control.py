# Copyright 2026 Dell Fans Controller Python Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# 手动设速 / 恢复自动流程参考自 cw1997/dell_fans_controller (Apache 2.0).
"""风扇控制高层封装。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from dell_fan_controller.ipmi_client import IpmiClient, IpmiResult


Target = int | Literal["auto"]


@dataclass
class ApplyResult:
    ok: bool
    message: str
    target: Target | None = None


class FanController:
    def __init__(self, client: IpmiClient) -> None:
        self.client = client
        self._last_target: Target | None = None

    @property
    def last_target(self) -> Target | None:
        return self._last_target

    def reset_last_target(self) -> None:
        self._last_target = None

    def apply_target(self, target: Target) -> ApplyResult:
        if target == self._last_target:
            return ApplyResult(True, "目标未变化，跳过下发", target)

        if target == "auto":
            result = self.client.enable_auto_mode()
            if result.ok:
                self._last_target = "auto"
                return ApplyResult(True, "已恢复 iDRAC 自动调速", "auto")
            return ApplyResult(False, result.stderr or "恢复自动模式失败")

        disable = self.client.disable_auto_mode()
        if not disable.ok:
            return ApplyResult(False, disable.stderr or "关闭自动模式失败")

        set_result = self.client.set_fan_speed(int(target))
        if not set_result.ok:
            return ApplyResult(False, set_result.stderr or "设置风扇转速失败")

        self._last_target = int(target)
        return ApplyResult(True, f"风扇转速已设为 {target}%", int(target))

    def set_manual_speed(self, percent: int) -> ApplyResult:
        return self.apply_target(max(0, min(100, int(percent))))

    def reset_to_auto(self) -> ApplyResult:
        self._last_target = None
        return self.apply_target("auto")

    def refresh_sensors(self) -> IpmiResult:
        return self.client.get_sensors()

    def refresh_sdr_temperature(self) -> IpmiResult:
        return self.client.get_sdr_temperature()
