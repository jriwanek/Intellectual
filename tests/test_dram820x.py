# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.dram820x import Intel8202, Intel8203, Intel8206Cascade, Intel8207
from emulator.devices.ecc8206 import Intel8206


def test_8202_read_write_and_multiplexed_address():
    dev = Intel8202(memory_size=64 * 1024)
    dev.request_write(0x1234, 0xA5)
    assert not dev.ready
    dev.clock()
    assert dev.ready and dev.acknowledge
    dev.request_read(0x1234)
    dev.clock()
    assert dev.read_data() == 0xA5
    assert dev.row_address == 0x12
    assert dev.column_address == 0x34
    assert dev.address_bus == 0x34


def test_8202_refresh_is_arbitrated_when_idle():
    dev = Intel8202(memory_size=64 * 1024)
    dev.request_refresh(external=True)
    dev.clock()
    assert not dev.refresh_pending
    assert dev.refresh_count == 1
    assert dev.ready


def test_8202_active_cycle_blocks_refresh_until_complete():
    dev = Intel8202(memory_size=64 * 1024)
    dev.request_read(0x1000)
    dev.request_refresh()
    assert dev.refresh_pending
    dev.clock()
    assert dev.read_data() == 0
    assert dev.refresh_pending
    dev.clock()
    assert not dev.refresh_pending


def test_8202_state_round_trip():
    dev = Intel8202(memory_size=64 * 1024)
    dev.request_write(0x55AA, 0x5C)
    dev.clock()
    state = dev.save_state()
    other = Intel8202(memory_size=64 * 1024)
    other.load_state(state)
    other.request_read(0x55AA)
    other.clock()
    assert other.read_data() == 0x5C


def test_8203_density_and_bank_selection():
    dev = Intel8203(sixteen_kbit=True)
    dev.set_bank(3)
    assert dev.bank_select == 3
    dev.request_write(0x1234, 0x77)
    dev.clock()
    dev.request_read(0x1234)
    dev.clock()
    assert dev.read_data() == 0x77


def test_8207_single_port_and_dual_port_arbitration():
    dev = Intel8207(memory_size=256 * 1024)
    dev.request_port_write("A", 0x12345, 0x81)
    dev.clock()
    dev.set_configuration(dual_port=True, port_priority=("B", "A", "R"))
    dev.request_port_read("B", 0x12345)
    dev.clock()
    dev.clock()
    assert dev.read_data() == 0x81


def test_8207_lock_blocks_other_port():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True)
    dev.set_lock("A")
    dev.request_port_write("B", 0x20, 0x99)
    dev.clock()
    assert dev.pending_port == "B"
    dev.set_lock("B")
    dev.clock()
    assert dev.ready


def test_8207_refresh_interval_generates_request():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(refresh_interval=2)
    dev.clock(2)
    assert dev.refresh_pending


def test_8207_ecc_write_read_and_correctable_scrub():
    dev = Intel8207(memory_size=256 * 1024)
    dev.configure_ecc(enabled=True, scrub=True)
    dev.ecc_write_word(0x120, 0xA55A)
    data, result = dev.ecc_read_word(0x120)
    assert data == 0xA55A
    assert not result.error
    dev.ecc_inject_data_error(0x120, 7)
    data, result = dev.ecc_read_word(0x120)
    assert data == 0xA55A
    assert result.correctable and result.corrected
    assert dev.ecc_error and dev.ecc_correctable_error
    data, result = dev.ecc_read_word(0x120)
    assert data == 0xA55A
    assert not result.error


def test_8207_ecc_write_zero_initializes_valid_check_bits():
    dev = Intel8207(memory_size=4096)
    dev.configure_ecc(enabled=True)
    dev.ecc_write_word(0x100, 0xFFFF, write_zero=True)
    data, result = dev.ecc_read_word(0x100)
    assert data == 0
    assert not result.error


def test_8207_ecc_requires_explicit_enablement():
    dev = Intel8207(memory_size=4096)
    try:
        dev.ecc_read_word(0)
    except RuntimeError as exc:
        assert "ECC mode" in str(exc)
    else:
        raise AssertionError("ECC access must require explicit ECC mode")


def test_8207_ecc_state_round_trip():
    dev = Intel8207(memory_size=4096)
    dev.configure_ecc(enabled=True, scrub=False)
    dev.ecc_write_word(0x200, 0x1234)
    dev.ecc_inject_data_error(0x200, 3)
    _, result = dev.ecc_read_word(0x200)
    assert result.correctable
    state = dev.save_state()
    other = Intel8207(memory_size=4096)
    other.load_state(state)
    assert other.ecc_enabled
    assert other.ecc_syndrome == dev.ecc_syndrome
    data, result = other.ecc_read_word(0x200)
    assert data == 0x1234
    assert result.corrected


def test_8206_cascade_partial_parity_is_xored_at_master():
    cascade = Intel8206Cascade(data_bits=16, chip_count=2)
    words = (0x1234, 0xABCD)
    checks = tuple(cascade.chips[i].generate_check_bits(words[i]) for i in range(2))
    assert cascade.read_partial_parity(words, checks) == 0
    # A single altered data bit contributes a non-zero partial-parity vector.
    altered = list(words)
    altered[1] ^= 1 << 7
    assert cascade.read_partial_parity(tuple(altered), checks) != 0


def test_8206_cascade_exposes_master_slave_ppi_topology():
    cascade = Intel8206Cascade(chip_count=5)
    assert cascade.slave_count == 4
    assert cascade.slave_position(1) == 1
    assert cascade.slave_position(4) == 4
    assert cascade.slave_number_inputs == 4
    assert cascade.topology() == {
        "master_index": 0,
        "slave_count": 4,
        "slave_positions": (1, 2, 3, 4),
        "slave_number_inputs": 4,
        "external_xor_levels": 2,
    }


def test_8206_cascade_exposes_documented_xor_levels():
    assert Intel8206Cascade(chip_count=2).xor_levels == 0
    assert Intel8206Cascade(chip_count=3).xor_levels == 1
    assert Intel8206Cascade(chip_count=5).xor_levels == 2


def test_8206_cascade_exposes_documented_system_widths():
    assert Intel8206Cascade(chip_count=2).system_data_bits == 32
    assert Intel8206Cascade(chip_count=3).system_data_bits == 48
    assert Intel8206Cascade(chip_count=4).system_data_bits == 64
    assert Intel8206Cascade(chip_count=5).system_data_bits == 80
    assert Intel8206Cascade(chip_count=2).system_check_bits == 7
    assert Intel8206Cascade(chip_count=5).system_check_bits == 8


def test_8206_cascade_xor_tree_contains_only_slave_outputs():
    cascade = Intel8206Cascade(chip_count=3)
    contributions = (0x01, 0x02, 0x04)
    assert cascade.combine_slave_partial_parity(contributions[1:]) == 0x06
    assert cascade.combine_partial_parity(contributions) == 0x07


def test_8206_cascade_returns_master_syndrome_to_slaves():
    cascade = Intel8206Cascade(chip_count=2)
    assert cascade.return_syndrome(0x2A) == 0x2A
    assert cascade.syndrome == 0x2A


def test_8206_cascade_state_round_trip():
    cascade = Intel8206Cascade(chip_count=2)
    cascade.return_syndrome(0x15)
    state = cascade.save_state()
    other = Intel8206Cascade(chip_count=2)
    other.load_state(state)
    assert other.syndrome == 0x15


def test_8207_ecc_adds_documented_single_wait_state():
    dev = Intel8207(memory_size=4096)
    assert dev.access_wait_states("read") == 0
    dev.configure_ecc(enabled=True)
    assert dev.ecc_propagation_delay_ns == 67
    assert dev.ecc_wait_state_required
    assert dev.ecc_wait_states == 1
    assert dev.access_wait_states("read") == 1
    assert dev.access_wait_states("write") == 1


def test_8207_ecc_cycle_delay_converts_to_processor_periods():
    dev = Intel8207(memory_size=64 * 1024)
    dev.configure_ecc(enabled=True)
    assert dev.ecc_wait_states_for_clock(10_000_000) == 1
    assert dev.ecc_wait_states_for_clock(20_000_000) == 2
    assert dev.ecc_wait_states_for_clock(50_000_000) == 4
    dev.configure_ecc(enabled=False)
    assert dev.ecc_wait_states_for_clock(50_000_000) == 0


def test_8207_ecc_wait_state_state_round_trip():
    dev = Intel8207(memory_size=4096)
    dev.configure_ecc(enabled=True)
    state = dev.save_state()
    other = Intel8207(memory_size=4096)
    other.load_state(state)
    assert other.ecc_propagation_delay_ns == 67
    assert other.ecc_wait_states == 1


def test_8202_internal_refresh_timer_and_counter() -> None:
    dev = Intel8202(memory_size=64 * 1024, clock_hz=20_000_000, refresh_period_us=15.625)
    dev.clock(312)
    assert not dev.refresh_pending
    dev.clock(1)
    assert dev.refresh_pending
    dev.clock()
    assert dev.refresh_count == 1


def test_8202_external_refresh_resets_internal_timer() -> None:
    dev = Intel8202(memory_size=64 * 1024, clock_hz=20_000_000, refresh_period_us=15.625)
    dev.clock(100)
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.refresh_count == 1
    dev.clock(312)
    assert not dev.refresh_pending


def test_8203_refresh_rows_can_model_4k_and_64k_devices() -> None:
    dev = Intel8203(memory_size=64 * 1024, sixteen_kbit=True, refresh_rows=64)
    assert dev.refresh_rows == 64
    dev.clock(1)
    assert dev.refresh_count == 0


def test_8206_ac_timing_metadata_matches_intel_1987_table():
    fast = Intel8206(data_bits=16, variant="8206-1")
    standard = Intel8206(data_bits=16, variant="8206")
    assert fast.ac_timing_parameters()["tdvqv_corrected_data_from_data_check"] == 55
    assert standard.ac_timing_parameters()["tdvqv_corrected_data_from_data_check"] == 67
    assert fast.ac_timing_parameters()["tdvsv_syndrome_from_data_check"] == 40
    assert standard.ac_timing_parameters()["tdvsv_syndrome_from_data_check"] == 55
    assert fast.ac_timing_parameters()["tdvcv_ce_from_data_check"] == 50
    assert standard.ac_timing_parameters()["tdvcv_ce_from_data_check"] == 70
    assert fast.ac_timing_parameters()["tblqz_corrected_data_float"] == 25
    assert standard.ac_timing_parameters()["tblqz_corrected_data_float"] == 28


def test_8207_documented_synchronous_processor_interface_timing():
    dev = Intel8207(memory_size=4096)
    timing = dev.processor_interface_timing(16_000_000)
    assert timing["clock_period_ns"] == 62.5
    assert timing["pe_to_clk_falling_setup_ns"] == 27
    assert timing["rd_wr_pe_pctl_to_clk_falling_setup_ns"] == 20
    assert timing["rd_wr_pe_pctl_to_clk_falling_hold_ns"] == 0
    assert timing["clk_falling_to_ras_max_ns"] == 35
    assert timing["clk_falling_to_xack_max_ns"] == 35
    assert timing["aack_strobe_clocks"] == 3
    assert timing["aack_strobe_duration_ns"] == 187.5

    slow = dev.processor_interface_timing(16_000_000, fast_cycle=False)
    assert slow["aack_strobe_clocks"] == 2
    assert slow["aack_strobe_duration_ns"] == 125.0


def test_8207_documented_80286_interface_modes_and_latch_boundary():
    dev = Intel8207(memory_size=4096)
    assert dev.interface_configuration["mode"] == "synchronous_status"
    assert not dev.interface_configuration["address_latch_required"]

    dev.configure_interface("asynchronous_status")
    assert dev.interface_configuration["status_interface"]
    assert not dev.interface_configuration["command_interface"]
    assert dev.interface_configuration["address_latch_required"]

    dev.configure_interface("synchronous_command")
    assert dev.interface_configuration["command_interface"]
    assert dev.interface_configuration["address_latch_required"]

    dev.set_configuration(dual_port=True)
    dev.configure_interface("synchronous_status")
    assert dev.interface_configuration["address_latch_required"]


def test_8207_interface_mode_state_round_trip():
    dev = Intel8207(memory_size=4096)
    dev.configure_interface("asynchronous_command")
    state = dev.save_state()
    other = Intel8207(memory_size=4096)
    other.load_state(state)
    assert other.interface_mode == "asynchronous_command"
    assert other.interface_configuration == dev.interface_configuration


def test_8202_advanced_read_mode_repurposes_external_refresh_request():
    dev = Intel8202(memory_size=64 * 1024)
    dev.set_advanced_read_mode(True)
    dev.request_refresh(external=True)
    assert not dev.refresh_pending
    state = dev.save_state()
    other = Intel8202(memory_size=64 * 1024)
    other.load_state(state)
    assert other.advanced_read_mode


def test_8202_external_refresh_request_is_accepted_outside_advanced_read_mode():
    dev = Intel8202(memory_size=64 * 1024)
    dev.request_refresh(external=True)
    assert dev.refresh_pending


def test_8202_advanced_read_ale_samples_s1_as_read_request():
    dev = Intel8202(memory_size=64 * 1024)
    dev.set_address(0x1234)
    dev.set_advanced_read_mode(True)
    assert dev.sample_advanced_read_ale(True)
    assert dev.cycle is not None
    assert dev.cycle.kind == "read"
    assert dev.cycle.address == 0x1234


def test_8202_advanced_read_ale_does_not_request_when_s1_low():
    dev = Intel8202(memory_size=64 * 1024)
    dev.set_advanced_read_mode(True)
    assert not dev.sample_advanced_read_ale(False)
    assert dev.cycle is None


def test_8202_advanced_read_ale_requires_mode():
    dev = Intel8202(memory_size=64 * 1024)
    try:
        dev.sample_advanced_read_ale(True)
    except RuntimeError:
        pass
    else:
        raise AssertionError("ALE sampling must require Advanced Read mode")


def test_8202_documented_ac_timing_at_20_mhz() -> None:
    dev = Intel8202(clock_hz=20_000_000)
    timing = dev.timing_ns
    assert timing["tp"] == 50.0
    assert timing["tRC"] == (470.0, 600.0)
    assert timing["tRCO"] == (90.0, 130.0)
    assert timing["tCAS"] == 250.0
    assert timing["tRP"] == 170.0
    assert timing["tREF_64"] == (27400.0, 28800.0)
    assert timing["tREF_128"] == (13200.0, 14400.0)
    assert timing["tASR"] == "tpH"
    assert timing["tCR"] == "tpH+30..tpH+tp+75"


def test_8202_ac_timing_rejects_clock_outside_documented_period() -> None:
    assert Intel8202(clock_hz=18_520_000).timing_ns["tp"] < 54.0
    try:
        Intel8202(clock_hz=25_100_000).timing_ns
    except ValueError as exc:
        assert "40..54 ns" in str(exc)
    else:
        raise AssertionError("8202 timing metadata accepted an out-of-range clock")


def test_8202_cycle_waveform_exposes_documented_logical_edge_order() -> None:
    dev = Intel8202(clock_hz=20_000_000)
    waveform = dev.cycle_waveform(external_clock_high_ns=25.0)
    names = [name for name, _ in waveform]
    assert names == list(dev.cycle_edge_order[:-1])
    assert dev.cycle_edge_order[-1] == "RAS_deasserted"
    assert waveform[3][1] == 115.0
    assert waveform[4][1] == 290.0
    assert waveform[5][1] == 365.0
    assert waveform[6][1] == 365.0


def test_8202_cycle_timing_rejects_invalid_external_clock_high_time() -> None:
    dev = Intel8202(clock_hz=20_000_000)
    try:
        dev.cycle_timing(external_clock_high_ns=51.0)
    except ValueError:
        pass
    else:
        raise AssertionError("8202 accepted external high time longer than tp")


def test_8207_documented_a1_a2_bank_selection_and_interleave_penalty():
    dev = Intel8207(memory_size=256 * 1024)
    assert [dev.bank_select_for_address(address) for address in (0, 2, 4, 6)] == [0, 1, 2, 3]
    assert dev.interleave_wait_states(0x100, 0x108) == 1
    assert dev.interleave_wait_states(0x100, 0x102) == 0


def test_8207_ram_bank_population_rejects_unpopulated_bank():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(ram_banks=2)
    assert dev.bank_is_valid(0x0000)
    assert dev.bank_is_valid(0x0002)
    assert not dev.bank_is_valid(0x0004)
    try:
        dev.request_port_read("A", 0x0004)
    except RuntimeError as exc:
        assert "unpopulated RAM bank" in str(exc)
    else:
        raise AssertionError("8207 must reject an address selecting an unpopulated bank")


def test_8207_same_bank_access_inserts_one_logical_wait_cycle():
    dev = Intel8207(memory_size=256 * 1024)
    dev.request_port_write("A", 0x1000, 0x5A)
    dev.clock()
    dev.request_port_read("A", 0x1000)
    assert dev.pending_port == "A"
    dev.clock()
    assert dev.pending_port == "A"
    assert dev.cycle is None
    assert not dev.ready
    dev.clock()
    assert dev.read_data() == 0x5A


def test_8207_dual_port_requests_are_queued_and_selected_port_is_retained():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True)
    dev.request_port_write("A", 0x100, 0x11)
    dev.request_port_write("B", 0x102, 0x22)
    assert dev.pending_ports == ("B",)
    dev.clock()
    assert dev.selected_port == "A"
    dev.clock()
    assert dev.pending_ports == ()
    assert dev.selected_port == "B"
    dev.request_port_read("B", 0x102)
    dev.clock()
    dev.clock()
    assert dev.read_data() == 0x22


def test_8207_port_a_priority_can_override_selected_port_when_both_wait():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, priority_mode="port_a")
    dev.selected_port = "B"
    dev.request_port_read("A", 0x100)
    dev.request_port_read("B", 0x102)
    dev.clock()
    assert dev.selected_port == "A"


def test_8207_lock_latches_currently_selected_port_and_masks_other_port():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True)
    dev.selected_port = "A"
    assert dev.assert_lock() == "A"
    dev.request_port_write("B", 0x100, 0x55)
    dev.clock()
    assert dev.pending_port == "B"
    assert dev.cycle is None
    dev.request_port_write("A", 0x102, 0x66)
    dev.clock()
    assert dev.cycle is None
    assert dev.selected_port == "A"
    assert dev.pending_port == "B"
    dev.set_lock(None)


def test_8207_refresh_can_run_while_lock_is_active_when_locked_port_idle():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, refresh_interval=100000)
    dev.selected_port = "A"
    dev.assert_lock()
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.refresh_count == 1
    assert dev.locked_port == "A"


def test_8207_arbitration_state_round_trip_preserves_queues_and_lock():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, priority_mode="port_a")
    dev.selected_port = "B"
    dev.set_lock("B")
    dev.request_port_write("B", 0x100, 0x22)
    dev.request_port_read("A", 0x102)
    dev.request_port_write("B", 0x104, 0x33)
    state = dev.save_state()
    other = Intel8207(memory_size=256 * 1024)
    other.load_state(state)
    assert other.pending_ports == ("A", "B")
    assert other.selected_port == "B"
    assert other.locked_port == "B"
    assert other.priority_mode == "port_a"


def test_8207_documented_port_switching_and_lock_timing():
    dev = Intel8207(memory_size=256 * 1024)
    timing = dev.port_switching_timing(8_000_000)
    assert timing["clock_period_ns"] == 125.0
    assert timing["mux_from_clk_falling_max_ns"] == 45
    assert timing["psen_from_clk_falling_min_ns"] == 125.0
    assert timing["psen_from_clk_falling_max_ns"] == 160.0
    assert timing["psel_from_clk_falling_max_ns"] == 35
    assert timing["lock_to_clk_falling_setup_min_ns"] == 30
    assert timing["lock_to_clk_falling_hold_min_ns"] == 10
    assert timing["lock_from_rd_wr_delay_max_ns"] == 220.0
    assert timing["lock_to_rd_wr_hold_max_ns"] == 405.0


def test_8207_documented_psel_psen_port_switching_is_exclusive():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True)
    assert dev.psel is True
    assert dev.psen is False
    assert dev.enabled_port is None
    dev.request_port_read("B", 0x102)
    assert dev.psel is False
    assert dev.psen is True
    assert dev.enabled_port == "B"
    assert dev.port_switch_state["port_a_enabled"] is False
    assert dev.port_switch_state["port_b_enabled"] is True
    dev.clock()
    assert dev.psen is False
    assert dev.enabled_port is None
    assert dev.psel is False


def test_8207_psel_psen_state_round_trip():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True)
    dev.request_port_read("B", 0x102)
    state = dev.save_state()
    other = Intel8207(memory_size=256 * 1024)
    other.load_state(state)
    assert other.psel is False
    assert other.psen is True
    assert other.enabled_port == "B"
    assert other.port_switch_state["port_a_enabled"] is False
    assert other.port_switch_state["port_b_enabled"] is True


def test_8207_refresh_port_runs_when_no_selected_processor_request():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, refresh_interval=256)
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.refresh_count == 1
    assert dev.refresh_pending is False


def test_8207_selected_processor_request_defers_refresh_port():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, refresh_interval=256)
    dev.selected_port = "A"
    dev.request_port_read("A", 0x100)
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.refresh_pending
    assert dev.cycle is None
    dev.clock()
    assert dev.refresh_count == 1
    assert not dev.refresh_pending


def test_8207_refresh_preempts_opposite_port_after_selected_cycle():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, refresh_interval=256)
    dev.selected_port = "A"
    dev.request_port_read("A", 0x100)
    dev.request_port_read("B", 0x102)
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.selected_port == "A"
    assert dev.refresh_pending
    dev.clock()
    assert dev.refresh_count == 1
    assert dev.pending_port == "B"


def test_8207_refresh_does_not_mask_locked_processor_cycle_but_precedes_other_port():
    dev = Intel8207(memory_size=256 * 1024)
    dev.set_configuration(dual_port=True, refresh_interval=256)
    dev.selected_port = "A"
    dev.set_lock("A")
    dev.request_port_read("A", 0x100)
    dev.request_port_read("B", 0x102)
    dev.request_refresh(external=True)
    dev.clock()
    assert dev.selected_port == "A"
    dev.clock()
    assert dev.refresh_count == 1
    assert dev.pending_port == "B"
