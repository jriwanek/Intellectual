# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8282, Intel8283


def test_8282_is_transparent_while_strobe_high_and_latches_on_falling_edge():
    dev = Intel8282()
    dev.set_output_enable(False)
    dev.set_inputs(0x12)
    assert dev.outputs == 0
    dev.strobe_high()
    dev.set_inputs(0x34)
    assert dev.outputs == 0x34
    dev.strobe_low()
    dev.set_inputs(0x56)
    assert dev.outputs == 0x34


def test_8282_output_enable_is_active_low_and_high_impedance_is_inspected_as_ff():
    dev = Intel8282()
    dev.set_inputs(0xA5)
    dev.strobe_high()
    dev.strobe_low()
    assert dev.outputs is None
    assert dev.peek(2) == 0xFF
    dev.set_output_enable(False)
    assert dev.outputs == 0xA5
    dev.set_output_enable(True)
    assert dev.outputs is None


def test_8283_inverts_latched_data():
    dev = Intel8283()
    dev.set_output_enable(False)
    dev.set_inputs(0x0F)
    dev.strobe_high()
    dev.strobe_low()
    assert dev.outputs == 0xF0


def test_8282_and_8283_state_round_trip():
    for cls in (Intel8282, Intel8283):
        dev = cls()
        dev.set_output_enable(False)
        dev.set_inputs(0x5A)
        dev.strobe_high()
        dev.set_inputs(0xC3)
        state = dev.save_state()
        restored = cls()
        restored.load_state(state)
        assert restored.data_input == 0xC3
        assert restored.latched_data == 0xC3
        assert restored.outputs == (0xC3 if cls is Intel8282 else 0x3C)


def test_8282_8283_documented_ac_timing_metadata():
    non_inverting = Intel8282().timing_parameters
    inverting = Intel8283().timing_parameters
    assert non_inverting["input_to_output_max"] == 35
    assert non_inverting["strobe_to_output_max"] == 55
    assert inverting["input_to_output_max"] == 25
    assert inverting["strobe_to_output_max"] == 45
    assert non_inverting["output_disable_max"] == 25
    assert non_inverting["output_enable_min"] == 10
    assert non_inverting["output_enable_max"] == 50
    assert non_inverting["input_setup_to_strobe_min"] == 0
    assert non_inverting["input_hold_after_strobe_min"] == 25
    assert non_inverting["strobe_high_min"] == 15


def test_8282_8283_apply_8086_ale_latches_on_trailing_edge():
    for cls, expected in ((Intel8282, 0x5A), (Intel8283, 0xA5)):
        dev = cls()
        dev.set_output_enable(False)
        assert dev.apply_ale(0x5A, True) == expected
        assert dev.latched_data == 0x5A
        assert dev.apply_ale(0xA5, False) == (0xA5 if cls is Intel8282 else 0x5A)
        assert dev.latched_data == 0xA5


def test_8282_8283_apply_ale_preserves_high_impedance_output():
    for cls in (Intel8282, Intel8283):
        dev = cls()
        assert dev.apply_ale(0x3C, True) is None
        assert dev.apply_ale(0xC3, False) is None
        assert dev.latched_data == 0xC3
