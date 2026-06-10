"""系统托盘图标。"""

from __future__ import annotations

import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw

from dell_fan_controller.gui.theme import COLORS


def create_tray_image(size: int = 64) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = 8
    accent = COLORS["accent"].lstrip("#")
    fill = tuple(int(accent[i : i + 2], 16) for i in (0, 2, 4)) + (255,)
    draw.ellipse((margin, margin, size - margin, size - margin), fill=fill)
    inner = size // 2
    draw.ellipse((inner - 7, inner - 7, inner + 7, inner + 7), fill=(18, 21, 28, 255))
    return image


class TrayIcon:
    def __init__(
        self,
        *,
        title: str,
        on_show: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._title = title
        self._on_show = on_show
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return

        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self._show, default=True),
            pystray.MenuItem("退出", self._quit),
        )
        self._icon = pystray.Icon(
            "dell_fan_controller",
            create_tray_image(),
            self._title,
            menu,
        )
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._icon is not None:
            self._icon.stop()
        self._icon = None
        self._thread = None

    def update_title(self, title: str) -> None:
        self._title = title
        if self._icon is not None:
            self._icon.title = title

    def notify(self, title: str, message: str) -> None:
        if self._icon is not None:
            self._icon.notify(message, title)

    def _show(self, icon: pystray.Icon | None = None, item: pystray.MenuItem | None = None) -> None:
        self._on_show()

    def _quit(self, icon: pystray.Icon | None = None, item: pystray.MenuItem | None = None) -> None:
        self._on_quit()
