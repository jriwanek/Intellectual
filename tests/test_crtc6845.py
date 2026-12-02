# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import (
    HitachiHD6845R,
    HitachiHD6845S,
    HitachiHD46505,
    HitachiHD46505R,
    HitachiHD46505S,
    MotorolaMC6545,
    MotorolaMC6845,
)


def test_mc6845_register_interface_and_masks():
    d = MotorolaMC6845()
    assert d.name == "motorola-mc6845"
    d.select_register(0x04)
    d.write_register(0x04, 0xFF)
    assert d.read_register() == 0
    d.write_register(0x04, 0x9A)
    assert d.registers[4] == 0x1A
    d.write_register(0x03, 0xAB)
    assert d.horizontal_sync_width == 0x0B
    assert d.vertical_sync_width == 16


def test_mc6845_start_cursor_and_light_pen_addresses():
    d = MotorolaMC6845()
    d.write_register(0x0C, 0x12)
    d.write_register(0x0D, 0x34)
    d.write_register(0x0E, 0x23)
    d.write_register(0x0F, 0x45)
    assert d.start_address == 0x1234
    assert d.cursor_address == 0x2345
    d.tick(1)
    d.light_pen_strobe()
    assert d.light_pen_address == d.memory_address
    assert d.read_register(0x10) == ((d.memory_address >> 8) & 0x3F)


def test_mc6845_character_clock_and_frame_restart():
    d = MotorolaMC6845()
    d.write_register(0, 3)
    d.write_register(1, 2)
    d.write_register(4, 0)
    d.write_register(6, 1)
    d.write_register(9, 0)
    d.write_register(0x0C, 0x01)
    d.write_register(0x0D, 0x00)
    d.tick(1)
    assert d.display_enabled
    d.tick(3)
    assert d.memory_address == d.start_address


def test_mc6545_uses_explicit_model_identity():
    d = MotorolaMC6545()
    assert d.name == "motorola-mc6545"
    assert isinstance(d, MotorolaMC6845)


def test_hitachi_hd6845r_matches_mc6845_readability_and_clock_boundary():
    d = HitachiHD6845R()
    assert d.name == "hitachi-hd6845r"
    assert d.display_clock_hz_max == 3_000_000
    d.write_register(0x0C, 0x12)
    d.write_register(0x0D, 0x34)
    assert d.read_register(0x0C) == 0
    assert d.read_register(0x0D) == 0
    d.write_register(0x03, 0xA1)
    assert d.vertical_sync_width == 16


def test_hitachi_hd6845s_adds_readable_start_address_and_higher_display_clock():
    d = HitachiHD6845S()
    assert d.display_clock_hz_max == 3_700_000
    assert d.readable_start_address
    assert d.programmable_vertical_sync_width
    d.write_register(0x03, 0xA1)
    assert d.vertical_sync_width == 10
    d.write_register(0x0C, 0x12)
    d.write_register(0x0D, 0x34)
    assert d.read_register(0x0C) == 0x12
    assert d.read_register(0x0D) == 0x34


def test_hitachi_hd46505_part_number_identities():
    assert HitachiHD46505().name == "hitachi-hd46505"
    assert HitachiHD46505R().name == "hitachi-hd46505r"
    assert HitachiHD46505S().name == "hitachi-hd46505s"
    assert isinstance(HitachiHD46505R(), HitachiHD6845R)
    assert isinstance(HitachiHD46505S(), HitachiHD6845S)


def test_hitachi_68a45_68b45_speed_grades():
    from emulator.devices.crtc6845 import (
        HitachiHD68A45R,
        HitachiHD68A45S,
        HitachiHD68B45R,
        HitachiHD68B45S,
    )

    assert HitachiHD68A45R.bus_clock_hz == 1_500_000
    assert HitachiHD68B45R.bus_clock_hz == 2_000_000
    assert HitachiHD68A45S.bus_clock_hz == 1_500_000
    assert HitachiHD68B45S.bus_clock_hz == 2_000_000
    assert HitachiHD68A45R.display_clock_hz_max == 3_000_000
    assert HitachiHD68B45R.display_clock_hz_max == 3_000_000
    assert HitachiHD68A45S.display_clock_hz_max == 3_700_000
    assert HitachiHD68B45S.display_clock_hz_max == 3_700_000


def test_mc6845_type1_adds_vertical_sync_width_and_output_skew():
    from emulator.devices import MotorolaMC6845_1

    d = MotorolaMC6845_1()
    assert d.name == "motorola-mc6845-1"
    d.write_register(0x03, 0xA1)
    assert d.horizontal_sync_width == 1
    assert d.vertical_sync_width == 10
    d.write_register(0x08, 0x30)
    assert d.display_enable_skew == 1
    assert d.cursor_skew == 1
    d.write_register(0x03, 0x01)
    assert d.vertical_sync_width == 16
