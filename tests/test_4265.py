# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4265


def test_4265_accepts_all_fourteen_modes():
    d = Intel4265()
    for mode in range(14):
        d.wmp(mode)
        assert d.peek(0) == mode


def test_4265_four_selectable_ports_and_basic_io():
    d = Intel4265()
    d.wmp(0)
    for port, value in enumerate((1, 7, 10, 15)):
        d.src(port)
        d.set_input(port, value)
        assert d.rdr() == value
    d.wmp(4)
    for port, value in enumerate((1, 7, 10, 15)):
        d.src(port)
        assert d.wrr(value ^ 0xF)
        assert d.peek(3, port) == (value ^ 0xF)


def test_4265_input_strobe_latches_inputs():
    d = Intel4265()
    d.src(2)
    d.set_input(2, 0x3)
    d.set_input_strobe(True)
    assert d.rdr() == 0x3
    d.set_input(2, 0xC)
    assert d.rdr() == 0x3
    d.set_input_strobe(False)
    assert d.rdr() == 0xC


def test_4265_mode_12_memory_path_uses_256_nibbles():
    d = Intel4265(memory=bytearray(256))
    d.wmp(12)
    d.set_memory_address(0xA5)
    assert d.write_memory(0xA5, 0xD)
    assert d.read_memory(0xA5) == 0xD
    d.set_memory_page(3)
    assert d.peek(6) == 3
    d.set_memory_page(0)
    assert d.peek(5, 0xA5) == 0xD


def test_4265_mode_12_rejects_non_memory_access_after_mode_change():
    d = Intel4265(memory=bytearray(256))
    d.wmp(12)
    d.write_memory(0x10, 0xE)
    d.wmp(3)
    assert not d.write_memory(0x10, 0x2)
    try:
        d.read_memory(0x10)
    except RuntimeError:
        pass
    else:
        raise AssertionError("memory read unexpectedly succeeded outside mode 12")


def test_4265_non_consuming_peek_and_state_roundtrip():
    d = Intel4265(memory=bytearray(256))
    d.wmp(12)
    d.set_memory_address(0x42)
    d.write_memory(0x42, 0xB)
    d.wmp(0)
    d.src(1)
    d.set_input(1, 0x6)
    d.set_input_strobe(True)
    before = d.save_state()
    assert d.peek(5, 0x42) == 0xB
    assert d.save_state() == before
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.peek(0) == 0
    assert d.peek(1) == 1
    assert d.peek(5, 0x42) == 0xB
    assert d.rdr() == 0x6


def test_4265_mode_12_external_page_select_accesses_1024_nibbles():
    d = Intel4265(memory=bytearray(1024))
    d.wmp(12)
    d.set_memory_address(0xA5)
    d.set_memory_page(0)
    assert d.write_memory(0xA5, 0x1)
    d.set_memory_page(3)
    assert d.write_memory(0xA5, 0xE)
    assert d.read_memory(0xA5) == 0xE
    d.set_memory_page(0)
    assert d.read_memory(0xA5) == 0x1


def test_4265_mode_12_page_helpers_select_external_memory_page():
    d = Intel4265(memory=bytearray(1024))
    d.wmp(12)
    d.set_memory_address(0x10)
    assert d.wr_page(2, 0xC)
    assert d.rd_page(2) == 0xC
    assert d.peek(5, 0x10) == 0xC
    d.set_memory_page(1)
    assert d.peek(5, 0x10) == 0


def test_4265_256_nibble_memory_rejects_nonzero_external_page():
    d = Intel4265(memory=bytearray(256))
    d.wmp(12)
    d.set_memory_page(1)
    try:
        d.read_memory(0x00)
    except ValueError:
        pass
    else:
        raise AssertionError("256-nibble memory unexpectedly accepted page 1")


def test_4265_documented_port_direction_matrix():
    d = Intel4265()
    expected = {
        0: ((1, 1, 1, 1), (0, 0, 0, 0)),
        1: ((1, 1, 1, 0), (0, 0, 0, 0)),
        2: ((1, 1, 0, 0), (0, 0, 1, 0)),
        3: ((1, 1, 0, 0), (1, 1, 1, 0)),
        4: ((0, 0, 0, 0), (1, 1, 1, 1)),
        5: ((1, 0, 0, 0), (0, 1, 1, 1)),
        6: ((1, 1, 0, 0), (0, 0, 1, 1)),
        7: ((1, 1, 1, 0), (0, 0, 0, 1)),
        8: ((0, 0, 0, 0), (1, 1, 1, 0)),
        9: ((1, 0, 0, 0), (0, 1, 1, 0)),
        10: ((1, 1, 0, 0), (0, 0, 1, 0)),
        11: ((1, 1, 1, 0), (0, 0, 0, 0)),
        12: ((0, 0, 1, 0), (1, 1, 1, 0)),
        13: ((0, 0, 1, 0), (1, 1, 1, 0)),
    }
    for mode, (inputs, outputs) in expected.items():
        d.wmp(mode)
        assert tuple(int(v) for v in d.port_input_enabled) == inputs
        assert tuple(int(v) for v in d.port_output_enabled) == outputs


def test_4265_disable_enable_wmp_operands_preserve_mode():
    d = Intel4265()
    d.wmp(3)
    d.wmp(14)
    assert not d.enabled
    assert d.peek(0) == 3
    d.wmp(15)
    assert d.enabled
    assert d.peek(0) == 3
