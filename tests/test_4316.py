# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4316


def test_4316_has_2048_byte_mask_rom():
    d = Intel4316(program=bytes([0x12, 0x34]))
    assert d.read_program(0) == 0x12
    assert d.read_program(1) == 0x34
    assert d.read_program(0x7FF) == 0


def test_4316_is_read_only():
    d = Intel4316()
    try:
        d.write_program(0, 0xAA)
    except TypeError:
        pass
    else:
        raise AssertionError("4316 ROM write unexpectedly succeeded")


def test_4316_three_chip_selects_are_mask_programmable():
    d = Intel4316(program=bytes([0xA5]), chip_select_active=(True, False, True))
    d.set_chip_selects(True, False, True)
    assert d.selected
    assert d.read_data(0) == 0xA5
    d.set_chip_selects(True, True, True)
    assert not d.selected
    assert d.read_data(0) is None


def test_4316_high_impedance_supports_or_tie_expansion():
    a = Intel4316(program=bytes([0x11]), chip_select_active=(False, False, False))
    b = Intel4316(program=bytes([0x22]), chip_select_active=(True, False, False))
    a.set_chip_selects(True, False, False)
    b.set_chip_selects(True, False, False)
    assert a.bus_drive(0) is None
    assert b.bus_drive(0) == 0x22


def test_4316_state_round_trip():
    d = Intel4316(program=bytes([0x5A]), chip_select_active=(True, False, True))
    d.set_chip_selects(True, False, True)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.save_state() == state
    assert d.read_data(0) == 0x5A
