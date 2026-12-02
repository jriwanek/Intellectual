# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8295


def test_8295_reset_defaults():
    d = Intel8295()
    assert d.name == "intel-8295"
    assert d.density_cpi == 12
    assert d.gp1 and d.gp2
    assert d.tabs == [8, 16, 24]
    assert d.strobe_width_us == 200
    assert d.ready


def test_8295_general_outputs_and_density():
    d = Intel8295()
    d.write_command(0x02)
    d.write_command(0x03)
    d.write_command(0x05)
    assert not d.gp1 and not d.gp2
    assert d.density_cpi == 10 and not d.double_width
    d.write_command(0x07)
    assert d.double_width
    d.write_command(0x06)
    assert d.density_cpi == 12 and not d.double_width


def test_8295_line_print_and_callback():
    records = []
    d = Intel8295(printer_callback=records.append)
    for value in b"HELLO":
        d.write_data(value)
    d.write_command(0x0D)
    assert d.printed[0]["data"] == b"HELLO"
    assert records[0]["data"] == b"HELLO"
    assert d.interrupt


def test_8295_tab_and_multiple_line_feed():
    d = Intel8295()
    d.write_data(ord("A"))
    d.write_command(0x09)
    assert d.current_line == b"A       "
    d.write_command(0x0B)
    d.write_data(3)
    assert d.line_feed_count == 3


def test_8295_programmable_options():
    d = Intel8295()
    d.write_command(0x0E)
    d.write_data(10)
    d.write_command(0x0F)
    d.write_data(20)
    d.write_command(0x10)
    d.write_data(30)
    d.write_command(0x12)
    d.write_data(7)
    assert d.tabs == [10, 20, 30]
    assert d.strobe_width_us == 480
    d.write_command(0x11)
    assert d.home_right


def test_8295_dma_count_and_transfer():
    d = Intel8295()
    d.write_command(0x08)
    d.write_data(3)
    d.write_data(0)
    assert d.dma_remaining == 3 and d.dma_request
    assert d.feed_dma(b"ABCDEF") == 3
    assert d.dma_remaining == 0 and not d.dma_request
    assert d.current_line == b"ABC"


def test_8295_serial_boundary():
    d = Intel8295(serial=True, baud_rate=4800)
    d.receive_serial_byte(ord("X"))
    assert d.current_line == b"X"
    d.set_serial_mode(False)
    try:
        d.receive_serial_byte(ord("Y"))
    except RuntimeError:
        pass
    else:
        raise AssertionError("serial input should reject parallel configuration")


def test_8295_state_round_trip():
    d = Intel8295(serial=True, baud_rate=2400)
    d.write_data(ord("Z"))
    d.write_command(0x07)
    d.write_command(0x12)
    d.write_data(5)
    state = d.save_state()
    e = Intel8295()
    e.load_state(state)
    assert e.save_state() == state


def test_8295_character_generator_boundary():
    d = Intel8295()
    assert len(d.character_glyph(0x20)) == 7
    assert len(d.character_glyph(0x5F)) == 7
    assert d.character_glyph(ord("A")) != (0, 0, 0, 0, 0, 0, 0)
    assert d.character_glyph(ord("0")) != d.character_glyph(ord("O"))


def test_8295_generic_character_rom_covers_all_64_codes():
    d = Intel8295()
    glyphs = [d.character_glyph(value) for value in range(0x20, 0x60)]
    assert len(glyphs) == 64
    assert all(len(glyph) == 7 for glyph in glyphs)
    assert all(all(0 <= row < 0x80 for row in glyph) for glyph in glyphs)
    assert glyphs[0] == (0, 0, 0, 0, 0, 0, 0)


def test_8295_printer_interface_timing_sequence():
    d = Intel8295()
    d.write_data(ord("A"))
    d.write_command(d.CMD_CARRIAGE_RETURN)
    assert d.timing_phase == "print_delay"
    d.tick(round(d.CLOCK_HZ * d.PRINT_DELAY_US / 1_000_000))
    assert d.timing_phase == "solenoid_setup"
    d.tick(round(d.CLOCK_HZ * d.SOLENOID_DATA_SETUP_US / 1_000_000))
    assert d.timing_phase == "solenoid_strobe"
    assert d.timing_remaining_us == d.strobe_width_us
    d.tick(
        round(
            d.CLOCK_HZ * (d.strobe_width_us + d.SOLENOID_DATA_HOLD_US + d.MOTOR_HOLD_US) / 1_000_000
        )
    )
    assert d.timing_phase == "pfeed_setup"
    assert d.timing_remaining_us == d.PFEED_SETUP_US


def test_8295_timing_constants_match_documented_interface():
    assert Intel8295.CLOCK_HZ == 6_000_000
    assert Intel8295.PRINT_DELAY_US == 1_800
    assert Intel8295.SOLENOID_DATA_SETUP_US == 25
    assert Intel8295.SOLENOID_DATA_HOLD_US == 1_000
    assert Intel8295.MOTOR_HOLD_US == 3_200
    assert Intel8295.PFEED_SETUP_US == 58_000
    assert Intel8295.PFM_HOLD_US == 9_750


def test_8295_documented_parallel_host_ac_timing():
    d = Intel8295()
    timing = d.host_timing_ns
    assert timing["read_pulse_width"] == 250
    assert timing["read_address_to_data"] == 225
    assert timing["read_to_data_float"] == 100
    assert timing["write_pulse_width"] == 250
    assert timing["write_data_setup"] == 150
    assert timing["write_to_drq_clear"] == 200
    assert timing["dma_ack_to_data_valid"] == 225
    assert timing["cycle_time_min_us"] == 2.5
    assert timing["cycle_time_max_us"] == 15.0


def test_8295_documented_parallel_host_register_boundary_and_status_bits():
    d = Intel8295()
    assert d.host_read_status() == 0
    assert d.irq
    d.host_write(d.CMD_ENABLE_DMA)
    assert d.host_read_status() & d.HOST_STATUS_IBF
    assert not d.irq
    assert d.service_host_input()
    assert d.host_read_status() & d.HOST_STATUS_PA
    d.host_write(3)
    assert d.host_read_status() & d.HOST_STATUS_IBF
    d.service_host_input()
    d.host_write(0)
    d.service_host_input()
    assert d.dma_remaining == 3
    assert d.host_read_status() & d.HOST_STATUS_DE


def test_8295_parallel_host_register_select_and_chip_select_boundary():
    d = Intel8295()
    d.host_write(ord("A"), cs=False)
    assert not d.input_buffer_full
    assert d.host_read_status(cs=False) == 0xFF
    try:
        d.host_write(ord("A"), a0=1)
    except ValueError:
        pass
    else:
        raise AssertionError("A0=1 must not select the 8295 input data register")
    try:
        d.host_read_status(a0=0)
    except ValueError:
        pass
    else:
        raise AssertionError("A0=0 must not select the 8295 status register")


def test_8295_dma_completion_clears_de_and_asserts_irq():
    d = Intel8295()
    d.write_command(d.CMD_ENABLE_DMA)
    d.write_data(2)
    d.write_data(0)
    assert d.host_read_status() & d.HOST_STATUS_DE
    assert not d.interrupt
    assert d.feed_dma(bytes((ord("A"),))) == 1
    assert d.host_read_status() & d.HOST_STATUS_DE
    assert not d.interrupt
    assert d.feed_dma(bytes((ord("B"),))) == 1
    assert not (d.host_read_status() & d.HOST_STATUS_DE)
    assert d.interrupt


def test_8295_host_input_state_round_trip():
    d = Intel8295()
    d.host_write(ord("Z"))
    state = d.save_state()
    e = Intel8295()
    e.load_state(state)
    assert e.input_buffer_full
    assert e.host_read_status() & e.HOST_STATUS_IBF
    assert e.save_state() == state
