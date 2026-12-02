# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel4702


def test_4702_has_256_byte_eprom():
    d = Intel4702(program=bytes([0x12, 0x34]))
    assert d.read_program(0) == 0x12
    assert d.read_program(1) == 0x34
    assert d.read_program(0xFF) == 0xFF


def test_4702_is_three_state_when_deselected():
    d = Intel4702(program=bytes([0xA5]), chip_select_active=True)
    d.set_chip_select(False)
    assert d.read_data(0) is None
    d.set_chip_select(True)
    assert d.read_data(0) == 0xA5


def test_4702_programming_only_changes_one_bits_to_zero():
    d = Intel4702()
    d.set_programming_enabled(True)
    d.program_byte(0, 0xF0)
    d.program_byte(0, 0x0F)
    assert d.read_program(0) == 0


def test_4702_programming_requires_explicit_enable():
    d = Intel4702()
    try:
        d.program_byte(0, 0x00)
    except RuntimeError:
        pass
    else:
        raise AssertionError("4702A programmed without programming enable")


def test_4702_uv_erase_restores_erased_state():
    d = Intel4702(program=bytes([0x00, 0x55]))
    d.erase()
    assert d.read_program(0) == 0xFF
    assert d.read_program(1) == 0xFF


def test_4702_state_round_trip():
    d = Intel4702(program=bytes([0xA5]), chip_select_active=True)
    d.set_chip_select(True)
    d.set_programming_enabled(True)
    d.program_byte(1, 0x5A)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.save_state() == state
    assert d.read_data(0) == 0xA5
    assert d.read_program(1) == 0x5A


def test_4702_programming_timing_sequence():
    d = Intel4702()
    d.set_programming_enabled(True)
    d.begin_programming_cycle(3, 0x5A)
    assert d.advance_programming(3249) == "program"
    assert d.advance_programming(1) == "intercycle"
    assert d.programming_cycle == 0
    assert d.advance_programming(11750) == "program"
    assert d.programming_cycle == 1
    assert d.read_program(3) == 0x5A
    for _ in range(31):
        d.advance_programming(15000)
    assert not d.programming_active
    assert d.programming_cycle == 32
    assert d.read_program(3) == 0x5A


def test_4702_programming_timing_state_round_trip():
    d = Intel4702()
    d.set_programming_enabled(True)
    d.begin_programming_cycle(7, 0xA5)
    d.advance_programming(2000)
    state = d.save_state()
    d2 = Intel4702()
    d2.load_state(state)
    assert d2.save_state() == state
    assert d2.advance_programming(1250) == "intercycle"
