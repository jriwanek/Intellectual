# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8256, Intel8256IOAdapter


def test_register_reset_and_command_configuration():
    d = Intel8256()
    assert d.read(d.STATUS) == 0x30
    d.write(d.CR1, 0x00)
    d.write(d.CR2, 0x75)  # 9600 baud, 8-bit, no parity, internal clock selection.
    d.write(d.MODE, 0x00)
    d.write(d.PORT1_CONTROL, 0xA5)
    assert d.baud_rate == 9600
    assert d.data_bits == 8
    assert d.read(d.CR2) == 0x74


def test_uart_receive_and_transmit_interrupts():
    d = Intel8256(clock_hz=5_120_000)
    d.write(d.CR2, 0x75)
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    d.write(d.INTERRUPT_ENABLE, (1 << d.LEVEL_RECEIVE) | (1 << d.LEVEL_TRANSMIT))
    d.receive_byte(0x41)
    assert d.read(d.STATUS) & d.STATUS_RBF
    assert d.interrupt_level == d.LEVEL_RECEIVE
    assert d.read(d.RX_TX_BUFFER) == 0x41
    d.read(d.INTERRUPT_ADDRESS)
    d.write(d.RX_TX_BUFFER, 0x42)
    d.tick(d._character_cycles())
    assert d.interrupt_level == d.LEVEL_TRANSMIT


def test_uart_errors_are_reported_and_status_read_clears_them():
    d = Intel8256()
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    d.receive_byte(0x55, parity_error=True, framing_error=True)
    status = d.read(d.STATUS)
    assert status & d.STATUS_PE
    assert status & d.STATUS_FE
    assert not (d.peek(d.STATUS) & (d.STATUS_PE | d.STATUS_FE))


def test_parallel_port_directions_and_inputs():
    d = Intel8256()
    d.write(d.PORT1_CONTROL, 0x0F)
    d.write(d.PORT1, 0xA5)
    d.set_port1_inputs(0xF0)
    assert d.read(d.PORT1) == 0xF5
    d.write(d.MODE, d.P2_OUTPUT_INPUT)
    d.write(d.PORT2, 0x5A)
    d.set_port2_inputs(0xC3)
    assert d.read(d.PORT2) == 0x53


def test_port2_handshake():
    d = Intel8256()
    d.write(d.MODE, d.P2_HANDSHAKE_OUTPUT)
    d.write(d.PORT2, 0xA6)
    assert d._port2_obf
    d.acknowledge_port2()
    assert not d._port2_obf
    d.write(d.INTERRUPT_ENABLE, 1 << d.LEVEL_TIMER5)
    d.write(d.MODE, d.P2_HANDSHAKE_INPUT)
    d.strobe_port2(0x5C)
    assert d.read(d.PORT2) == 0x5C
    assert d.read(d.STATUS) & d.STATUS_INT


def test_timer_interrupt_and_self_disabling():
    d = Intel8256(clock_hz=1_024_000)
    d.write(d.CR1, d.CR1_FRQ)
    d.write(d.INTERRUPT_ENABLE, 1 << d.LEVEL_TIMER1)
    d.write(d.TIMER1, 1)
    d.tick(1024)
    assert d.interrupt_level == d.LEVEL_TIMER1
    assert not (d.interrupt_enable & (1 << d.LEVEL_TIMER1))


def test_event_counter_and_cascaded_timer_programming():
    d = Intel8256()
    d.write(d.MODE, d.MODE_CT2)
    d.write(d.INTERRUPT_ENABLE, 1 << d.LEVEL_TIMER2)
    d.write(d.TIMER2, 2)
    d.event_pulse(2)
    d.event_pulse(2)
    assert d.peek(d.TIMER2) == 0
    assert d.interrupt_level == d.LEVEL_TIMER2


def test_timer5_external_trigger_and_retrigger():
    d = Intel8256()
    d.write(d.MODE, d.MODE_TSC)
    d.write(d.TIMER5, 3)
    d.set_port1_inputs(0x20)
    d.set_port1_inputs(0x00)
    assert d.peek(d.TIMER5) == 3
    d.tick(d._timer_tick_cycles()) if hasattr(d, "_timer_tick_cycles") else None
    d.set_port1_inputs(0x20)
    d.set_port1_inputs(0x00)
    assert d.peek(d.TIMER5) == 3


def test_interrupt_enable_disable_and_address_acknowledge():
    d = Intel8256()
    d.external_interrupt()
    d.write(d.INTERRUPT_ENABLE, 1 << d.LEVEL_EXTERNAL)
    assert d.interrupt_address == 0x08
    assert d.read(d.INTERRUPT_ADDRESS) == 0x08
    assert not d.interrupt_pending
    d.write(d.INTERRUPT_ENABLE, 1 << d.LEVEL_EXTERNAL)
    d.external_interrupt()
    d.write(d.INTERRUPT_ADDRESS, 1 << d.LEVEL_EXTERNAL)
    assert not (d.interrupt_enable & (1 << d.LEVEL_EXTERNAL))


def test_state_round_trip_and_io_adapter():
    d = Intel8256()
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    d.receive_byte(0x33)
    d.write(d.PORT1, 0xCC)
    adapter = Intel8256IOAdapter(d, base_port=0x40)
    state = adapter.save_state()
    restored = Intel8256IOAdapter(Intel8256(), base_port=0)
    restored.load_state(state)
    assert restored.base_port == 0x40
    assert restored.peek(0x47) == 0x33
    assert restored.device.save_state() == d.save_state()


def test_8256_single_character_break_has_character_low_then_two_bit_mark():
    d = Intel8256(clock_hz=1_000_000)
    d.write(d.CR2, 0x05)  # 9600 baud
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    d.write(d.RX_TX_BUFFER, 0x55)
    d.write(d.CR3, d.CR3_SET | d.CR3_SBRK)
    d.tick(d._character_cycles())
    assert d._break_cycles == d._character_cycles()
    d.tick(d._character_cycles())
    assert d._break_high_cycles == d._bit_cycles() * 2
    assert d.cr3 & d.CR3_SBRK == 0
    d.tick(d._bit_cycles() * 2)
    assert d._break_mode is None


def test_8256_continuous_break_releases_for_one_bit_before_buffer():
    d = Intel8256(clock_hz=1_000_000)
    d.write(d.CR2, 0x05)
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE | d.CR3_TBRK)
    d.write(d.RX_TX_BUFFER, 0x33)
    d.tick(1)
    assert d._break_mode is None or d._break_mode == "continuous"
    d.write(d.CR3, d.CR3_TBRK)
    assert d._break_high_cycles == d._bit_cycles()
    d.tick(d._bit_cycles())
    d.tick(1)
    assert d._tx_shift == 0x33


def test_8256_external_1x_serial_clock_drives_transmitter_and_receiver():
    d = Intel8256()
    d.write(d.CR2, 0x00)  # separate external TxC/RxC, 1x baud clock
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    transmitted = []
    d.add_output_observer(transmitted.append)
    d.write(d.RX_TX_BUFFER, 0xA5)
    d.serial_tx_clock_edge()
    assert transmitted == [0xA5]

    frame = [0] + [(0x3C >> bit) & 1 for bit in range(8)] + [1]
    for bit in frame:
        d.serial_rx_clock_edge(bool(bit))
    assert d.read(d.RX_TX_BUFFER) == 0x3C


def test_8256_external_32x_clock_divides_serial_edges():
    d = Intel8256()
    d.write(d.CR2, 0x01)  # external 32x TxC/RxC
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    transmitted = []
    d.add_output_observer(transmitted.append)
    d.write(d.RX_TX_BUFFER, 0x5A)
    for _ in range(31):
        d.serial_tx_clock_edge()
    assert transmitted == []
    d.serial_tx_clock_edge()
    assert transmitted == [0x5A]

    frame = [0] + [(0x96 >> bit) & 1 for bit in range(8)] + [1]
    for bit in frame:
        for _ in range(32):
            d.serial_rx_clock_edge(bool(bit))
    assert d.read(d.RX_TX_BUFFER) == 0x96


def test_8256_external_serial_clock_state_round_trip():
    d = Intel8256()
    d.write(d.CR2, 0x02)  # external 64x clock
    d.write(d.CR3, d.CR3_SET | d.CR3_RXE)
    d.write(d.RX_TX_BUFFER, 0x11)
    for _ in range(7):
        d.serial_tx_clock_edge()
    for _ in range(9):
        d.serial_rx_clock_edge(True)
    state = d.save_state()
    restored = Intel8256()
    restored.load_state(state)
    assert restored.save_state() == state


def test_8256_ale_latches_address_and_chip_select_for_bus_cycles():
    d = Intel8256()
    d.apply_ale(d.CR2, True)
    d.bus_write(0x75)
    assert d.read(d.CR2) == 0x74
    assert d.bus_address == d.CR2
    assert d.bus_selected
    d.apply_ale(d.STATUS, True)
    assert d.bus_read() == d.peek(d.STATUS)


def test_8256_latched_chip_select_blocks_bus_access_until_next_ale():
    d = Intel8256()
    d.write(d.CR1, 0xA5)
    d.apply_ale(d.CR1, False)
    assert d.bus_read() == 0xFF
    d.bus_write(0x00)
    assert d.read(d.CR1) == 0xA5
    d.apply_ale(d.CR1, True)
    assert d.bus_read() == 0xA5


def test_8256_bus_latch_state_round_trip():
    d = Intel8256()
    d.apply_ale(d.PORT1, True)
    state = d.save_state()
    restored = Intel8256()
    restored.load_state(state)
    assert restored.bus_address == d.PORT1
    assert restored.bus_selected
    assert restored.save_state() == state
