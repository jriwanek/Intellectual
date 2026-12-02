# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.ram import RAM


def test_ram_reset_uses_fill_value() -> None:
    ram = RAM(4, fill=0xAA)
    ram.write(1, 0x55)

    ram.reset()

    assert list(ram.data) == [0xAA] * 4


def test_ram_state_round_trip() -> None:
    ram = RAM(4)
    ram.write(2, 0xA5)

    state = ram.save_state()
    ram.write(2, 0)

    ram.load_state(state)

    assert ram.read(2) == 0xA5
