# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import socket
from typing import Any

from .serial_endpoint import SerialEndpoint


class HostSerialEndpoint(SerialEndpoint):
    """Optional pyserial-backed host serial endpoint.

    pyserial is deliberately optional: the emulator remains usable without
    host-serial support installed. Polling is deterministic from the emulator
    side because bytes are only consumed during ``tick()``.
    """

    name = "host-serial"

    def __init__(self, port: str, *, baudrate: int = 9600, timeout: float = 0.0) -> None:
        super().__init__()
        self.port = str(port)
        self.baudrate = int(baudrate)
        self.timeout = float(timeout)
        self._serial = None

    @property
    def connected(self) -> bool:
        return self._serial is not None

    def open(self) -> None:
        if self._serial is not None:
            return
        try:
            import serial  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Host serial support requires the optional 'pyserial' package"
            ) from exc
        self._serial = serial.Serial(self.port, self.baudrate, timeout=self.timeout)

    def close(self) -> None:
        if self._serial is not None:
            self._serial.close()
            self._serial = None

    def send(self, value: int) -> None:
        super().send(value)
        if self._serial is not None:
            self._serial.write(bytes((value & 0xFF,)))

    def tick(self, _cycles: int) -> None:
        if self._serial is None:
            return
        waiting = int(getattr(self._serial, "in_waiting", 0))
        if waiting:
            self.receive_bytes(self._serial.read(waiting))

    def save_state(self) -> dict[str, Any]:
        state: dict[str, Any] = dict(super().save_state())
        state.update({"port": self.port, "baudrate": self.baudrate, "timeout": self.timeout})
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self.port = str(state.get("port", self.port))
        self.baudrate = int(state.get("baudrate", self.baudrate))
        self.timeout = float(state.get("timeout", self.timeout))


class TCPSerialEndpoint(SerialEndpoint):
    """Non-blocking TCP serial endpoint supporting client or server mode."""

    name = "tcp-serial"

    def __init__(self, host: str = "127.0.0.1", port: int = 0, *, server: bool = False) -> None:
        super().__init__()
        self.host = str(host)
        self.port = int(port)
        self.server = bool(server)
        self._listener: socket.socket | None = None
        self._socket: socket.socket | None = None

    @property
    def connected(self) -> bool:
        return self._socket is not None

    def open(self) -> None:
        if self.server:
            if self._listener is None:
                self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self._listener.bind((self.host, self.port))
                self._listener.listen(1)
                self._listener.setblocking(False)
                self.port = self._listener.getsockname()[1]
        elif self._socket is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setblocking(False)
            try:
                sock.connect((self.host, self.port))
            except BlockingIOError:
                pass
            self._socket = sock

    def close(self) -> None:
        for sock in (self._socket, self._listener):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        self._socket = None
        self._listener = None

    def _accept(self) -> None:
        if self._listener is None or self._socket is not None:
            return
        try:
            sock, _ = self._listener.accept()
        except BlockingIOError:
            return
        sock.setblocking(False)
        self._socket = sock

    def send(self, value: int) -> None:
        super().send(value)
        if self._socket is None:
            return
        try:
            self._socket.send(bytes((value & 0xFF,)))
        except (BlockingIOError, BrokenPipeError, ConnectionResetError):
            self.close()

    def tick(self, _cycles: int) -> None:
        self._accept()
        if self._socket is None:
            return
        try:
            while True:
                data = self._socket.recv(4096)
                if not data:
                    self.close()
                    return
                self.receive_bytes(data)
                if len(data) < 4096:
                    break
        except BlockingIOError:
            return
        except (ConnectionResetError, OSError):
            self.close()

    def save_state(self) -> dict[str, Any]:
        state: dict[str, Any] = dict(super().save_state())
        state.update({"host": self.host, "port": self.port, "server": self.server})
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self.host = str(state.get("host", self.host))
        self.port = int(state.get("port", self.port))
        self.server = bool(state.get("server", self.server))
