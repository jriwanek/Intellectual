# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4207, Intel4209, Intel4211


def test_4207_has_eight_data_outputs_control_output_and_status_input():
    d = Intel4207()
    d.select_port(0)
    assert d.wrr(0xA)
    d.select_port(1)
    assert d.wrr(0x5)
    d.select_port(2)
    assert d.wrr(0xC)
    d.set_input(3, 0x9)
    d.select_port(3)
    assert d.rdr() == 0x9
    d.select_port(0)
    assert d.rdr() == 0xA


def test_4207_clr_ld_rising_edge_clears_all_outputs():
    d = Intel4207()
    d.write_port(0xF, 0)
    d.write_port(0xE, 1)
    d.write_port(0xD, 2)
    d.set_clr_ld(True)
    assert d.output_latches[:3] == [0, 0, 0]
    assert d.peek(0) == 0
    assert d.peek(1) == 0
    assert d.peek(2) == 0


def test_4209_inputs_follow_when_load_is_low_then_latch_on_rising_edge():
    d = Intel4209()
    d.set_input(0, 0x3)
    assert d.peek(0) == 0x3
    d.set_clr_ld(True)
    assert d.peek(0) == 0x3
    d.set_input(0, 0xC)
    assert d.peek(0) == 0x3
    d.set_clr_ld(False)
    assert d.peek(0) == 0xC
    d.set_input(1, 0x7)
    d.set_clr_ld(True)
    assert d.peek(1) == 0x7


def test_4209_control_output_and_status_input_are_independent():
    d = Intel4209()
    d.select_port(2)
    assert d.wrr(0xB)
    assert d.rdr() == 0xB
    d.set_input(3, 0x6)
    assert d.peek(3) == 0x6
    d.select_port(0)
    assert not d.wrr(0xD)


def test_4211_has_eight_outputs_and_eight_strobed_inputs():
    d = Intel4211()
    d.write_port(0x4, 0)
    d.write_port(0x5, 1)
    assert d.peek(0) == 0x4
    assert d.peek(1) == 0x5
    d.set_input(2, 0xA)
    d.set_input(3, 0xB)
    assert d.peek(2) == 0xA
    assert d.peek(3) == 0xB
    d.set_clr_ld(True)
    d.set_input(2, 0x1)
    d.set_input(3, 0x2)
    assert d.peek(2) == 0xA
    assert d.peek(3) == 0xB
    d.set_clr_ld(False)
    assert d.peek(2) == 0x1
    assert d.peek(3) == 0x2


def test_42x_src_selects_one_of_four_ports():
    for cls in (Intel4207, Intel4209, Intel4211):
        d = cls()
        for port in range(4):
            d.src(port)
            assert d.selected_port == port
            assert d.peek(port) in range(16)


def test_42x_state_round_trip_and_reset():
    d = Intel4211()
    d.select_port(1)
    d.wrr(0xE)
    d.set_input(2, 0x9)
    d.set_clr_ld(True)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.selected_port == 1
    assert d.peek(1) == 0xE
    assert d.clr_ld is True
    assert d.peek(2) == 0x9
