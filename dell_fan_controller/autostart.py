"""Windows 当前用户开机自启动。"""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

from dell_fan_controller.paths import get_app_root

APP_REGISTRY_NAME = "DellFanController"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def is_supported() -> bool:
    return sys.platform == "win32"


def build_launch_command(*, minimized: bool = True) -> str:
    minimized_arg = " --minimized" if minimized else ""
    if getattr(sys, "frozen", False):
        launcher = Path(sys.executable).resolve()
        return f'"{launcher}"{minimized_arg}'
    root = get_app_root()
    main_py = root / "main.py"
    launcher = Path(sys.executable)
    if launcher.name.lower() == "python.exe":
        pythonw = launcher.with_name("pythonw.exe")
        if pythonw.is_file():
            launcher = pythonw
    return f'"{launcher}" "{main_py}"{minimized_arg}'


def is_enabled() -> bool:
    if not is_supported():
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_REGISTRY_NAME)
            return True
    except OSError:
        return False


def set_enabled(enabled: bool) -> None:
    if not is_supported():
        raise RuntimeError("当前系统不支持开机自启动")
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        _RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(
                key,
                APP_REGISTRY_NAME,
                0,
                winreg.REG_SZ,
                build_launch_command(minimized=True),
            )
        else:
            try:
                winreg.DeleteValue(key, APP_REGISTRY_NAME)
            except FileNotFoundError:
                pass
