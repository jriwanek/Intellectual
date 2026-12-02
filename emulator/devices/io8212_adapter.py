# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device
from emulator.devices.io8212 import Intel8212


class Intel8212PortAdapter(Device):
    """Expose one Intel 8212 as a single MCS-80 I/O port."""

    def __init__(self, port: Intel8212, *, output: bool) -> None:
        self.port = port
        self.output = bool(output)
        self.port.set_mode(self.output)
        self.port.set_device_select(False, True)

    def read(self, port: int) -> int:
        value = self.port.read_data()
        return 0 if value is None else value

    def peek(self, port: int) -> int:
        value = self.port.read_data()
        return 0 if value is None else value

    def write(self, port: int, value: int) -> None:
        if not self.output:
            return
        self.port.data_input = value & 0xFF
        self.port.data_latch = self.port.data_input
        self.port._notify_output()

    def reset(self) -> None:
        self.port.reset()
        self.port.set_mode(self.output)
        self.port.set_device_select(False, True)

    def tick(self, _cycles: int) -> None:
        return

    def save_state(self) -> dict[str, Any]:
        return {"output": self.output, "port": self.port.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if bool(state.get("output", self.output)) != self.output:
            raise ValueError("8212 adapter mode differs from saved state")
        self.port.load_state(state["port"])
