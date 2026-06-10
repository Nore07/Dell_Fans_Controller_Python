# Copyright 2026 Dell Fans Controller Python Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# ipmitool 目录布局 (Dell/SysMgt/bmc/) 与上游 dell_fans_controller 保持一致.
"""解析项目内 ipmitool.exe 路径。"""

from __future__ import annotations

import sys
from pathlib import Path

IPMITOOL_RELATIVE = Path("Dell") / "SysMgt" / "bmc" / "ipmitool.exe"


def get_app_root() -> Path:
    """应用程序根目录：开发时为项目根；打包后为 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _candidate_roots() -> list[Path]:
    roots: list[Path] = [get_app_root()]

    if sys.argv:
        entry = Path(sys.argv[0]).resolve()
        if entry.is_file():
            roots.append(entry.parent)

    cwd = Path.cwd()
    roots.append(cwd)

    unique: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        resolved = root.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(resolved)
    return unique


def resolve_ipmitool_path() -> Path:
    for root in _candidate_roots():
        candidate = root / IPMITOOL_RELATIVE
        if candidate.is_file():
            return candidate
    return _candidate_roots()[0] / IPMITOOL_RELATIVE


def ipmitool_is_available(path: Path | None = None) -> bool:
    target = path or resolve_ipmitool_path()
    return target.is_file()
