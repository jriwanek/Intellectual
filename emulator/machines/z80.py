# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.bus.z80 import Z80MemoryIOBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.zilogz80 import Z80
from emulator.devices.ram import RAM


class Z80CPMMachine(Machine):
    """Documented Z80 CP/M 2.2-compatible 64 KiB flat-memory machine.

    Provides the standard 64 KiB RAM address space (``0000H-FFFFH``) with
    CP/M page-zero conventions (``0000H`` warm boot, ``0005H`` BDOS entry,
    ``0100H`` TPA origin) and an 8-bit Z80 I/O port space through
    :class:`Z80MemoryIOBus`.
    """

    WARM_BOOT_VECTOR = 0x0000
    BDOS_ENTRY = 0x0005
    TPA_ORIGIN = 0x0100

    def __init__(
        self,
        *,
        cpu: Z80,
        memory: MemoryBus,
        io: IOBus,
        clock: Clock,
        bus: Z80MemoryIOBus,
    ) -> None:
        self.z80_bus = bus
        super().__init__(cpu=cpu, memory=memory, io=io, clock=clock)

    @classmethod
    def create(
        cls,
        *,
        program: bytes = b"",
        origin: int = 0x0000,
        clock_hz: int = 4_000_000,
        cpu_cls: type[Z80] = Z80,
    ) -> "Z80CPMMachine":
        memory = MemoryBus(16)
        ram = RAM(0x10000)
        memory.map(0x0000, 0xFFFF, ram, name="RAM")
        io = IOBus(8)
        bus = Z80MemoryIOBus(memory, io)
        cpu = cpu_cls(bus)
        machine = cls(cpu=cpu, memory=memory, io=io, clock=Clock(clock_hz), bus=bus)
        machine.add_device("ram", ram)
        if program:
            machine.load_program(program, origin=origin)
        return machine

    def load_program(self, program: bytes, *, origin: int = 0x0000) -> None:
        """Load a binary image into RAM at ``origin``."""
        if origin < 0 or origin + len(program) > 0x10000:
            raise ValueError("program does not fit in 64 KiB Z80 memory")
        for offset, byte in enumerate(program):
            self.memory.write(origin + offset, byte & 0xFF)

    def load_com(self, image: bytes, *, stack_pointer: int = 0xF000) -> None:
        """Load a CP/M .COM image at 0100H and initialize PC/SP."""
        self.load_program(image, origin=self.TPA_ORIGIN)
        self.cpu.pc = self.TPA_ORIGIN
        self.cpu.sp = stack_pointer & 0xFFFF

    def request_nmi(self) -> None:
        """Assert a non-maskable interrupt request on the Z80 core."""
        self.cpu.request_nmi()

    def request_int(self, vector_or_opcode: int = 0xFF) -> None:
        """Assert a maskable interrupt request with the supplied bus byte."""
        self.cpu.request_int(vector_or_opcode & 0xFF)

    def clear_int(self) -> None:
        """Clear a pending maskable interrupt request."""
        self.cpu.clear_int()

    def save_state(self) -> dict[str, Any]:
        return super().save_state()
