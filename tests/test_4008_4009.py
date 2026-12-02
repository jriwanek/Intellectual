# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4008, Intel4009


def test_4008_latches_three_address_nibbles():
    d = Intel4008()
    d.latch_address_nibble(0xA)
    d.latch_address_nibble(0x5)
    d.latch_address_nibble(0xC)
    assert d.address == 0xA5C
    assert d.selected_page() == 0xA


def test_4008_address_and_io_selection_are_stateful():
    d = Intel4008()
    d.latch_address(0x123)
    d.latch_io_port(0xE)
    assert d.peek(0) == 0x123
    assert d.peek(1) == 0xE
    d.load_state(d.save_state())
    assert d.address == 0x123
    assert d.io_port == 0xE


def test_4009_memory_and_io_paths():
    d = Intel4009()
    d.write_memory(0x123, 0xA5)
    assert d.read_memory(0x123) == 0xA5
    d.set_io_input(7, 0xD)
    assert d.read_io(7) == 0xD
    d.write_io(7, 0x6)
    assert d.peek(2, 7) == 0x6


def test_4009_state_round_trip():
    d = Intel4009()
    d.write_memory(0x321, 0x5A)
    d.set_io_input(2, 0xC)
    d.write_io(2, 0x9)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.read_memory(0x321) == 0x5A
    assert d.read_io(2) == 0xC
    assert d.io_outputs[2] == 0x9
