# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8274, Intel8274IOAdapter


def init_async(d, channel=0):
    base = channel * 2
    d.write(base + 1, 0x04)  # WR4
    d.write(base + 1, 0x44)  # x16, 1 stop, no parity
    d.write(base + 1, 0x03)  # WR3
    d.write(base + 1, 0xC1)  # Rx 8, Rx enable
    d.write(base + 1, 0x05)  # WR5
    d.write(base + 1, 0x68)  # Tx 8, Tx enable


def test_four_cpu_addresses_and_channel_register_pointer():
    d = Intel8274()
    d.write(1, 0x02)
    d.write(1, 0x5A)
    d.write(3, 0x02)
    d.write(3, 0xA5)
    assert d.channels[0].wr[2] == 0x5A
    assert d.channels[1].wr[2] == 0xA5


def test_async_receive_and_status():
    d = Intel8274()
    init_async(d)
    d.receive_byte(0, 0x41)
    d.write(1, 0x00)
    assert d.peek(1) & 0x01
    assert d.read(0) == 0x41
    assert not (d.peek(1) & 0x01)


def test_async_transmit_observer():
    d = Intel8274(clock_hz=1_000_000)
    init_async(d)
    sent = []
    d.channels[0].add_tx_observer(sent.append)
    d.write(0, 0x42)
    d.tick(d.channels[0].character_time_cycles)
    assert sent == [0x42]
    d.write(1, 0x00)
    assert d.peek(1) & 0x04


def test_parity_and_overrun_status():
    d = Intel8274()
    init_async(d)
    d.receive_byte(0, 0x11, parity_error=True)
    d.receive_byte(0, 0x22)
    d.write(1, 0x01)
    assert d.peek(1) & 0x10
    assert d.channels[0].status1 & 0x20


def test_synchronous_register_setup_and_sync_characters():
    d = Intel8274()
    d.write_command(0, 4, 0x00)
    d.write_command(0, 6, 0x16)
    d.write_command(0, 7, 0x32)
    assert d.channels[0].sync1 == 0x16
    assert d.channels[0].sync2 == 0x32


def test_control_commands_clear_error_and_receive_buffer():
    d = Intel8274()
    init_async(d)
    d.receive_byte(0, 0x11, parity_error=True)
    d.write_command(0, 0, 0x28)
    assert not (d.channels[0].status1 & (0x10 | 0x20 | 0x40))


def test_interrupt_vector_and_state_round_trip():
    d = Intel8274()
    d.write_command(0, 2, 0xD8)
    assert d.interrupt_vector == 0xD8
    d.write_command(0, 3, 0xC1)
    d.receive_byte(0, 0x55)
    state = d.save_state()
    restored = Intel8274()
    adapter = Intel8274IOAdapter(restored, base_port=0x60)
    adapter.load_state({"base_port": 0x60, "device": state})
    assert adapter.peek(0x60) == 0x55
    assert restored.interrupt_vector == 0xD8


def test_dma_mode_and_requests_follow_wr2():
    d = Intel8274()
    init_async(d)
    d.write_command(0, 2, 0x01)
    assert d.dma_mode == ("dma", "interrupt")
    assert not d.rx_dma_request[0]
    d.receive_byte(0, 0x33)
    assert d.rx_dma_request[0]
    assert d.tx_dma_request[0]


def test_8274_interrupt_acknowledge_and_eoi():
    d = Intel8274()
    init_async(d)
    d.write_command(0, 2, 0xD8)
    d.receive_byte(0, 0x41)
    assert d.interrupt_acknowledge(ipi=True, cpu_mode=85, acknowledge=1) == 0xDD
    assert d.interrupt_acknowledge(ipi=True, cpu_mode=85, acknowledge=2) == 0xD8
    assert d.interrupt_acknowledge(ipi=True, cpu_mode=85, acknowledge=3) == 0
    assert d.in_service == [True, False]
    d.end_of_interrupt()
    assert d.in_service == [False, False]


def test_8274_ac_timing_metadata_matches_documented_bus_limits():
    d = Intel8274()
    timing = d.timing_ns
    assert timing["rd_pulse_min"] == 250
    assert timing["wr_pulse_min"] == 250
    assert timing["data_setup_to_wr_min"] == 150
    assert timing["control_recovery_max"] == 300
    assert timing["data_float_max"] == 120


def test_8274_serial_timing_metadata_matches_documented_clock_boundary():
    d = Intel8274()
    timing = d.timing_ns
    assert timing["clock_period_min"] == 250
    assert timing["clock_period_max"] == 4000
    assert timing["data_clock_low_min"] == 180
    assert timing["data_clock_high_min"] == 180
    assert timing["txc_to_txd_max"] == 300
    assert timing["rxd_hold_after_rxc_max"] == 140
    assert timing["txc_to_int_cycles"] == (4, 6)
    assert timing["rxc_to_int_cycles"] == (7, 10)
