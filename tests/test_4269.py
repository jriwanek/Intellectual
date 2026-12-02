# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4269


def test_4269_has_seven_logical_ports():
    d = Intel4269()
    assert d.PORT_COUNT == 7
    for port in range(7):
        d.src(port)
        d.wrr(port)
        assert d.peek(1, port) == port


def test_4269_encoded_keyboard_fifo_interrupt_and_capacity():
    d = Intel4269()
    assert d.receive_encoded_key(0x41)
    assert d.peek(2) == 1
    assert d.peek(3) == 1
    assert d.read_fifo() == 0x41
    assert d.peek(2) == 0
    assert d.peek(3) == 0
    for value in range(8):
        assert d.receive_encoded_key(value)
    assert not d.receive_encoded_key(0xFF)
    assert d.key_fifo_count() == 8


def test_4269_scanned_keyboard_debounce_and_two_key_rollover():
    d = Intel4269()
    d.debounce_scans = 1
    d.set_key(1, 2, True)
    d.scan_row = 1
    assert d.scan_keyboard() == 1
    assert d.read_fifo() == ((1 << 3) | 2)
    assert d.scan_keyboard() == 0
    d.set_key(1, 3, True)
    d.scan_row = 1
    assert d.scan_keyboard() == 1
    assert d.read_fifo() == ((1 << 3) | 3)


def test_4269_display_store_supports_128_elements():
    d = Intel4269()
    d.set_display_mode("32x4")
    d.load_display([0x12, 0x34, 0x56], 125)
    assert d.get_display(125) == 0x12
    assert d.peek(5, 127) == 0x56


def test_4269_non_consuming_peek_and_state_roundtrip():
    d = Intel4269()
    d.set_key(2, 5, True)
    d.debounce_scans = 1
    d.scan_row = 2
    d.scan_keyboard()
    d.set_display(20, 0xA5)
    d.src(4)
    d.wrr(0xD)
    before = d.save_state()
    assert d.peek(2) == 1
    assert d.save_state() == before
    state = d.save_state()
    restored = Intel4269()
    restored.load_state(state)
    assert restored.peek(0) == 4
    assert restored.peek(1, 4) == 0xD
    assert restored.peek(2) == 1
    assert restored.peek(5, 20) == 0xA5


def test_4269_encoded_mode_does_not_scan_matrix():
    d = Intel4269()
    d.set_keyboard_mode(d.KEYBOARD_MODE_ENCODED)
    d.debounce_scans = 1
    d.set_key(2, 4, True)
    assert d.scan_keyboard() == 0
    assert d.key_fifo_count() == 0


def test_4269_sensor_mode_scans_sensor_matrix():
    d = Intel4269()
    d.set_keyboard_mode(d.KEYBOARD_MODE_SENSOR)
    d.debounce_scans = 1
    d.set_sensor(3, 5, True)
    d.scan_row = 3
    assert d.scan_keyboard() == 1
    assert d.sensor_ram[(3 << 3) | 5]
    assert d.interrupt_pending


def test_4269_wro_mode_selection_matches_intel_mode_bits():
    from emulator.devices.mcs40 import Intel4269

    d = Intel4269()
    d.configure_modes_from_wro(0b0000)
    assert d.keyboard_mode == d.KEYBOARD_MODE_SENSOR
    assert d.display_mode == "individual"
    d.configure_modes_from_wro(0b0101)
    assert d.keyboard_mode == d.KEYBOARD_MODE_SCANNED
    assert d.display_mode == "self_scan_20"
    d.configure_modes_from_wro(0b1011)
    assert d.keyboard_mode == d.KEYBOARD_MODE_ENCODED
    assert d.display_mode == "self_scan_16"


def test_4269_wro_rejects_reserved_input_mode():
    from emulator.devices.mcs40 import Intel4269

    d = Intel4269()
    try:
        d.configure_modes_from_wro(0b1100)
    except ValueError:
        pass
    else:
        raise AssertionError("reserved 4269 WRO input mode was accepted")


def test_4269_wr3_clear_uses_mode_specific_blank_code():
    from emulator.devices.mcs40 import Intel4269

    d = Intel4269()
    d.set_display(0, 0x12)
    d.receive_encoded_key(0x41)
    d.clear_display_and_keyboard()
    assert d.get_display(0) == 0xFF
    assert d.key_fifo_count() == 0
    d.set_display_mode("self_scan")
    d.set_display(0, 0x12)
    d.clear_display_and_keyboard()
    assert d.get_display(0) == 0x20


def test_4269_wro_mode_state_roundtrip_preserves_decoded_modes():
    from emulator.devices.mcs40 import Intel4269

    d = Intel4269()
    d.configure_modes_from_wro(0b1011)
    state = d.save_state()
    d2 = Intel4269()
    d2.load_state(state)
    assert d2.keyboard_mode == d.KEYBOARD_MODE_ENCODED
    assert d2.display_mode == "self_scan_16"


def test_4269_mcs4_attachment_uses_documented_cm_ram_address_one():
    from emulator.devices.mcs4 import MCS4Bus

    d = Intel4269()
    bus = MCS4Bus()
    bus.attach_4269(d)
    selected = (1 << 6) | (1 << 4) | 3
    handled, _ = bus.execute_4269_io("WRO", 0x05, selected)
    assert handled
    assert d.keyboard_mode == d.KEYBOARD_MODE_SCANNED
    assert d.display_mode == "self_scan_20"
    handled, _ = bus.execute_4269_io("WRM", 0x0A, selected)
    assert handled
    assert d.get_display(0) == 0x0A
    handled, value = bus.execute_4269_io("ROM", 0, selected)
    assert handled
    assert value == 0
    assert d.display_pointer == 2
    handled, _ = bus.execute_4269_io("WR1", 0, selected)
    assert handled
    handled, _ = bus.execute_4269_io("WMP", 0x0B, selected)
    assert handled
    handled, value = bus.execute_4269_io("RD3", 0, selected)
    assert handled and value == 0x0B


def test_4269_mcs4_attachment_rejects_other_ram_addresses_and_invalid_port():
    from emulator.devices.mcs4 import MCS4Bus

    bus = MCS4Bus()
    bus.attach_4269(Intel4269())
    wrong_ram = (1 << 6) | (2 << 4) | 0
    assert bus.execute_4269_io("WRO", 0, wrong_ram) == (False, None)
    invalid_port = (1 << 6) | (1 << 4) | 7
    assert bus.execute_4269_io("WRO", 0, invalid_port) == (False, None)


def test_4269_keyboard_io_instruction_boundary():
    from emulator.devices.mcs4 import MCS4Bus

    d = Intel4269()
    bus = MCS4Bus()
    bus.attach_4269(d)
    src = (1 << 6) | (1 << 4)
    bus.execute_4269_io("WRO", 0x05, src)
    d.receive_encoded_key(0xAB)
    handled, status = bus.execute_4269_io("RDO", 0, src)
    assert handled and status == 1
    handled, high = bus.execute_4269_io("RD1", 0, src)
    assert handled and high == 0xA
    handled, low = bus.execute_4269_io("RD2", 0, src)
    assert handled and low == 0xB
    assert d.key_fifo_count() == 0
