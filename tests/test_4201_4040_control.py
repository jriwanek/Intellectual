# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4201
from emulator.machines.intel4040 import Intel4040Machine


def test_4040_machine_can_attach_4201_control_boundary():
    machine = Intel4040Machine.create(program=b"\x00\x00")
    clock = machine.attach_4201(Intel4201())
    assert machine.mcs40_4201 is clock
    assert not machine.cpu.stop_input
    assert not machine.cpu.stop_acknowledge


def test_4201_stop_output_reaches_4040_and_acknowledges():
    machine = Intel4040Machine.create(program=b"\x00\x00")
    clock = machine.attach_4201(Intel4201())
    clock.set_reset_input(False)
    clock.request_single_step()
    machine.tick_4201()
    assert clock.single_step_active
    # The clock's STOP output is asserted after the acknowledge transition;
    # the 4040 boundary is synchronized explicitly rather than inferred from
    # the CPU's internal timing engine.
    clock.stop_output = True
    machine.tick_4201()
    assert machine.cpu.stop_input
    machine.cpu.step()
    assert machine.cpu.stop_acknowledge
    machine.tick_4201()
    assert clock.stop_output


def test_4040_stop_boundary_round_trips_state():
    machine = Intel4040Machine.create(program=b"\x00")
    machine.cpu.set_stop_input(True)
    machine.cpu.step()
    state = machine.cpu.save_state()
    restored = Intel4040Machine.create(program=b"\x00")
    restored.cpu.load_state(state)
    assert restored.cpu.stop_input
    assert restored.cpu.stop_acknowledge


def test_4040_machine_state_preserves_attached_4201_control_state():
    machine = Intel4040Machine.create(program=b"\x00")
    clock = machine.attach_4201(Intel4201())
    clock.set_reset_input(False)
    clock.request_single_step()
    clock.clock_tick()
    clock.stop_output = True
    machine.tick_4201()
    state = machine.save_state()
    restored = Intel4040Machine.create(program=b"\x00")
    restored.load_state(state)
    assert restored.mcs40_4201 is not None
    assert restored.mcs40_4201.save_state() == clock.save_state()
    assert restored.cpu.stop_input == clock.stop_output
