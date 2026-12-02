# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle
from emulator.devices.mcs80 import MCS80Bus


def run(opcode, *, flags=None, pc=0x1000):
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.pc = pc
    if flags:
        cpu.sign, cpu.zero, cpu.parity, cpu.carry = flags
    bus.program[pc] = opcode
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return cpu, events


def test_8085_conditional_jump_skips_high_address_byte_when_false():
    cpu, events = run(0xC2, flags=(0, 1, 1, 0))
    assert len(events) == 7
    assert sum(e.cycle == Intel8085MachineCycle.MEMORY_READ for e in events) == 3
    assert cpu.pc == 0x1003


def test_8085_conditional_call_is_9_or_18_states():
    cpu, events = run(0xC4, flags=(0, 1, 1, 0))
    assert len(events) == 9
    assert cpu.pc == 0x1003

    cpu, events = run(0xC4, flags=(0, 0, 1, 0))
    assert len(events) == 18


def test_8085_conditional_return_is_6_or_12_states():
    cpu, events = run(0xC0, flags=(0, 1, 1, 0))
    assert len(events) == 6

    cpu, events = run(0xC0, flags=(0, 0, 1, 0))
    assert len(events) == 12


def test_8085_push_rst_and_call_use_12_18_states():
    for opcode in (0xC5, 0xC7):
        _, events = run(opcode)
        assert len(events) == 12
    _, events = run(0xCD)
    assert len(events) == 18


def test_8085_pch_sp_hl_and_inx_gain_internal_state():
    for opcode in (0xE9, 0xF9, 0x03):
        _, events = run(opcode)
        assert len(events) == 6


def test_8085_register_operations_shorten_to_four_states():
    for opcode in (0x40, 0x04, 0x80):
        _, events = run(opcode)
        assert len(events) == 4


def test_8085_hlt_is_five_states():
    _, events = run(0x76)
    assert len(events) == 5
    assert events[-1].cycle == Intel8085MachineCycle.HALT


def test_8085_xthl_is_sixteen_states():
    _, events = run(0xE3)
    assert len(events) == 16
