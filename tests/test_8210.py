# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8210


def test_8210_low_voltage_driver_enable_pairs():
    dev = Intel8210()
    assert dev.drive(0x0F, ea=True, eb=False) == 0x03
    assert dev.outputs[:4] == (True, True, False, False)
    assert dev.drive(0x0F, ea=False, eb=True) == 0x0C


def test_8210_disabled_low_outputs_are_low():
    dev = Intel8210()
    dev.set_inputs(d1=True, d2=True, d3=True, d4=True, ea=False, eb=False)
    assert dev.low_voltage_outputs == (False, False, False, False)


def test_8210_high_voltage_driver_requires_all_three_inputs():
    dev = Intel8210()
    assert not dev.clock_enable(True, True, False)
    assert not dev.clock_enable(True, False, True)
    assert not dev.clock_enable(False, True, True)
    assert dev.clock_enable(True, True, True)


def test_8210_inputs_and_outputs_serialize():
    dev = Intel8210()
    dev.set_inputs(d1=True, d3=True, d5=True, d6=True, d7=True, ea=True, eb=True)
    state = dev.save_state()
    restored = Intel8210()
    restored.load_state(state)
    assert restored.outputs == dev.outputs
    assert restored.ea and restored.eb


def test_8210_documented_timing_metadata():
    dev = Intel8210()
    assert dev.propagation_delay_ns(0, "rise", "min") == 5
    assert dev.propagation_delay_ns(3, "fall", "typ") == 13
    assert dev.propagation_delay_ns(4, "rise", "max") == 40
    assert dev.propagation_delay_ns(4, "fall", "min") == 10
    assert dev.electrical_metadata["low_voltage_test_load_pf"] == 200
    assert dev.electrical_metadata["high_voltage_external_pnp"] == "2N5057 or equivalent"


def test_8210_timing_metadata_rejects_invalid_selectors():
    dev = Intel8210()
    for args in ((5, "rise", "max"), (0, "sideways", "max"), (0, "rise", "bad")):
        try:
            dev.propagation_delay_ns(*args)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid 8210 timing selector was accepted")


def test_8210_documented_dc_and_protection_metadata():
    dev = Intel8210()
    meta = dev.electrical_metadata
    assert meta["input_low_max_v"] == 0.8
    assert meta["input_high_min_v"] == 2.0
    assert meta["data_input_load_current_max_ma"] == -0.25
    assert meta["enable_input_load_current_max_ma"] == -0.50
    assert meta["data_input_leakage_max_ua"] == 10
    assert meta["enable_input_leakage_max_ua"] == 20
    assert meta["output_low_max_v"] == 0.45
    assert meta["low_output_source_current_ma"] == -75
    assert meta["low_output_sink_current_ma"] == 75
    assert meta["high_output_source_current_ma"] == -100
    assert meta["high_output_sink_current_ma"] == 100
    assert meta["output_clamp_diodes"] is True
    assert meta["absolute_max_vcc_v"] == 7.0
    assert meta["absolute_max_vdd_v"] == 13.0
    assert meta["absolute_max_input_v"] == 5.5
    assert meta["absolute_max_low_output_v"] == 7.0
    assert meta["absolute_max_high_output_v"] == 13.0
