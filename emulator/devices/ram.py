# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class RAM(Device):
    name = "ram"

    def __init__(
        self, size: int, *, fill: int = 0x00, read_wait_states: int = 0, write_wait_states: int = 0
    ) -> None:
        if size <= 0:
            raise ValueError("RAM size must be positive")
        if not 0 <= fill <= 0xFF:
            raise ValueError("fill must be an 8-bit value")
        if read_wait_states < 0 or write_wait_states < 0:
            raise ValueError("wait states must not be negative")
        self.size = size
        self.fill = fill
        self.read_wait_states = int(read_wait_states)
        self.write_wait_states = int(write_wait_states)
        self.data = bytearray([fill]) * size

    def read(self, offset: int) -> int:
        return self.data[self._check(offset)]

    def peek(self, offset: int) -> int:
        return self.data[self._check(offset)]

    def write(self, offset: int, value: int) -> None:
        if not 0 <= value <= 0xFF:
            raise ValueError("RAM value must be an 8-bit integer")
        self.data[self._check(offset)] = value

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        if operation == "read":
            return self.read_wait_states
        if operation == "write":
            return self.write_wait_states
        raise ValueError(f"unsupported RAM access operation: {operation}")

    def reset(self) -> None:
        self.data[:] = bytes([self.fill]) * self.size

    def save_state(self) -> dict[str, Any]:
        return {"data": bytes(self.data)}

    def load_state(self, state: dict[str, Any]) -> None:
        data = bytes(state["data"])
        if len(data) != self.size:
            raise ValueError("RAM size differs from saved state")
        self.data[:] = data

    def _check(self, offset: int) -> int:
        if not 0 <= offset < self.size:
            raise IndexError(offset)
        return offset
