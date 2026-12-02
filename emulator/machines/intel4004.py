# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, cast

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.intel4004 import Intel4004
from emulator.devices.mcs4 import MCS4Bus
from emulator.devices.mcs40 import Intel4265, Intel4269


class Intel4004Machine(Machine):
    """Intel 4004 machine composition used by the GUI and applications."""

    def __init__(
        self, cpu: Intel4004, bus: MCS4Bus, memory: MemoryBus, io: IOBus, clock: Clock
    ) -> None:
        super().__init__(cpu=cpu, memory=memory, io=io, clock=clock)
        self.mcs4_bus = bus

    @classmethod
    def create(
        cls, *, program: bytes = b"", ram_banks: int = 1, clock_hz: int = 500_000
    ) -> "Intel4004Machine":
        bus = MCS4Bus(program, ram_banks=ram_banks)
        cpu = Intel4004(cast(Any, bus))
        memory = MemoryBus(12)
        memory.map(0, 0xFFF, _ProgramMemory(bus.program), name="PROGRAM")
        return cls(cpu, bus, memory, IOBus(), Clock(clock_hz))

    def attach_4265(self, device: Intel4265 | None = None) -> Intel4265:
        """Attach a 4265 to the MCS-4 memory/I/O instruction path."""
        device = device if device is not None else Intel4265(memory=bytearray(256))
        self.mcs4_bus.attach_4265(device)
        return device

    def attach_4269(self, device: Intel4269 | None = None) -> Intel4269:
        """Attach an Intel 4269 at CM-RAM address #1."""
        device = device if device is not None else Intel4269()
        self.mcs4_bus.attach_4269(device)
        return device

    def attach_4308(self, device=None):
        from emulator.devices.mcs40 import Intel4308

        device = device if device is not None else Intel4308()
        self.mcs4_bus.attach_4308(device)
        return device

    def reset(self) -> None:
        self.cpu.reset()
        self.memory.reset()
        self.io.reset()
        for device in self.devices.values():
            device.reset()
        self.clock.reset()
        self.events.publish(
            __import__("emulator.core.events", fromlist=["Event"]).Event("machine_reset")
        )

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state["mcs4_bus"] = {
            "program": bytes(self.mcs4_bus.program),
            "rom_inputs": list(self.mcs4_bus.rom_inputs),
            "rom_outputs": list(self.mcs4_bus.rom_outputs),
            "ram": [[dev.save_state() for dev in bank] for bank in self.mcs4_bus.ram],
            "external_4265": None
            if self.mcs4_bus.external_4265 is None
            else self.mcs4_bus.external_4265.save_state(),
            "external_4269": None
            if self.mcs4_bus.external_4269 is None
            else self.mcs4_bus.external_4269.save_state(),
            "rom_4308": {
                chip: device.save_state() for chip, device in self.mcs4_bus.rom_4308.items()
            },
        }
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        saved = state["mcs4_bus"]
        self.mcs4_bus.program[:] = saved["program"]
        self.mcs4_bus.rom_inputs[:] = saved["rom_inputs"]
        self.mcs4_bus.rom_outputs[:] = saved["rom_outputs"]
        for bank, saved_bank in zip(self.mcs4_bus.ram, saved["ram"]):
            for dev, dev_state in zip(bank, saved_bank):
                dev.load_state(dev_state)
        if saved.get("external_4265") is not None:
            if self.mcs4_bus.external_4265 is None:
                self.attach_4265()
            assert self.mcs4_bus.external_4265 is not None
            self.mcs4_bus.external_4265.load_state(saved["external_4265"])
        if saved.get("external_4269") is not None:
            if self.mcs4_bus.external_4269 is None:
                self.attach_4269()
            assert self.mcs4_bus.external_4269 is not None
            self.mcs4_bus.external_4269.load_state(saved["external_4269"])
        for chip, device_state in saved.get("rom_4308", {}).items():
            chip = int(chip)
            device = self.mcs4_bus.rom_4308.get(chip)
            if device is None:
                from emulator.devices.mcs40 import Intel4308

                device = self.attach_4308(Intel4308(chip=chip))
            device.load_state(device_state)


class _ProgramMemory:
    def __init__(self, data: bytearray) -> None:
        self.data = data

    def read(self, offset: int) -> int:
        return self.data[offset & 0xFFF]

    def peek(self, offset: int) -> int:
        return self.read(offset)

    def write(self, offset: int, value: int) -> None:
        self.data[offset & 0xFFF] = value & 0xFF

    def attach_4308(self, device=None):
        from emulator.devices.mcs40 import Intel4308

        device = device if device is not None else Intel4308()
        cast(Any, self).mcs4_bus.attach_4308(device)
        return device

    def reset(self) -> None:
        pass

    def save_state(self) -> dict[str, Any]:
        return {"data": bytes(self.data)}

    def load_state(self, state: dict[str, Any]) -> None:
        self.data[:] = state["data"]
