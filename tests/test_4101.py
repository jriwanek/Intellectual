# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4101


def test_4101_is_256_by_4_and_reads_nondestructively():
    d = Intel4101()
    d.set_control(read_write=False)
    assert d.write(0x5A, 0xD)
    d.set_control(read_write=True)
    assert d.read(0x5A) == 0xD
    assert d.read(0x5A) == 0xD
    assert d.peek(0x5A) == 0xD


def test_4101_chip_enable_selection_matches_2101_family():
    d = Intel4101()
    d.set_control(ce1=True)
    assert not d.selected
    assert d.read(0) is None
    d.set_control(ce1=False, ce2=False)
    assert not d.selected
    d.set_control(ce2=True)
    assert d.selected


def test_4101_output_disable_produces_high_impedance_without_changing_ram():
    d = Intel4101()
    d.set_control(read_write=False)
    assert d.write(0x12, 0xE)
    d.set_control(read_write=True, output_disable=True)
    assert d.data_output(0x12) is None
    assert d.peek(0x12) == 0xE
    d.set_control(output_disable=False)
    assert d.data_output(0x12) == 0xE


def test_4101_write_is_ignored_when_not_selected_or_in_read_mode():
    d = Intel4101()
    d.set_control(read_write=False, ce1=True)
    assert not d.write(0x20, 0xA)
    d.set_control(ce1=False, read_write=True)
    assert not d.write(0x20, 0xA)
    assert d.peek(0x20) == 0


def test_4101_state_round_trip():
    d = Intel4101()
    d.set_control(read_write=False, output_disable=True)
    assert d.write(0xAB, 0x7)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.peek(0xAB) == 0x7
    assert d.ce1 is False
    assert d.ce2 is True
    assert d.output_disable is True
    assert d.read_write is False
    assert d.last_address == 0xAB
    assert d.last_input == 0x7
