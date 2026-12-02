# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.isbc544_decoder import IntelISBC544IODecoder


def test_isbc544_e6_selects_8205_output_5_for_pic():
    dev = IntelISBC544IODecoder()
    dev.decode_port(0xE6)
    assert dev.chip_select_code == 0xD
    assert dev.selected_output == 5
    assert dev.selected_device == "pic"
    assert dev.decoder.outputs == (1, 1, 1, 1, 1, 0, 1, 1)


def test_isbc544_standard_io_decode_table():
    dev = IntelISBC544IODecoder()
    expected = {
        0xD0: (4, "usart-0"),
        0xD2: (5, "usart-1"),
        0xD4: (6, "usart-2"),
        0xD6: (7, "usart-3"),
        0xD8: (0, "pit-0"),
        0xDC: (1, "pit-1"),
        0xE4: (3, "master-mode"),
        0xE5: (4, "master-mode-reset"),
        0xE8: (2, "ppi-ram"),
    }
    for port, (output, device) in expected.items():
        dev.decode_port(port)
        if output is None:
            assert dev.selected_output is None
        else:
            assert dev.selected_output == output
        assert dev.selected_device == device


def test_isbc544_undefined_io_port_disables_8205():
    dev = IntelISBC544IODecoder()
    dev.decode_port(0x00)
    assert dev.selected_output is None
    assert dev.selected_device is None
    assert dev.decoder.outputs == (1,) * 8


def test_isbc544_decoder_state_round_trip():
    dev = IntelISBC544IODecoder()
    dev.decode_port(0xE6)
    state = dev.save_state()
    restored = IntelISBC544IODecoder()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.selected_output == 5
    assert restored.selected_device == "pic"
