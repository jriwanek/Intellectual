# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, cast

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.intel4040 import Intel4040
from emulator.devices.mcs40 import (
    Intel4201,
    Intel4265,
    Intel4269,
    Intel4289,
    Intel4289TimingAdapter,
    Intel4316,
    Intel4702,
    MCS40Bus,
)

from .intel4004 import _ProgramMemory


class Intel4040Machine(Machine):
    """Intel 4040 machine composition used by the GUI and applications."""

    def __init__(
        self, cpu: Intel4040, bus: MCS40Bus, memory: MemoryBus, io: IOBus, clock: Clock
    ) -> None:
        super().__init__(cpu=cpu, memory=memory, io=io, clock=clock)
        self.mcs40_bus = bus
        self.mcs40_4201: Any = None
        self.mcs40_4289: Any = None
        self.mcs40_timing_events = ()

    @classmethod
    def create(
        cls, *, program: bytes = b"", ram_banks: int = 1, clock_hz: int = 500_000
    ) -> "Intel4040Machine":
        bus = MCS40Bus(program, ram_banks=ram_banks)
        cpu = Intel4040(cast(Any, bus))
        memory = MemoryBus(13)
        memory.map(0, 0x1FFF, _ProgramMemory(bus.program), name="PROGRAM")
        return cls(cpu, bus, memory, IOBus(), Clock(clock_hz))

    def attach_4269(self, device: Intel4269 | None = None) -> Intel4269:
        """Attach an Intel 4269 at CM-RAM address #1."""
        device = device if device is not None else Intel4269()
        self.mcs40_bus.attach_4269(device)
        return device

    def attach_4265(self, device: Intel4265 | None = None) -> Intel4265:
        """Attach a 4265 to the 4040 MCS-40 memory/I/O instruction path."""
        device = device if device is not None else Intel4265(memory=bytearray(1024))
        self.mcs40_bus.attach_4265(device)
        return device

    def attach_4201(self, clock_generator: Intel4201 | None = None) -> Intel4201:
        """Attach the documented 4201 STOP/STOP-ACK control boundary.

        This is deliberately control-only: the 4201 phase outputs are not
        substituted for the 4040 emulator timing engine until the complete
        X1/X2 clock topology is reconstructed.
        """
        self.mcs40_4201 = clock_generator if clock_generator is not None else Intel4201()
        return self.mcs40_4201

    def tick_4201(self, crystal_ticks: int = 1):
        """Advance the attached 4201 and synchronize its STOP control to 4040."""
        if self.mcs40_4201 is None:
            raise RuntimeError("no 4201 clock generator attached")
        if crystal_ticks < 0:
            raise ValueError("crystal_ticks must not be negative")
        for _ in range(crystal_ticks):
            self.mcs40_4201.clock_tick()
            self.cpu.set_stop_input(self.mcs40_4201.stop_output)
            self.mcs40_4201.set_stop_acknowledge(self.cpu.stop_acknowledge)
        return self.mcs40_4201.outputs()

    def attach_4289(self, interface: Intel4289 | None = None) -> Intel4289:
        """Attach a 4289 logical timing boundary to this 4040 machine."""
        self.mcs40_4289 = interface if interface is not None else Intel4289()
        self.mcs40_4289_adapter = Intel4289TimingAdapter(self.mcs40_4289)
        setattr(self.mcs40_bus, "external_4289", self.mcs40_4289)
        return self.mcs40_4289

    def attach_4316(self, device: Intel4316 | None = None, base: int = 0) -> Intel4316:
        """Attach an Intel 4316A to the documented 4289 standard-memory path."""
        if self.mcs40_4289 is None:
            self.attach_4289()
        assert self.mcs40_4289 is not None
        device = device if device is not None else Intel4316()
        self.mcs40_4289.attach_program_device(device, base, device.ROM_SIZE)
        return device

    def attach_4702(self, device: Intel4702 | None = None, base: int = 0) -> Intel4702:
        """Attach an Intel 4702A to the documented 4289 standard-memory path."""
        if self.mcs40_4289 is None:
            self.attach_4289()
        assert self.mcs40_4289 is not None
        device = device if device is not None else Intel4702()
        self.mcs40_4289.attach_program_device(device, base, device.ROM_SIZE)
        return device

    def step_timed(self):
        """Execute one 4040 instruction and publish its MCS-40 bus phases."""
        pc = self.cpu.pc
        program_address = ((self.cpu.rom_bank & 1) << 12) | pc
        opcode = self.mcs40_bus.read_program(program_address)
        cycles = self.cpu.step()
        events = self.cpu.timing_events
        if self.mcs40_4289 is not None:
            self.mcs40_timing_events = self.mcs40_4289_adapter.apply(
                self.mcs40_bus,
                events,
                opcode,
                pc,
                program_address=program_address,
                src=self.cpu.state.src,
            )
        else:
            self.mcs40_timing_events = tuple(
                self.mcs40_bus.describe_timing_cycle(
                    opcode, pc, event.cycle, event.phase.value, program_address
                )
                for event in events
            )
        return cycles, self.mcs40_timing_events

    def attach_4308(self, device=None):
        from emulator.devices.mcs40 import Intel4308

        device = device if device is not None else Intel4308()
        self.mcs40_bus.attach_4308(device)
        return device

    def reset(self) -> None:
        self.cpu.reset()
        self.memory.reset()
        self.io.reset()
        for device in self.devices.values():
            device.reset()
        if self.mcs40_4201 is not None:
            self.mcs40_4201.reset()
            self.cpu.set_stop_input(False)
        self.clock.reset()
        from emulator.core.events import Event

        self.events.publish(Event("machine_reset"))

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        if self.mcs40_4201 is not None:
            state["mcs40_4201"] = self.mcs40_4201.save_state()
        state["mcs40_bus"] = {
            "program": bytes(self.mcs40_bus.program),
            "program_write_memory": bytes(self.mcs40_bus.program_write_memory),
            "program_write_page": self.mcs40_bus.program_write_page,
            "program_write_half": self.mcs40_bus.program_write_half,
            "rpm_first_half": self.mcs40_bus.rpm_first_half,
            "rom_inputs": list(self.mcs40_bus.rom_inputs),
            "rom_outputs": list(self.mcs40_bus.rom_outputs),
            "ram": [[dev.save_state() for dev in bank] for bank in self.mcs40_bus.ram],
            "external_4265": None
            if self.mcs40_bus.external_4265 is None
            else self.mcs40_bus.external_4265.save_state(),
            "external_4269": None
            if self.mcs40_bus.external_4269 is None
            else self.mcs40_bus.external_4269.save_state(),
            "external_4289": None if self.mcs40_4289 is None else self.mcs40_4289.save_state(),
            "rom_4308": {
                chip: device.save_state() for chip, device in self.mcs40_bus.rom_4308.items()
            },
        }
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        if "mcs40_4201" in state:
            if self.mcs40_4201 is None:
                self.attach_4201()
            assert self.mcs40_4201 is not None
            self.mcs40_4201.load_state(state["mcs40_4201"])
            self.cpu.set_stop_input(self.mcs40_4201.stop_output)
        saved = state["mcs40_bus"]
        self.mcs40_bus.program[:] = saved["program"]
        self.mcs40_bus.program_write_memory[:] = saved.get("program_write_memory", bytes(8192))
        self.mcs40_bus.program_write_page = int(saved.get("program_write_page", 0x1F)) & 0x1F
        self.mcs40_bus.program_write_half = bool(saved.get("program_write_half", True))
        self.mcs40_bus.rpm_first_half = bool(saved.get("rpm_first_half", True))
        self.mcs40_bus.rom_inputs[:] = saved["rom_inputs"]
        self.mcs40_bus.rom_outputs[:] = saved["rom_outputs"]
        for bank, saved_bank in zip(self.mcs40_bus.ram, saved["ram"]):
            for dev, dev_state in zip(bank, saved_bank):
                dev.load_state(dev_state)
        if saved.get("external_4265") is not None:
            if self.mcs40_bus.external_4265 is None:
                self.attach_4265()
            assert self.mcs40_bus.external_4265 is not None
            self.mcs40_bus.external_4265.load_state(saved["external_4265"])
        if saved.get("external_4269") is not None:
            if self.mcs40_bus.external_4269 is None:
                self.attach_4269()
            assert self.mcs40_bus.external_4269 is not None
            self.mcs40_bus.external_4269.load_state(saved["external_4269"])
        if saved.get("external_4289") is not None:
            if self.mcs40_4289 is None:
                self.attach_4289()
            assert self.mcs40_4289 is not None
            self.mcs40_4289.load_state(saved["external_4289"])
            setattr(self.mcs40_bus, "external_4289", self.mcs40_4289)
        for chip, device_state in saved.get("rom_4308", {}).items():
            chip = int(chip)
            device = self.mcs40_bus.rom_4308.get(chip)
            if device is None:
                from emulator.devices.mcs40 import Intel4308

                device = self.attach_4308(Intel4308(chip=chip))
            device.load_state(device_state)
