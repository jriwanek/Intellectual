# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel4004 import INSTRUCTIONS, Intel4004
from emulator.devices.mcs4 import MCS4Bus


def cpu(program=b""):
    b = MCS4Bus(program)
    return Intel4004(b), b


def test_opcode_table():
    assert len(INSTRUCTIONS) == 239
    assert 0x00 in INSTRUCTIONS and 0xFE not in INSTRUCTIONS and 0xFF not in INSTRUCTIONS


def test_reset():
    c, _ = cpu()
    assert c.pc == 0 and c.accumulator == 0 and c.carry == 0
    assert c.register_values == [0] * 16 and c.state.stack_depth == 0


def test_ldm_xch():
    c, _ = cpu(bytes([0xD5, 0xB2]))
    c.step()
    c.register_values[2] = 9
    c.step()
    assert c.accumulator == 9 and c.register_values[2] == 5


def test_fim():
    c, _ = cpu(bytes([0x20, 0xAB]))
    assert c.step() == 16
    assert c.register_values[:2] == [10, 11] and c.pc == 2


def test_jun():
    p = bytearray(256)
    p[:2] = bytes([0x40, 0x42])
    p[0x42] = 0xD7
    c, _ = cpu(p)
    c.step()
    assert c.pc == 0x42
    c.step()
    assert c.accumulator == 7


def test_jms_bbl():
    p = bytearray(256)
    p[:2] = bytes([0x50, 0x20])
    p[0x20] = 0xC7
    c, _ = cpu(p)
    c.step()
    assert c.pc == 0x20 and c.state.stack_depth == 1 and c.stack[0] == 2
    c.step()
    assert c.accumulator == 7 and c.pc == 2 and c.state.stack_depth == 0


def test_isz():
    c, _ = cpu(bytes([0x71, 0x20]))
    c.register_values[1] = 1
    c.step()
    assert c.register_values[1] == 2 and c.pc == 0x20


def test_jcn():
    c, _ = cpu(bytes([0x14, 0x20]))
    c.accumulator = 0
    c.step()
    assert c.pc == 0x20
    c.pc = 0
    c.accumulator = 1
    c.step()
    assert c.pc == 2


def test_add_and_sub():
    c, _ = cpu(bytes([0x82, 0x92]))
    c.register_values[2] = 7
    c.accumulator = 8
    c.carry = 0
    c.step()
    assert (c.accumulator, c.carry) == (15, 0)
    c.pc = 1
    c.accumulator = 8
    c.carry = 1
    c.step()
    assert (c.accumulator, c.carry) == (1, 1)


@pytest.mark.parametrize(
    "op,setup,expected",
    [
        (0xF0, (5, 0), (0, 0)),
        (0xF1, (5, 1), (5, 0)),
        (0xF2, (5, 0), (6, 0)),
        (0xF3, (5, 0), (5, 1)),
        (0xF4, (5, 0), (10, 0)),
        (0xF7, (5, 1), (1, 0)),
        (0xF8, (5, 0), (4, 1)),
        (0xF9, (5, 0), (9, 0)),
        (0xFA, (5, 0), (5, 1)),
    ],
)
def test_acc_group(op, setup, expected):
    c, _ = cpu(bytes([op]))
    c.accumulator, c.carry = setup
    c.step()
    assert (c.accumulator, c.carry) == expected


def test_rotates():
    c, _ = cpu(bytes([0xF5, 0xF6]))
    c.accumulator = 9
    c.carry = 1
    c.step()
    assert (c.accumulator, c.carry) == (3, 1)
    c.step()
    assert (c.accumulator, c.carry) == (9, 1)


def test_kbp():
    c, _ = cpu(bytes([0xFC]))
    for v, e in ((0, 0), (1, 1), (2, 2), (4, 3), (8, 4), (3, 15)):
        c.pc = 0
        c.accumulator = v
        c.step()
        assert c.accumulator == e


def test_daa():
    c, _ = cpu(bytes([0xFB]))
    c.accumulator = 10
    c.carry = 0
    c.step()
    assert (c.accumulator, c.carry) == (0, 1)


def test_ram():
    # FIM P0,02; SRC P0; LDM 7; WRM; LDM 0; RDM
    c, b = cpu(bytes([0x20, 2, 0x21, 0xD7, 0xE0, 0xD0, 0xE9]))
    for _ in range(7):
        c.step()
    assert c.accumulator == 7 and b.ram[0][0].read(0, 2) == 7


def test_state():
    c, _ = cpu(bytes([0xD9]))
    c.step()
    c.register_values[3] = 10
    c.carry = 1
    s = c.save_state()
    c.accumulator = 0
    c.register_values[3] = 0
    c.carry = 0
    c.load_state(s)
    assert c.accumulator == 9 and c.register_values[3] == 10 and c.carry == 1


def test_4004_timing_trace_has_eight_documented_phases():
    c, _ = cpu(bytes([0x00]))
    events = c.trace_next_instruction()
    assert len(events) == 8
    assert [event.phase.value for event in events] == [
        "A1",
        "A2",
        "A3",
        "M1",
        "M2",
        "X1",
        "X2",
        "X3",
    ]
    assert all(event.cycle == 1 for event in events)
    assert c.timing_events == events


def test_4004_two_word_timing_has_two_eight_clock_cycles():
    c, _ = cpu(bytes([0x40, 0x20]))
    assert c.step() == 16
    c.pc = 0
    events = c.trace_next_instruction()
    assert len(events) == 16
    assert [event.cycle for event in events] == [1] * 8 + [2] * 8


def test_4004_fin_is_two_machine_cycles_despite_one_byte_opcode():
    c, _ = cpu(bytes([0x30]))
    assert c.step() == 16
    assert len(c.timing_events) == 16
    assert [event.cycle for event in c.timing_events] == [1] * 8 + [2] * 8


def test_4004_is_declared_cycle_accurate():
    c, _ = cpu(bytes([0x00]))
    assert c.capabilities.cycle_accurate
