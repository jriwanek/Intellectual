# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Adapter that lets a Z80 core use the generic memory and I/O buses.

This is bus plumbing, not a machine: it only translates the :class:`Z80Bus`
protocol to :class:`MemoryBus` and :class:`IOBus` accesses.
"""

from __future__ import annotations

from .io import IOBus
from .memory import MemoryBus


class Z80MemoryIOBus:
    """:class:`emulator.cpu.zilogz80.Z80Bus` over a :class:`MemoryBus` and an :class:`IOBus`.

    The Z80 puts a 16-bit address on the port bus; only the low eight bits select
    a port here.  A port with no device reads as ``0FFH`` and ignores writes, like
    an undriven data bus.
    """

    def __init__(self, memory: MemoryBus, io: IOBus) -> None:
        self.memory = memory
        self.io = io

    def read_program(self, address: int) -> int:
        return self.memory.read(address & 0xFFFF)

    def peek_program(self, address: int) -> int:
        return self.memory.peek(address & 0xFFFF)

    def write_program(self, address: int, value: int) -> None:
        self.memory.write(address & 0xFFFF, value & 0xFF)

    def read_port(self, port: int) -> int:
        try:
            return self.io.read(port & 0xFF)
        except KeyError:
            return 0xFF

    def peek_port(self, port: int) -> int:
        try:
            return self.io.peek(port & 0xFF)
        except KeyError:
            return 0xFF

    def write_port(self, port: int, value: int) -> None:
        try:
            self.io.write(port & 0xFF, value & 0xFF)
        except KeyError:
            pass
