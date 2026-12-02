# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.devices.serial_endpoint import SerialLogEndpoint, VirtualSerialEndpoint
from emulator.devices.usart8251 import Intel8251A

MODE_8N1_X16 = 0x4E
COMMAND_RX_TX_ENABLE = 0x05


def test_8251_mode_word_and_status_defaults():
    usart = Intel8251A(clock_hz=16_000)
    usart.write(1, MODE_8N1_X16)
    assert usart.asynchronous
    assert usart.baud_factor == 16
    assert usart.character_bits == 8
    assert usart.parity_enabled is False
    assert usart.stop_bits == 1.0
    assert usart.baud_rate == 1000
    assert usart.read(1) == usart.TXEMPTY


def test_8251_command_enables_rx_tx_and_modem_outputs():
    usart = Intel8251A()
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE | usart.CMD_DTR | usart.CMD_RTS)
    assert usart.read(1) & usart.TXRDY
    assert usart.dtr is False
    assert usart.rts is False


def test_8251_transmits_after_character_time():
    usart = Intel8251A(clock_hz=16_000)
    log = []
    usart.add_output_observer(log.append)
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    usart.write(0, ord("A"))
    assert log == []
    assert usart.read(1) & usart.TXRDY
    usart.tick(usart.character_time_cycles - 1)
    assert log == []
    usart.tick(1)
    assert log == [ord("A")]
    assert usart.read(1) & usart.TXEMPTY


def test_8251_receive_and_error_flags():
    usart = Intel8251A()
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    usart.receive_byte(ord("X"), parity_error=True)
    assert usart.read(1) & usart.RXRDY
    assert usart.read(1) & usart.PE
    assert usart.read(0) == ord("X")
    assert not (usart.read(1) & usart.RXRDY)
    usart.write(1, COMMAND_RX_TX_ENABLE | usart.CMD_ER)
    assert not (usart.read(1) & (usart.PE | usart.OE | usart.FE))


def test_8251_internal_reset_returns_to_mode_cycle():
    usart = Intel8251A()
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE | usart.CMD_IR)
    assert usart.mode == 0
    assert usart.read(1) == usart.TXEMPTY
    with pytest.raises(ValueError):
        usart.write(1, 0)


def test_8251_virtual_endpoint_loopback():
    a = Intel8251A(clock_hz=16_000)
    b = Intel8251A(clock_hz=16_000)
    wire_ab = VirtualSerialEndpoint()
    wire_ba = VirtualSerialEndpoint()
    a.attach_endpoint(wire_ab)
    b.attach_endpoint(wire_ba)
    wire_ab.connect(wire_ba)
    wire_ba.connect(wire_ab)
    for usart in (a, b):
        usart.write(1, MODE_8N1_X16)
        usart.write(1, COMMAND_RX_TX_ENABLE)
    a.write(0, ord("Z"))
    a.tick(a.character_time_cycles)
    b.tick(1)
    assert b.read(0) == ord("Z")


def test_serial_log_endpoint():
    endpoint = SerialLogEndpoint()
    endpoint.send(0x41)
    endpoint.send(0x42)
    assert bytes(endpoint.log) == b"AB"


def test_8251_attaches_to_8008_machine_as_configurable_two_port_window():
    from emulator.machines.intel8008 import Intel8008Machine

    machine = Intel8008Machine.create(serial_8251_port=6, serial_8251_clock_hz=16_000)
    usart = machine.devices["serial8251"].usart
    assert usart.clock_hz == 16_000

    machine.mcs8_bus.write_port(7, MODE_8N1_X16)
    machine.mcs8_bus.write_port(7, COMMAND_RX_TX_ENABLE)
    assert machine.mcs8_bus.read_port(7) & usart.TXRDY


def test_8251_machine_state_round_trip_preserves_serial_device():
    from emulator.machines.intel8008 import Intel8008Machine

    machine = Intel8008Machine.create(serial_8251_port=10, serial_8251_clock_hz=16_000)
    usart = machine.devices["serial8251"].usart
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    usart.write(0, 0x41)

    state = machine.save_state()
    restored = Intel8008Machine.create(serial_8251_port=10, serial_8251_clock_hz=16_000)
    restored.load_state(state)
    restored_usart = restored.devices["serial8251"].usart
    assert restored_usart.mode == MODE_8N1_X16
    assert restored_usart.command == COMMAND_RX_TX_ENABLE
    assert restored_usart.read(1) & restored_usart.TXRDY
