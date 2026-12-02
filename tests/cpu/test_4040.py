# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel4040 import Intel4040
from emulator.devices.mcs40 import MCS40Bus


def cpu(program=b""):
    b = MCS40Bus(program)
    return Intel4040(b), b


def test_reset_and_register_banks():
    c, _ = cpu()
    assert c.pc == 0
    assert c.register_values == [0] * 16
    c.register_values[0] = 0xA
    c.step() if False else None
    c._execute(0x0B)  # SB1
    assert c.register_values == [0] * 16
    c.register_values[0] = 0x5
    c._execute(0x0A)  # SB0
    assert c.register_values[0] == 0xA


def test_shadow_registers_and_common_registers():
    c, _ = cpu()
    c.register_values[0] = 1
    c.register_values[8] = 2
    c._execute(0x0B)
    c.register_values[0] = 3
    assert c.register_values[0] == 3
    assert c.register_values[8] == 2
    c._execute(0x0A)
    assert c.register_values[0] == 1
    assert c.register_values[8] == 2


@pytest.mark.parametrize("opcode, expected", [(0x08, 0), (0x09, 1)])
def test_rom_bank_select(opcode, expected):
    c, _ = cpu()
    c._execute(opcode)
    assert c.rom_bank == 0
    assert c._pending_rom_bank == expected
    assert c._rom_bank_delay_cycles == 3


def test_4040_has_eight_level_call_stack():
    c, _ = cpu()
    for value in range(1, 9):
        c._push(value)
    assert c.state.stack_depth == 8
    assert c.stack[:8] == list(reversed(range(1, 9)))
    assert c._pop() == 8
    assert c.state.stack_depth == 7


def test_hlt_stops_execution_until_interrupt():
    c, _ = cpu(bytes([0x01, 0xD5]))
    c.step()
    assert c.halted
    c.step()
    assert c.accumulator == 0


def test_lcr_and_logical_instructions():
    c, _ = cpu()
    c._command_register = 0xA
    c._execute(0x03)
    assert c.accumulator == 0xA

    c.register_values[4] = 0x3
    c.register_values[5] = 0xC
    c.accumulator = 0x4
    c._execute(0x04)
    assert c.accumulator == 0x7
    c._execute(0x05)
    assert c.accumulator == 0xF

    c.register_values[6] = 0x6
    c.register_values[7] = 0x3
    c.accumulator = 0xF
    c._execute(0x06)
    assert c.accumulator == 0x6
    c._execute(0x07)
    assert c.accumulator == 0x2


def test_interrupt_entry_and_bbs():
    c, _ = cpu()
    c.pc = 0x6A
    c.state.src = 0xB2
    c._execute(0x0B)  # SB1
    c._execute(0x0C)  # EIN
    c.request_interrupt()
    c.step()
    assert c.pc == 3
    assert not c.interrupt_enabled
    assert c.interrupt_pending is False
    assert c.halted is False

    c._execute(0x02)  # BBS
    assert c.pc == 0x6A
    assert c.state.src == 0xB2
    assert c.register_bank == 1
    assert c.interrupt_enabled


def test_bank_aware_program_fetch():
    program = bytearray(8192)
    program[0] = 0xD1
    program[0x1000] = 0xD2
    c, _ = cpu(program)
    c.step()
    assert c.accumulator == 1
    c._execute(0x09)  # DB1
    c.pc = 0
    c.step()
    c.step()
    c.step()
    c.pc = 0x1000
    c.step()
    assert c.accumulator == 2


def test_state_round_trip():
    c, _ = cpu()
    c.register_values[0] = 0xA
    c._execute(0x0B)
    c.register_values[0] = 0x5
    c._execute(0x09)
    c._execute(0x0C)
    c.state.src = 0xAB
    c._halted = True
    state = c.save_state()

    d, _ = cpu()
    d.load_state(state)
    assert d.register_bank == 1
    assert d.register_values[0] == 5
    d._execute(0x0A)
    assert d.register_values[0] == 10
    assert d.rom_bank == 0
    assert d._pending_rom_bank == 1
    assert d._rom_bank_delay_cycles == 3
    assert d.interrupt_enabled
    assert d.state.src == 0xAB
    assert d.halted


def test_4040_timing_trace_uses_mcs4_eight_phase_cycle():
    c, b = cpu(bytes([0x01]))
    events = c.trace_next_instruction()
    assert len(events) == 8
    assert events[0].phase.value == "A1"
    assert events[-1].phase.value == "X3"
