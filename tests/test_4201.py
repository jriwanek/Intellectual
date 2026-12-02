# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4201, Intel4201A


def test_4201_exposes_configurable_crystal_and_documented_divide_modes():
    d = Intel4201(crystal_hz=5_185_000, mode=1)
    assert d.divide_factor == 7
    assert d.output_clock_hz == 5_185_000 / 7
    d.set_mode(2)
    assert d.divide_factor == 4
    assert d.output_clock_hz == 5_185_000 / 4


def test_4201_two_phase_outputs_never_overlap_in_both_modes():
    for mode in (1, 2):
        d = Intel4201(mode=mode)
        d.set_reset_input(False)
        samples = [d.clock_tick() for _ in range(d.divide_factor * 2)]
        assert all(not (s["phase1"] and s["phase2"]) for s in samples)
        assert any(s["phase1"] for s in samples)
        assert any(s["phase2"] for s in samples)


def test_4201_missing_ground_suppresses_ttl_but_keeps_mos_clock():
    d = Intel4201()
    d.set_reset_input(False)
    d.set_ground_connected(False)
    sample = d.clock_tick()
    assert sample["phase1"] or sample["phase2"]
    assert not sample["phase1_ttl"]
    assert not sample["phase2_ttl"]
    d.set_ground_connected(True)
    sample = d.outputs()
    assert sample["phase1_ttl"] == sample["phase1"]
    assert sample["phase2_ttl"] == sample["phase2"]


def test_4201_reset_input_forces_reset_output_and_quiet_clock():
    d = Intel4201()
    d.clock_tick()
    d.set_reset_input(True)
    assert d.reset_output
    assert not d.phase1
    assert not d.phase2
    d.set_reset_input(False)
    assert not d.reset_output


def test_4201_single_step_request_rearms_stop_on_acknowledge_edge():
    d = Intel4201()
    d.set_reset_input(False)
    d.request_single_step()
    d.clock_tick()
    assert d.single_step_active
    assert not d.stop_output
    d.set_stop_acknowledge(True)
    assert d.stop_output
    assert not d.single_step_active
    assert not d.single_step_pending


def test_4201_spdt_single_step_contact_requests_one_step():
    d = Intel4201()
    d.set_reset_input(False)
    d.set_single_step_contacts(n_open=True, n_closed=False)
    d.clock_tick()
    assert d.single_step_active
    d.set_stop_acknowledge(True)
    assert d.stop_output


def test_4201a_uses_same_externally_visible_clock_generator_contract():
    d = Intel4201A(crystal_hz=5_185_000, mode=1)
    d.set_reset_input(False)
    for _ in range(8):
        d.clock_tick()
    assert d.name == "4201A"
    assert d.divide_factor == 7


def test_4201_state_roundtrip_is_deterministic():
    d = Intel4201(mode=2)
    d.set_reset_input(False)
    d.set_ground_connected(False)
    d.request_single_step()
    d.clock_tick()
    state = d.save_state()
    restored = Intel4201()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.outputs() == d.outputs()
