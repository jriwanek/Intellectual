# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.devices import Intel8224
from emulator.devices.mcs80 import MCS80Bus
from emulator.machines.intel8080 import Intel8080Machine


def test_8224_divides_crystal_by_nine():
    clock = Intel8224(18_000_000)
    assert clock.cpu_clock_hz == 2_000_000
    assert clock.CRYSTAL_TO_CPU_DIVISOR == 9


def test_8224_generates_nonoverlapping_two_phase_clock():
    clock = Intel8224(18_000_000)
    clock.set_resin(False)
    states = [clock.oscillator_tick() for _ in range(9)]
    assert any(state["phi1"] for state in states)
    assert any(state["phi2"] for state in states)
    assert all(not (state["phi1"] and state["phi2"]) for state in states)
    assert sum(state["phi1"] for state in states) == 3
    assert sum(state["phi2"] for state in states) == 3


def test_8224_ready_is_synchronized():
    clock = Intel8224(18_000_000)
    clock.set_resin(False)
    clock.set_rdyin(True)
    for _ in range(9):
        clock.oscillator_tick()
    assert clock.ready_output is False
    clock.set_rdyin(False)
    for _ in range(9):
        clock.oscillator_tick()
    assert clock.ready_output is True


def test_8224_reset_input_and_status_strobe():
    clock = Intel8224(18_000_000)
    assert clock.reset_output is True
    clock.set_resin(False)
    assert clock.reset_output is False
    clock.set_sync(True)
    for _ in range(9):
        clock.oscillator_tick()
    assert clock.status_strobe is True
    clock.set_resin(True)
    assert clock.reset_output is True
    assert clock.status_strobe is False


def test_8224_save_load_round_trip():
    clock = Intel8224(18_432_000)
    clock.set_resin(False)
    clock.set_rdyin(True)
    clock.set_sync(True)
    clock.oscillator_tick()
    state = clock.save_state()
    restored = Intel8224(1_000_000)
    restored.load_state(state)
    assert restored.save_state() == state


def test_8080_machine_attach_8224_connects_ready_and_reset():
    memory = MemoryBus(16)
    io = IOBus()
    bus = MCS80Bus(memory=memory, io=io)
    machine = Intel8080Machine(memory=memory, io=io, clock=Clock(2_000_000), bus=bus)
    clock = machine.attach_8224()
    assert clock.crystal_hz == 18_000_000
    assert bus.reset is True
    clock.set_resin(False)
    assert bus.reset is False
    clock.set_rdyin(True)
    for _ in range(9):
        clock.oscillator_tick()
    assert bus.ready is False
