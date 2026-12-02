# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.bus8216 import Intel8216


def test_8216_input_direction_drives_db_and_releases_do():
    dev = Intel8216(data_input=0xA, dien=False, cs=False)
    assert dev.enabled
    assert dev.db_output == 0xA
    assert dev.do_output is None


def test_8216_output_direction_drives_do_and_releases_db():
    dev = Intel8216(bus_input=0x5, dien=True, cs=False)
    assert dev.enabled
    assert dev.db_output is None
    assert dev.do_output == 0x5


def test_8216_chip_select_disables_both_directions():
    dev = Intel8216(data_input=0xC, bus_input=0x3, dien=False, cs=False)
    assert dev.db_output == 0xC
    assert dev.do_output is None

    dev.set_cs(True)
    assert not dev.enabled
    assert dev.db_output is None
    assert dev.do_output is None


def test_8216_direction_control_changes_only_drive_side():
    dev = Intel8216(data_input=0x9, bus_input=0x6, cs=False)
    assert dev.db_output == 0x9
    assert dev.do_output is None

    state_before = dev.save_state()
    dev.set_dien(True)
    assert dev.save_state() == {**state_before, "dien": True}
    assert dev.db_output is None
    assert dev.do_output == 0x6


def test_8216_non_inverting_data_path():
    dev = Intel8216(cs=False)
    for value in range(16):
        dev.set_data_input(value)
        dev.set_dien(False)
        assert dev.db_output == value
        dev.set_bus_input(value)
        dev.set_dien(True)
        assert dev.do_output == value


def test_8216_peek_is_non_consuming():
    dev = Intel8216(data_input=0xE, bus_input=0x4, dien=False, cs=False)
    state = dev.save_state()
    assert dev.peek(0) == 0xE
    assert dev.peek(1) is None
    assert dev.save_state() == state


def test_8216_state_round_trip():
    dev = Intel8216(data_input=0xB, bus_input=0x2, dien=True, cs=False)
    state = dev.save_state()
    restored = Intel8216()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.db_output == dev.db_output
    assert restored.do_output == dev.do_output


def test_8216_rejects_invalid_values_and_peek_side():
    dev = Intel8216()
    for value in (-1, 16):
        try:
            dev.set_data_input(value)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid data input was accepted")
        try:
            dev.set_bus_input(value)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid bus input was accepted")
    try:
        dev.peek(2)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid peek side was accepted")
