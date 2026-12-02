# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.cpu.intel8080.cpu import _8080PlanningBus
from emulator.devices.mcs80 import MCS80Bus
from emulator.devices.ram import RAM


def test_mcs80_bus_exposes_non_consuming_program_and_port_peeks():
    memory = MemoryBus(16)
    io = IOBus()
    bus = MCS80Bus(memory=memory, io=io)
    memory.map(0, 0, RAM(1))
    memory.write(0, 0xDB)
    assert bus.peek_program(0) == 0xDB


def test_memory_bus_uses_device_peek_instead_of_device_read():
    class StatefulMemoryDevice:
        def __init__(self):
            self.read_count = 0
            self.peek_count = 0

        def read(self, offset):
            self.read_count += 1
            return 0xA5

        def peek(self, offset):
            self.peek_count += 1
            return 0x5A

        def write(self, offset, value):
            pass

        def reset(self):
            pass

        def save_state(self):
            return {}

        def load_state(self, state):
            pass

    device = StatefulMemoryDevice()
    bus = MemoryBus(8)
    bus.map(0, 0, device)
    assert bus.peek(0) == 0x5A
    assert device.peek_count == 1
    assert device.read_count == 0


def test_8080_planning_bus_requires_explicit_peek_contract():
    class IncompleteBus:
        def read_program(self, address):
            return 0

        def write_program(self, address, value):
            pass

        def read_port(self, port):
            return 0

        def write_port(self, port, value):
            pass

    planner = _8080PlanningBus(IncompleteBus())
    try:
        planner.read_program(0)
    except AttributeError:
        pass
    else:
        raise AssertionError("planning bus accepted a bus without explicit peek_program")
