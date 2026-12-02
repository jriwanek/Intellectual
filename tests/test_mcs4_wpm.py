# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel4004 import Intel4004
from emulator.devices.mcs4 import MCS4Bus
from emulator.devices.mcs40 import MCS40Bus


def test_4004_wpm_writes_low_then_high_nibble_to_external_program_ram():
    bus = MCS4Bus()
    cpu = Intel4004(bus)
    cpu.state.src = 0x34
    cpu.accumulator = 0x5
    cpu._execute(0xE3)
    assert bus.read_program_write_memory(0x34) == 0x05
    cpu.accumulator = 0xA
    cpu._execute(0xE3)
    assert bus.read_program_write_memory(0x34) == 0xA5


def test_4004_wpm_uses_external_page_without_modifying_rom():
    bus = MCS4Bus(bytes([0xAA]) + b"\x00" * 0x33)
    bus.set_program_write_page(0x7)
    cpu = Intel4004(bus)
    cpu.state.src = 0x34
    cpu.accumulator = 0xC
    cpu._execute(0xE3)
    assert bus.read_program_write_memory(0x34) == 0x0C
    assert bus.read_program(0) == 0xAA


def test_4040_wpm_support_uses_4289_style_external_page_selection():
    bus = MCS40Bus()
    bus.set_program_write_page(0x12)
    bus.program_write_half = True
    bus.write_program_memory_nibble(0x56, 0x3)
    bus.write_program_memory_nibble(0x56, 0xB)
    assert bus.read_program_write_memory(0x56) == 0xB3
