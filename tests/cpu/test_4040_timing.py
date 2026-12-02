# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel4040 import Intel4040
from emulator.cpu.intel4040.timing import Intel4040Phase
from emulator.devices.mcs40 import MCS40Bus


def cpu(program: bytes):
    bus = MCS40Bus(program)
    return Intel4040(bus), bus


def test_4040_is_declared_cycle_accurate():
    c, _ = cpu(bytes([0x00]))
    assert c.capabilities.cycle_accurate


def test_4040_single_word_instruction_has_eight_phases():
    c, _ = cpu(bytes([0x00]))
    events = c.trace_next_instruction()
    assert len(events) == 8
    assert [event.phase.value for event in events] == [p.value for p in Intel4040Phase]


def test_4040_two_word_instruction_has_sixteen_phases():
    c, _ = cpu(bytes([0x40, 0x20]))
    assert c.step() == 16
    c.pc = 0
    events = c.trace_next_instruction()
    assert len(events) == 16
    assert [event.cycle for event in events] == [1] * 8 + [2] * 8


def test_4040_halt_continues_as_eight_clock_nop_cycles():
    c, _ = cpu(bytes([0x01, 0xD5]))
    assert c.step() == 8
    assert c.halted
    pc = c.pc
    assert c.step() == 8
    assert c.pc == pc
    assert len(c.timing_events) == 8
    assert all(event.event_type == "instruction" for event in c.timing_events)


def test_4040_interrupt_entry_has_three_machine_cycles():
    c, _ = cpu(bytes([0x00]))
    c.pc = 0x123
    c._interrupt_enabled = True
    c.request_interrupt()
    assert c.step() == 24
    assert len(c.timing_events) == 24
    assert [event.cycle for event in c.timing_events] == [1] * 8 + [2] * 8 + [3] * 8
    assert all(event.event_type == "interrupt" for event in c.timing_events)
    assert c.pc == 3


def test_4040_rom_bank_designation_is_delayed_three_machine_cycles():
    c, _ = cpu(bytes([0x09, 0x00, 0x00, 0x00, 0x00]))
    assert c.rom_bank == 0
    c.step()
    assert c.rom_bank == 0
    assert c._rom_bank_delay_cycles == 3
    c.step()
    assert c.rom_bank == 0
    assert c._rom_bank_delay_cycles == 2
    c.step()
    assert c.rom_bank == 0
    assert c._rom_bank_delay_cycles == 1
    c.step()
    assert c.rom_bank == 1
    assert c._rom_bank_delay_cycles == 0
