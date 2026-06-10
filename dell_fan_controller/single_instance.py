"""防止重复启动，并支持再次运行时将已有窗口唤到前台。"""

from __future__ import annotations

import socket
import threading
from typing import Callable

_INSTANCE_PORT = 47631
_SHOW_SIGNAL = b"SHOW"


class SingleInstance:
    def __init__(self, on_show: Callable[[], None]) -> None:
        self._on_show = on_show
        self._sock: socket.socket | None = None
        self._listener: threading.Thread | None = None
        self._running = False

    def acquire(self) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("127.0.0.1", _INSTANCE_PORT))
        except OSError:
            sock.close()
            self._notify_existing()
            return False

        self._sock = sock
        self._running = True
        self._listener = threading.Thread(target=self._listen, daemon=True)
        self._listener.start()
        return True

    def release(self) -> None:
        self._running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _notify_existing(self) -> None:
        try:
            client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            client.sendto(_SHOW_SIGNAL, ("127.0.0.1", _INSTANCE_PORT))
            client.close()
        except OSError:
            pass

    def _listen(self) -> None:
        if self._sock is None:
            return
        self._sock.settimeout(1.0)
        while self._running:
            try:
                data, _ = self._sock.recvfrom(1024)
            except TimeoutError:
                continue
            except OSError:
                break
            if data == _SHOW_SIGNAL:
                self._on_show()
