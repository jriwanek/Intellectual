# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8107A, Intel8210


def test_8107a_logical_read_write_and_64_row_refresh():
    ram = Intel8107A()
    ram.set_controls(chip_select=True, chip_enable=True, write_enable=True)
    ram.write(True, 0x123)
    assert ram.peek(0x123) == 1
    ram.set_controls(write_enable=False)
    assert ram.read(0x123) == 1
    assert 0x123 & 0x3F in ram.refresh_rows


def test_8107a_refresh_covers_all_rows_and_timer_expires():
    ram = Intel8107A()
    for row in range(64):
        ram.refresh(row)
    assert ram.refresh_complete
    ram.tick(2_000_000)
    assert not ram.refresh_rows


def test_8107a_documented_timing_boundary():
    ram = Intel8107A()
    assert ram.timing_metadata() == {
        "access_time_ns_max": 420,
        "refresh_period_ns": 2_000_000,
        "refresh_rows": 64,
    }


def test_8210_high_voltage_driver_is_the_logical_8107a_clock_boundary():
    driver = Intel8210()
    assert driver.clock_enable(True, True, True)
    assert driver.high_voltage_output
    driver.clock_enable(False, True, True)
    assert not driver.high_voltage_output


def test_8107a_refresh_address_uses_only_a0_through_a5():
    ram = Intel8107A()
    ram.refresh_address(0x7C3)
    assert ram.refresh_rows == (0x03,)


def test_8107a_refresh_deadline_is_tracked_per_row():
    ram = Intel8107A()
    ram.refresh(3)
    ram.refresh(7)
    ram.tick(1_999_999)
    assert ram.expired_refresh_rows == ()
    ram.tick(1)
    assert ram.expired_refresh_rows == (
        0,
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        30,
        31,
        32,
        33,
        34,
        35,
        36,
        37,
        38,
        39,
        40,
        41,
        42,
        43,
        44,
        45,
        46,
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,
        58,
        59,
        60,
        61,
        62,
        63,
    )


def test_8107a_refresh_state_serializes_per_row_deadlines():
    ram = Intel8107A()
    ram.refresh(12)
    ram.tick(1234)
    state = ram.save_state()
    restored = Intel8107A()
    restored.load_state(state)
    assert restored.refresh_rows == ram.refresh_rows
    assert restored.expired_refresh_rows == ram.expired_refresh_rows
