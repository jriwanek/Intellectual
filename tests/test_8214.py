# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8214 import Intel8214


def test_8214_selects_highest_priority_active_low_request():
    pic = Intel8214()
    pic.set_request(2, True)
    pic.set_request(6, True)
    assert pic.pending_level == 6
    assert pic.vector == ((~6) & 7)


def test_8214_compares_request_against_current_status():
    pic = Intel8214()
    pic.write_current_status(5)
    pic.set_request(4, True)
    pic.clock_edge()
    assert not pic.interrupt
    pic.set_clock(False)
    pic.write_current_status(3)
    pic.set_request(4, True)
    pic.clock_edge()
    assert pic.interrupt


def test_8214_sgs_bypasses_status_comparison():
    pic = Intel8214()
    pic.write_current_status(7 | 8)
    pic.set_request(0, True)
    pic.clock_edge()
    assert pic.interrupt


def test_8214_interrupt_disables_new_requests_until_status_write():
    pic = Intel8214()
    pic.set_request(3, True)
    pic.clock_edge()
    assert pic.interrupt
    pic.set_clock(False)
    pic.set_request(7, True)
    assert pic.pending_level == 3
    pic.write_current_status(0)
    assert pic.pending_level == 3
    pic.clear_request(3)
    assert pic.pending_level is None


def test_8214_request_clear_and_cascade_enable():
    pic = Intel8214()
    pic.set_request(5, True)
    assert not pic.enable_next_level_group
    pic.clear_request(5)
    assert pic.pending_level is None
    assert pic.enable_next_level_group


def test_8214_state_round_trip():
    pic = Intel8214()
    pic.write_current_status(3)
    pic.set_request(6, True)
    pic.clock_edge()
    state = pic.save_state()
    restored = Intel8214()
    restored.load_state(state)
    assert restored.save_state() == state
