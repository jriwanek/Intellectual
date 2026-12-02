# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.decoder8205 import Intel8205


def test_8205_enabled_decodes_all_eight_addresses():
    dev = Intel8205(e1=False, e2=False, e3=True)
    for address in range(8):
        dev.set_address(address)
        outputs = dev.outputs
        assert len(outputs) == 8
        assert outputs.count(0) == 1
        assert outputs[address] == 0
        assert all(level == 1 for index, level in enumerate(outputs) if index != address)


def test_8205_enable_polarity_matches_documented_gate():
    dev = Intel8205(address=5)
    assert not dev.enabled
    assert dev.outputs == (1,) * 8

    dev.set_enable(False, False, True)
    assert dev.enabled
    assert dev.output(5) == 0

    for enables in (
        (True, False, True),
        (False, True, True),
        (False, False, False),
        (True, True, True),
    ):
        dev.set_enable(*enables)
        assert not dev.enabled
        assert dev.outputs == (1,) * 8


def test_8205_address_inputs_use_a0_as_lsb():
    dev = Intel8205(e1=False, e2=False, e3=True)
    dev.set_address_inputs(True, False, True)
    assert dev.address == 5
    assert dev.output(5) == 0


def test_8205_output_selection_is_exclusive():
    dev = Intel8205(address=3, e1=False, e2=False, e3=True)
    assert [dev.output(index) for index in range(8)] == [1, 1, 1, 0, 1, 1, 1, 1]


def test_8205_peek_is_non_consuming():
    dev = Intel8205(address=6, e1=False, e2=False, e3=True)
    state = dev.save_state()
    assert dev.peek(6) == 0
    assert dev.save_state() == state


def test_8205_state_round_trip():
    dev = Intel8205(address=7, e1=False, e2=True, e3=True)
    state = dev.save_state()
    restored = Intel8205()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.outputs == dev.outputs


def test_8205_reset_disables_decoder():
    dev = Intel8205(address=4, e1=False, e2=False, e3=True)
    dev.reset()
    assert dev.address == 0
    assert not dev.enabled
    assert dev.outputs == (1,) * 8


def test_8205_rejects_invalid_address_and_output():
    dev = Intel8205()
    for address in (-1, 8):
        try:
            dev.set_address(address)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid decoder address was accepted")
    for output in (-1, 8):
        try:
            dev.output(output)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid decoder output was accepted")
