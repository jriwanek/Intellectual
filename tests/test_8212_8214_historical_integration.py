# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.machines.historical_early import create_intel8080_8212_priority_system


def test_intel_8212_8214_reference_system_has_documented_eight_level_io():
    profile = create_intel8080_8212_priority_system()
    assert len(profile.input_ports) == 8
    assert len(profile.output_ports) == 8
    assert profile.machine.io.ports[0].name == "8212-input-0"
    assert profile.machine.io.ports[15].name == "8212-output-7"


def test_8212_input_strobe_reaches_8214_and_supplies_restart_vector():
    profile = create_intel8080_8212_priority_system()
    profile.inject_input(3, 0x5A)
    assert profile.input_ports[3].data_latch == 0x5A
    assert profile.priority.pending_level == 3
    assert profile.machine.cpu.interrupt_pending
    assert profile.machine.cpu.interrupt_opcode == 0xDF
    assert profile.vector.data_latch == 0xDF


def test_8212_output_port_is_cpu_writable():
    profile = create_intel8080_8212_priority_system()
    profile.machine.io.write(0x0A, 0xA5)
    assert profile.output_value(2) == 0xA5


def test_8212_priority_state_is_serializable():
    profile = create_intel8080_8212_priority_system()
    profile.inject_input(1, 0xC3)
    state = profile.machine.save_state()
    restored = create_intel8080_8212_priority_system()
    restored.machine.load_state(state)
    assert restored.machine.devices["8212-input-1"].port.data_latch == 0xC3
    assert restored.machine.devices["8212-vector"].data_latch == 0xCF
