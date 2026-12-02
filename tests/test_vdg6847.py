# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import MotorolaMC6847, MotorolaMC6847Y


def test_mc6847_mode_table_and_selection():
    d = MotorolaMC6847()
    assert d.mode.name == "internal_alphanumeric"
    assert (d.mode.width, d.mode.height, d.mode.memory_bytes) == (256, 192, 512)
    d.configure(a_g=True, gm2=True, gm1=True, gm0=True)
    assert d.mode.name == "rg6"
    assert d.mode.width == 256
    assert d.mode.height == 192
    assert d.mode.memory_bytes == 6144
    d.configure(a_g=True, gm2=False, gm1=False, gm0=False)
    assert d.mode.name == "cg1"


def test_mc6847_display_addresses_and_byte_decode():
    d = MotorolaMC6847()
    assert d.display_address(0, 0) == 0
    assert d.display_address(8, 12) == 33
    d.configure(a_g=True, gm2=True, gm1=False, gm0=False)
    assert d.mode.name == "cg3"
    assert d.display_address(0, 0) == 0
    assert d.display_address(4, 2) == 33
    assert d.decode_byte(0x81) == (2, 0, 0, 1)


def test_mc6847_scanline_timing_and_memory_boundary():
    d = MotorolaMC6847()
    d.configure(a_g=True, gm2=True, gm1=True, gm0=True)
    d.tick(228 * 38)
    assert d.scanline == 38
    assert d.display_enabled
    assert d.memory_address == 0
    d.tick(228 * 192)
    assert d.scanline == 230
    assert not d.display_enabled


def test_mc6847y_is_explicit_interlace_variant():
    d = MotorolaMC6847Y()
    assert d.name == "motorola-mc6847y"
    assert d.interlace
    d.tick(228 * 262)
    assert d.scanline == 0
    assert d.field == 1


def test_mc6847_video_output_levels_and_palettes():
    d = MotorolaMC6847()
    green = d.video_output("green")
    assert (green.y, green.r_y, green.b_y) == (0.54, 1.0, 1.0)
    orange = d.video_output("orange")
    assert (orange.y, orange.r_y, orange.b_y) == (0.54, 2.0, 1.0)
    assert d.palette_for_mode() == ("dark_green", "green")
    d.configure(css=True, invert=True)
    assert d.palette_for_mode() == ("orange", "dark_orange")
    d.configure(a_g=True, gm2=False, gm1=False, gm0=False, css=True)
    assert d.palette_for_mode() == ("buff", "cyan", "magenta", "orange")


def test_mc6847_semigraphics_pixel_generation():
    d = MotorolaMC6847()
    d.configure(a_s=True)
    assert d.decode_semigraphics4(0x2A) == (("blue", "black"), ("blue", "black"))
    assert d.render_byte_row(0x2A, 0) == ("blue",) * 4 + ("black",) * 4
    assert d.render_byte_row(0x2A, 6) == ("blue",) * 4 + ("black",) * 4

    d.configure(a_s=True, int_ext=True, css=True)
    assert d.decode_semigraphics6(0xE1) == (
        ("orange", "black"),
        ("black", "black"),
        ("black", "orange"),
    )
    assert d.render_byte_row(0xE1, 0) == ("orange",) * 4 + ("black",) * 4
    assert d.render_byte_row(0xE1, 4) == ("black",) * 8
    assert d.render_byte_row(0xE1, 8) == ("black",) * 4 + ("orange",) * 4


def test_mc6847_character_generator_and_external_rom():
    d = MotorolaMC6847()
    # Character 'A' (0x01) top apex at row 2: center pixel (col 3) is active.
    assert d.character_row_bits(0x01, 0) == (0, 0, 0, 0, 0, 0, 0, 0)
    assert d.character_row_bits(0x01, 2) == (0, 0, 0, 1, 0, 0, 0, 0)
    assert d.render_byte_row(0x01, 2) == (
        "dark_green",
        "dark_green",
        "dark_green",
        "green",
        "dark_green",
        "dark_green",
        "dark_green",
        "dark_green",
    )

    d.configure(invert=True)
    assert d.character_row_bits(0x20, 0) == (1, 1, 1, 1, 1, 1, 1, 1)

    ext = MotorolaMC6847(external_char_rom=lambda code, row: 0xAA if row == 5 else 0x00)
    ext.configure(int_ext=True)
    assert ext.character_row_bits(0x41, 5) == (1, 0, 1, 0, 1, 0, 1, 0)
