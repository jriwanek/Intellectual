# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo
from emulator.devices.ram import RAM


class StubCPU(CPU):
    name = "stub"
    capabilities = CPUCapabilities(word_size=8, address_width=8, has_memory_bus=True)

    def __init__(self, memory):
        self.memory = memory
        self.pc = 0

    def reset(self):
        self.pc = 0

    def tick(self, cycles=1):
        self.pc += cycles

    def registers(self):
        return (RegisterInfo("PC", 8, self.pc),)

    def save_state(self):
        return {"pc": self.pc}

    def load_state(self, state):
        self.pc = int(state["pc"])

    def step(self):
        self.memory.read(0)
        self.pc = (self.pc + 1) & 0xFF
        return 4


def test_machine_step_combines_cpu_cycles_and_memory_wait_states():
    memory = MemoryBus(8)
    memory.map(0, 0, RAM(1, read_wait_states=3))
    cpu = StubCPU(memory)
    machine = Machine(cpu, memory, IOBus(), Clock(1_000_000))

    assert machine.step() == 7
    assert machine.last_timing.cpu_cycles == 4
    assert machine.last_timing.wait_states == 3
    assert machine.last_timing.total_cycles == 7
    assert machine.clock.total_cycles == 7


def test_machine_step_keeps_zero_wait_timing_unchanged():
    memory = MemoryBus(8)
    memory.map(0, 0, RAM(1))
    machine = Machine(StubCPU(memory), memory, IOBus(), Clock(1_000_000))
    assert machine.step() == 4
    assert machine.last_timing.total_cycles == 4
