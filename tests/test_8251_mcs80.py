# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.usart8251 import Intel8251A
from emulator.devices.usart8251_adapter import MCS80USART8251Adapter
from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine

MODE_8N1_X16 = 0x4E
COMMAND_RX_TX_ENABLE = 0x05


def test_8251_maps_to_two_8080_ports_and_routes_rx_interrupt():
    machine = Intel8080Machine.create(serial_8251_port=0x20, serial_8251_clock_hz=16_000)
    usart = machine.devices["serial8251"].usart
    machine.io.write(0x21, MODE_8N1_X16)
    machine.io.write(0x21, COMMAND_RX_TX_ENABLE)
    usart.receive_byte(ord("A"))
    assert machine.devices["serial8251"].interrupt_asserted
    machine.cpu.pc = 0x0100
    machine.cpu.sp = 0x2000
    machine.cpu.interrupt_enabled = True
    machine.cpu.request_interrupt(0xFF)
    machine.cpu.step()
    assert machine.cpu.pc == 0x0038
    assert machine.cpu.sp == 0x1FFE


def test_8251_can_route_tx_ready_to_8080_interrupt():
    machine = Intel8080Machine.create(
        serial_8251_port=0x20,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_TX,
    )
    usart = machine.devices["serial8251"].usart
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    assert machine.devices["serial8251"].interrupt_asserted


def test_8251_both_ready_sources_are_supported_on_8085_intr():
    machine = Intel8085Machine.create(
        serial_8251_port=0x30,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_BOTH,
    )
    usart = machine.devices["serial8251"].usart
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    assert machine.devices["serial8251"].interrupt_asserted
    usart.receive_byte(ord("B"))
    machine.cpu.interrupt_enabled = True
    machine.cpu.request_intr(0xFF)
    machine.cpu.pc = 0x0100
    machine.cpu.sp = 0x2000
    machine.cpu.step()
    assert machine.cpu.pc == 0x0038
    assert machine.cpu.sp == 0x1FFE


def test_8251_machine_state_round_trip_preserves_adapter_configuration():
    machine = Intel8085Machine.create(
        serial_8251_port=0x40,
        serial_8251_clock_hz=19_200,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_RX,
        serial_8251_interrupt_opcode=0xEF,
    )
    usart = machine.devices["serial8251"].usart
    usart.write(1, MODE_8N1_X16)
    usart.write(1, COMMAND_RX_TX_ENABLE)
    usart.receive_byte(0x5A)
    state = machine.save_state()

    restored = Intel8085Machine.create(
        serial_8251_port=0x40,
        serial_8251_clock_hz=19_200,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_RX,
        serial_8251_interrupt_opcode=0xEF,
    )
    restored.load_state(state)
    adapter = restored.devices["serial8251"]
    assert adapter.base_port == 0x40
    assert adapter.interrupt_source == MCS80USART8251Adapter.INTERRUPT_RX
    assert adapter.interrupt_opcode == 0xEF
    assert adapter.usart.read(1) & adapter.usart.RXRDY
    assert adapter.usart.read(0) == 0x5A


def test_8251_interrupt_source_none_disables_board_irq():
    adapter = MCS80USART8251Adapter(Intel8251A(), 0x10, interrupt_source="none")
    adapter.usart.write(1, MODE_8N1_X16)
    adapter.usart.write(1, COMMAND_RX_TX_ENABLE)
    adapter.usart.receive_byte(0x41)
    assert not adapter.interrupt_asserted
