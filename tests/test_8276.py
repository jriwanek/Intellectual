# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.crt8276 import Intel8276, Intel8276IOAdapter


def test_reset_programs_screen_format():
    c = Intel8276()
    c.write_command(0x00)
    for value in (0x4F, 0x3F, 0x2A, 0x10):
        c.write_data(value)
    assert c.columns == 80
    assert c.rows == 64
    assert c.underline_line == 2
    assert c.lines_per_row == 11
    assert c.display_enabled is False


def test_start_stop_and_cursor():
    c = Intel8276()
    c.write_command(0x20)
    assert c.display_enabled
    c.write_command(0x80)
    c.write_data(12)
    c.write_data(34)
    assert (c.cursor_x, c.cursor_y) == (12, 34)
    c.write_command(0x40)
    assert not c.display_enabled


def test_dual_row_buffers_and_special_characters():
    c = Intel8276()
    c.columns = 4
    c.write_command(0x20)
    for value in (1, 2, 3, 4, c.SPECIAL_END_ROW, 5, 6):
        c.write_data(value)
    assert c.display_row(0) == bytes((1, 2, 3, 4))
    assert c.display_row(1) == bytes((5, 6))
    assert c.active_row_buffer == 1


def test_end_screen_stops_display():
    c = Intel8276()
    c.write_command(0x20)
    c.write_data(0x41)
    c.write_data(c.SPECIAL_END_SCREEN)
    assert not c.display_enabled


def test_interrupt_enable_and_retrace():
    c = Intel8276()
    seen = []
    c.add_interrupt_observer(lambda: seen.append(True))
    c.write_command(0xA0)
    c.signal_vertical_retrace()
    assert c.interrupt_request
    assert seen == [True]
    assert c.read_status() & c.STATUS_INTERRUPT_REQUEST
    assert not c.interrupt_request


def test_disable_interrupt_clears_request():
    c = Intel8276()
    c.write_command(0xA0)
    c.signal_buffer_ready()
    c.write_command(0xC0)
    assert not c.interrupt_request
    assert not c.interrupt_enabled


def test_preset_counters():
    c = Intel8276()
    c.frame_row = 7
    c.active_row_buffer = 1
    c.write_command(0xE0)
    assert c.counters_preset
    assert c.frame_row == 0
    assert c.active_row_buffer == 0


def test_io_adapter():
    c = Intel8276()
    a = Intel8276IOAdapter(c, 0xE0)
    assert a.handles(0xE0)
    assert a.handles(0xE1)
    a.write(0xE1, 0x20)
    assert c.display_enabled


def test_character_clock_raster_and_horizontal_retrace():
    c = Intel8276()
    c.write_command(0x00)
    for value in (0x03, 0x01, 0x00, 0x02):
        c.write_data(value)
    assert c.columns == 4
    assert c.rows == 2
    c.tick_character_clocks(5)
    assert c.hrtc
    c.tick_character_clocks(1)
    assert c.character_in_row == 0
    assert c.frame_line == 1


def test_8276_brdy_and_vertical_retrace_timing():
    c = Intel8276()
    c.write_command(0x00)
    for value in (0x03, 0x01, 0x00, 0x00):
        c.write_data(value)
    c.write_command(0x20)
    c.tick_character_clocks(1)
    assert c.brdy
    c.load_row(1, b"ABCD")
    c.tick_character_clocks(1)
    assert not c.brdy
    assert not c.buffer_loading
    c.tick_character_clocks(c.horizontal_period_characters * c.lines_per_row * c.rows)
    assert c.frame_line < c.vertical_period_lines


def test_8276_documented_character_clock_boundary_and_periods():
    c = Intel8276()
    assert c.MAX_CHARACTER_CLOCK_HZ == 3_000_000
    c.set_character_clock(3_000_000)
    assert c.character_clock_period_ns == 1_000_000_000 / 3_000_000
    c.columns = 80
    c.rows = 25
    c.lines_per_row = 10
    c.horizontal_retrace_count = 4
    c.vertical_retrace_rows = 2
    assert c.horizontal_period_ns == (84 * (1_000_000_000 / 3_000_000))
    assert c.vertical_period_ns == (252 * (1_000_000_000 / 3_000_000))


def test_8276_rejects_clock_above_documented_8276_2_limit():
    c = Intel8276()
    try:
        c.set_character_clock(3_000_001)
    except ValueError:
        pass
    else:
        raise AssertionError("clock above documented 8276-2 limit was accepted")


def test_8276_brdy_requests_the_inactive_row_buffer_and_completes_after_full_load():
    c = Intel8276()
    c.write_command(0x00)
    for value in (0x03, 0x01, 0x00, 0x00):
        c.write_data(value)
    c.write_command(0x20)
    c.tick_character_clocks(1)
    assert c.brdy
    assert c.buffer_loading
    assert c.buffer_load_target == 1
    for value in b"ABCD":
        c.write_data(value)
    assert c.display_row(1) == b"ABCD"
    assert not c.brdy
    assert not c.buffer_loading


def test_8276_brdy_state_round_trip_preserves_pending_buffer_load():
    c = Intel8276()
    c.columns = 4
    c.signal_buffer_ready()
    c.write_data(ord("A"))
    state = c.save_state()
    restored = Intel8276()
    restored.load_state(state)
    assert restored.brdy
    assert restored.buffer_loading
    assert restored.buffer_load_count == 1
    assert restored.buffer_load_target == c.buffer_load_target
    restored.write_data(ord("B"))
    restored.write_data(ord("C"))
    restored.write_data(ord("D"))
    assert not restored.brdy
    assert restored.display_row(restored.buffer_load_target) == b"ABCD"
