# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.keyboard8278 import Intel8278


def test_mode_set_and_reset_defaults():
    device = Intel8278()
    assert device.display_digits == 16
    assert device.display_data() == b"\x00" * 16
    device.write_command(0x1F)
    assert device.keyboard_special_function
    assert device.right_entry
    assert device.irq_disabled
    assert not device.multiple_key_error_enabled
    assert device.display_digits == 8


def test_display_write_read_and_auto_increment():
    device = Intel8278()
    device.write_command(0x20 | 0x10 | 0x03)
    device.write(0, 0x41)
    device.write(0, 0x42)
    assert device.display_data()[3:5] == b"AB"
    device.write_command(0x60 | 0x10 | 0x03)
    assert device.read(0) == 0x41
    assert device.read(0) == 0x42


def test_fifo_key_entry_interrupt_and_readback():
    device = Intel8278()
    interrupts = []
    device.add_interrupt_observer(lambda: interrupts.append(True))
    assert device.signal_key_closure(2, 5)
    assert device.peek(0) == ((5 << 3) | 2)
    assert device.read_status() & 0x0F == 1
    assert interrupts == [True]
    assert device.read(0) == ((5 << 3) | 2)
    assert device.read_status() & 0x0F == 0


def test_special_function_release_encoding():
    device = Intel8278()
    device.write_command(0x01)
    assert device.signal_key_release(7, 9)
    assert device.read(0) == 0x80 | (9 << 3) | 7


def test_fifo_overrun_sets_keyboard_error():
    device = Intel8278()
    for value in range(8):
        assert device.push_key_code(value)
    assert not device.push_key_code(8)
    assert device.read_status() & device.STATUS_KEYBOARD_ERROR


def test_clear_blank_command_fields():
    device = Intel8278()
    device.blank = False
    device.display_ram[:] = bytes(range(16))
    device.push_key_code(0x55)
    device.write_command(0xB0 | 0x04 | 0x02 | 0x08)
    assert device.blank
    assert device.display_data() == b"\xff" * 16
    assert device.read_status() & 0x0F == 0
    device.blank = True
    device.write_command(0xB0)
    assert not device.blank


def test_state_round_trip():
    device = Intel8278()
    device.write_command(0x20 | 0x10 | 0x05)
    device.write(0, 0xAA)
    device.signal_key_closure(1, 4)
    state = device.save_state()
    restored = Intel8278()
    restored.load_state(state)
    assert restored.display_data() == device.display_data()
    assert restored.peek(0) == device.peek(0)
    assert restored.read_status() == device.read_status()


def test_8085_machine_attachment():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    machine = Intel8085Machine(
        memory=MemoryBus(0x10000), io=IOBus(), clock=Clock(1_000_000), bus=MCS80Bus()
    )
    keyboard = machine.attach_8278(base_port=0xA0)
    machine.io.write(0xA1, 0x20 | 0x10)
    machine.io.write(0xA0, 0x4B)
    assert keyboard.display_ram[0] == 0x4B


def test_keyboard_full_scan_debounce_requires_two_identical_scans():
    device = Intel8278()
    matrix = [[False] * 16 for _ in range(8)]
    matrix[2][5] = True
    assert not device.scan_matrix(matrix)
    assert device.read_status() & 0x0F == 0
    assert device.scan_matrix(matrix)
    assert device.read(0) == (5 << 3) | 2


def test_keyboard_multiple_closure_error_during_scan():
    device = Intel8278()
    matrix = [[False] * 16 for _ in range(8)]
    matrix[1][2] = True
    matrix[3][4] = True
    assert not device.scan_matrix(matrix)
    assert not device.scan_matrix(matrix)
    assert device.read_status() & device.STATUS_KEYBOARD_ERROR
    assert device.tone_active
    assert device.tone_remaining_ms == 10
    assert device.read_status() & 0x0F == 0
    device.tick(10)
    assert not device.tone_active


def test_keyboard_special_function_scan_reports_release():
    device = Intel8278()
    device.write_command(0x01)
    matrix = [[False] * 16 for _ in range(8)]
    matrix[0][7] = True
    device.scan_matrix(matrix)
    assert device.scan_matrix(matrix)
    assert device.read(0) == (7 << 3)
    matrix[0][7] = False
    device.scan_matrix(matrix)
    assert device.scan_matrix(matrix)
    assert device.read(0) == 0x80 | (7 << 3)


def test_keyboard_scan_state_round_trip():
    device = Intel8278()
    matrix = [[False] * 16 for _ in range(8)]
    matrix[4][9] = True
    device.scan_matrix(matrix)
    state = device.save_state()
    restored = Intel8278()
    restored.load_state(state)
    assert restored.scan_cycles == device.scan_cycles
    assert restored._keyboard_candidate == device._keyboard_candidate
    assert restored._keyboard_candidate_valid == device._keyboard_candidate_valid


def test_display_multiplex_step_outputs_nibble_and_advances_scan_position():
    device = Intel8278()
    device.blank = False
    device.display_ram[:4] = bytes((0xA1, 0xB2, 0xC3, 0xD4))
    assert device.display_scan_step() == 0x01
    assert device.display_scan_output == 0x01
    assert device.display_scan_index == 1
    assert device.display_scan_output_enabled
    assert device.display_scan_step() == 0x02
    assert device.display_scan_index == 2


def test_display_multiplex_respects_blank_state():
    device = Intel8278()
    device.display_ram[0] = 0x5A
    assert device.display_scan_step() == 0x0A
    assert not device.display_scan_output_enabled
    device.blank = False
    assert device.display_scan_step() == 0x00
    assert device.display_scan_output_enabled


def test_display_multiplex_tick_uses_documented_0_75ms_boundary_and_round_trips():
    device = Intel8278()
    device.blank = False
    device.display_ram[0] = 0x31
    device.display_ram[1] = 0x42
    device.tick(0.74)
    assert device.display_scan_index == 0
    device.tick(0.01)
    assert device.display_scan_index == 1
    assert device.display_scan_output == 0x01
    state = device.save_state()
    restored = Intel8278()
    restored.load_state(state)
    assert restored.display_scan_index == device.display_scan_index
    assert restored.display_scan_output == device.display_scan_output
    assert restored.display_scan_output_enabled == device.display_scan_output_enabled
    assert restored.display_scan_elapsed_ms == device.display_scan_elapsed_ms


def test_capacitive_keyboard_logical_hys_kcl_sequence():
    device = Intel8278()
    assert device.hys_output
    assert not device.kcl_pulse
    assert device.capacitive_scan_step(False) is False
    assert device.kcl_pulse is False
    assert device.hys_output
    assert device.sync_output
    assert device.capacitive_scan_step(True) is False
    assert device.hys_output is False
    assert device.capacitive_key_recorded is False
    assert device.capacitive_scan_step(True) is True
    assert device.capacitive_key_recorded


def test_capacitive_keyboard_state_round_trip():
    device = Intel8278()
    device.capacitive_scan_step(True)
    state = device.save_state()
    restored = Intel8278()
    restored.load_state(state)
    assert restored.hys_output == device.hys_output
    assert restored.capacitive_key_recorded == device.capacitive_key_recorded
    assert restored.sync_output == device.sync_output
