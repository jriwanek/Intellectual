# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Callable

from emulator.devices.device import Device


class SerialEndpoint(Device):
    """Byte-oriented endpoint contract used by serial controllers."""

    name = "serial-endpoint"

    def __init__(self) -> None:
        self._rx = deque()
        self._tx_observers: list[Callable[[int], None]] = []
        self._rx_observers: list[Callable[[int], None]] = []

    def send(self, value: int) -> None:
        for observer in tuple(self._tx_observers):
            observer(value & 0xFF)

    def receive(self, value: int) -> None:
        value &= 0xFF
        self._rx.append(value)
        for observer in tuple(self._rx_observers):
            observer(value)

    def receive_bytes(self, data: bytes) -> None:
        for value in data:
            self.receive(value)

    def read_received(self) -> int | None:
        return self._rx.popleft() if self._rx else None

    def pending_received(self) -> int:
        return len(self._rx)

    def add_receive_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._rx_observers:
            self._rx_observers.append(observer)

    def remove_receive_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._rx_observers:
            self._rx_observers.remove(observer)

    def add_transmit_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._tx_observers:
            self._tx_observers.append(observer)

    def remove_transmit_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._tx_observers:
            self._tx_observers.remove(observer)

    def save_state(self):
        return {"rx": bytes(self._rx)}

    def load_state(self, state):
        self._rx.clear()
        self._rx.extend(bytes(state.get("rx", b"")))


class VirtualSerialEndpoint(SerialEndpoint):
    """Deterministic virtual endpoint for loopback and replay tests."""

    name = "virtual-serial"

    def connect(self, other: "VirtualSerialEndpoint") -> None:
        self.add_transmit_observer(other.receive)

    def disconnect(self, other: "VirtualSerialEndpoint") -> None:
        self.remove_transmit_observer(other.receive)


class SerialLogEndpoint(SerialEndpoint):
    """Serial endpoint that records transmitted bytes for deterministic tests."""

    name = "serial-log"

    def __init__(self) -> None:
        super().__init__()
        self.log = bytearray()
        self.add_transmit_observer(self.log.append)

    def clear(self) -> None:
        self.log.clear()
