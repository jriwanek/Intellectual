# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.cpu import CPU


class GenericMachine(Machine):
    """Minimal machine composition useful for framework tests."""

    @classmethod
    def create(cls, cpu: CPU, *, clock_hz: int = 1_000_000) -> "GenericMachine":
        return cls(
            cpu=cpu,
            memory=MemoryBus(cpu.capabilities.address_width),
            io=IOBus(),
            clock=Clock(clock_hz),
        )
