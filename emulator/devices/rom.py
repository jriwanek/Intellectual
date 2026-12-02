# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class ROM(Device):
    name = "rom"

    def __init__(self, data: bytes | bytearray, *, read_wait_states: int = 0) -> None:
        if not data:
            raise ValueError("ROM must not be empty")
        if read_wait_states < 0:
            raise ValueError("wait states must not be negative")
        self.data = bytes(data)
        self.read_wait_states = int(read_wait_states)

    @property
    def size(self) -> int:
        return len(self.data)

    def read(self, offset: int) -> int:
        if not 0 <= offset < self.size:
            raise IndexError(offset)
        return self.data[offset]

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        if operation == "read":
            return self.read_wait_states
        if operation == "write":
            return 0
        raise ValueError(f"unsupported ROM access operation: {operation}")

    def peek(self, offset: int) -> int:
        if not 0 <= offset < self.size:
            raise IndexError(offset)
        return self.data[offset]

    def write(self, offset: int, value: int) -> None:
        raise PermissionError("cannot write to ROM")

    def save_state(self) -> dict[str, Any]:
        return {}

    def load_state(self, state: dict[str, Any]) -> None:
        if state:
            raise ValueError("ROM has no mutable state")
