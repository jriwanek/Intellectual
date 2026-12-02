# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel4003


def test_4003_shifts_on_rising_clock_and_exposes_ten_parallel_bits():
    shift = Intel4003()
    for bit in (1, 0, 1, 1):
        shift.clock(bit)
    shift.set_enable(0)
    assert shift.read_parallel() == 0b1011


def test_4003_serial_out_is_not_gated_by_enable():
    shift = Intel4003()
    for bit in (1,) + (0,) * 9:
        shift.clock(bit)
    assert shift.read_serial_out() == 1
    shift.set_enable(1)
    assert shift.read_parallel() == 0
    assert shift.read_serial_out() == 1


def test_4003_reset_and_state_round_trip():
    shift = Intel4003()
    for bit in (1, 0, 1, 0, 1):
        shift.clock(bit)
    shift.set_enable(1)
    state = shift.save_state()
    shift.reset()
    shift.load_state(state)
    assert shift.save_state() == state


def test_4003_peek_is_non_consuming():
    shift = Intel4003()
    shift.clock(1)
    before = shift.save_state()
    assert shift.peek(0) == shift.read_parallel()
    assert shift.peek(1) == shift.read_serial_out()
    assert shift.peek(2) == 1
    assert shift.peek(3) == 0
    assert shift.save_state() == before
