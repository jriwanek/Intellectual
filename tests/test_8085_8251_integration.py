# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.usart8251 import Intel8251A
from emulator.devices.usart8251_adapter import MCS80USART8251Adapter
from emulator.machines.intel8085 import Intel8085Machine

MODE_8N1_X16 = 0x4E
COMMAND_RX_TX_ENABLE = 0x05


def _enable_8251(machine: Intel8085Machine, port: int) -> Intel8251A:
    usart = machine.devices["serial8251"].usart
    machine.io.write(port + 1, MODE_8N1_X16)
    machine.io.write(port + 1, COMMAND_RX_TX_ENABLE)
    return usart


def test_8085_8251_maps_data_and_control_ports():
    machine = Intel8085Machine.create(serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    usart.receive_byte(0x5A)
    assert machine.io.read(0x31) & usart.RXRDY
    assert machine.io.read(0x30) == 0x5A


def test_8085_8251_rx_ready_routes_to_intr():
    machine = Intel8085Machine.create(serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    usart.receive_byte(0x41)
    machine.devices["serial8251"].tick(0)
    assert machine.cpu.intr_pending
    assert machine.cpu.interrupt_opcode == 0xFF


def test_8085_8251_tx_ready_routes_to_intr():
    machine = Intel8085Machine.create(
        serial_8251_port=0x30,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_TX,
        serial_8251_interrupt_opcode=0xCF,
    )
    _enable_8251(machine, 0x30)
    assert machine.cpu.intr_pending
    assert machine.cpu.interrupt_opcode == 0xCF


def test_8085_8251_both_ready_sources_share_intr():
    machine = Intel8085Machine.create(
        serial_8251_port=0x30,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_BOTH,
    )
    usart = _enable_8251(machine, 0x30)
    assert machine.cpu.intr_pending
    machine.cpu.intr_pending = False
    machine.devices["serial8251"]._irq_asserted = False
    usart.receive_byte(0x42)
    machine.devices["serial8251"].tick(0)
    assert machine.cpu.intr_pending


def test_8085_8251_intr_is_accepted_as_rst7():
    machine = Intel8085Machine.create(serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    usart.receive_byte(0x43)
    machine.devices["serial8251"].tick(0)
    machine.cpu.pc = 0x1234
    machine.cpu.sp = 0x2000
    machine.cpu.interrupt_enabled = True
    machine.cpu.step()
    assert machine.cpu.pc == 0x0038
    assert machine.cpu.sp == 0x1FFE
    assert machine.cpu.bus.peek_program(0x1FFE) == 0x34
    assert machine.cpu.bus.peek_program(0x1FFF) == 0x12


def test_8085_8251_interrupt_input_rejects_unimplemented_routing():
    try:
        Intel8085Machine.create(serial_8251_port=0x30, serial_8251_interrupt_input="rst75")
    except ValueError as exc:
        assert "INTR" in str(exc)
    else:
        raise AssertionError("unsupported 8251 interrupt routing was accepted")
