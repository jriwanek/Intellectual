# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8212 import Intel8212


def test_8212_output_mode_latches_on_selection_and_drives_output():
    port = Intel8212()
    port.set_mode(True)
    port.write_data(0xA5)
    assert port.data_output == 0
    port.set_device_select(False, True)
    assert port.data_output == 0xA5
    assert port.service_request
    assert not port.interrupt


def test_8212_input_mode_latches_on_strobe_falling_edge():
    port = Intel8212()
    port.set_mode(False)
    port.set_device_select(False, True)
    port.write_data(0x5A)
    assert port.data_latch == 0x5A
    port.set_strobe(False)
    assert port.data_latch == 0x5A
    assert port.interrupt
    port.set_strobe(True)
    assert port.interrupt


def test_8212_selection_sets_service_request_and_tri_states_when_unselected():
    port = Intel8212()
    port.set_mode(False)
    port.set_device_select(False, True)
    assert port.data_output == port.data_latch
    port.set_strobe(False)
    assert port.interrupt
    port.set_device_select(True, False)
    assert port.data_output is None
    assert not port.interrupt


def test_8212_clear_resets_latch_and_service_request():
    port = Intel8212()
    port.set_mode(True)
    port.set_device_select(False, True)
    port.write_data(0xFF)
    port.clear()
    assert port.data_latch == 0
    assert port.service_request
    assert not port.interrupt


def test_8212_state_round_trip():
    port = Intel8212()
    port.set_mode(False)
    port.set_device_select(False, True)
    port.write_data(0xC3)
    port.set_strobe(False)
    state = port.save_state()
    restored = Intel8212()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.data_latch == 0xC3
    assert restored.interrupt
