# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel4004 import Intel4004
from emulator.devices.mcs4 import ROM4001, MCS4Bus


def test_4001_rom_image_is_selected_by_high_address_nibble():
    b = MCS4Bus()
    rom = ROM4001(bytes([0xA5]), chip=3)
    b.attach_rom_chip(rom)
    assert b.read_program(0x300) == 0xA5
    assert b.read_program(0x3FF) == 0


def test_4001_io_round_trip_through_mcs4_bus():
    b = MCS4Bus()
    rom = ROM4001(chip=5)
    b.attach_rom_chip(rom)
    b.write_rom_io(5, 0xD)
    assert rom.io_output == 0xD
    rom.set_io_input(0x9)
    assert b.read_rom_io(5) == 0x9


def test_4001_rdr_wrr_are_used_by_4004():
    b = MCS4Bus(bytes([0x20, 0x50, 0x21, 0xD7, 0xE2, 0xEA]))
    rom = ROM4001(chip=5)
    b.attach_rom_chip(rom)
    c = Intel4004(b)
    for _ in range(5):
        c.step()
    assert rom.io_output == 7
    rom.set_io_input(0xB)
    c.pc = 5
    c.step()
    assert c.accumulator == 0xB


def test_4001_state_preserves_io_and_rom_image():
    rom = ROM4001(bytes(range(16)), chip=2, io_input=0xA)
    rom.write_io(0xC)
    state = rom.save_state()
    rom.set_io_input(0)
    rom.write_io(0)
    rom.load_state(state)
    assert (
        rom.read_program(3) == 3 and rom.io_input == 0xA and rom.io_output == 0xC and rom.chip == 2
    )
