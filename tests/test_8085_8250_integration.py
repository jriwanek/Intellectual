# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.machines.intel8085 import Intel8085Machine


def test_8085_machine_maps_8250_register_window():
    machine = Intel8085Machine.create(serial_8250_port=0x30, serial_8250_clock_hz=16_000)
    machine.io.write(0x33, 0x03)
    machine.io.write(0x30, 0x41)
    uart = machine.devices["serial8250"].uart
    assert uart.read(uart.LSR) & uart.LSR_TEMT == 0
    machine.tick(uart.character_time_cycles)
    assert uart.read(uart.LSR) & uart.LSR_TEMT


def test_8085_8250_receive_irq_requests_intr():
    machine = Intel8085Machine.create(serial_8250_port=0x30)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x31, uart.IER_RDA)
    uart.receive_byte(0x5A)
    machine.devices["serial8250"].tick(0)
    assert machine.cpu.intr_pending
    assert machine.cpu.interrupt_opcode == 0xFF


def test_8085_8250_configurable_interrupt_opcode():
    machine = Intel8085Machine.create(serial_8250_port=0x30, serial_8250_interrupt_opcode=0xCF)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x31, uart.IER_RDA)
    uart.receive_byte(0xA5)
    machine.devices["serial8250"].tick(0)
    assert machine.cpu.intr_pending
    assert machine.cpu.interrupt_opcode == 0xCF


def test_8085_8250_state_round_trip():
    machine = Intel8085Machine.create(serial_8250_port=0x30)
    assert machine.devices["serial8250"].uart is not None
    machine.io.write(0x33, 0x03)
    machine.io.write(0x30, 0x42)
    state = machine.save_state()
    restored = Intel8085Machine.create(serial_8250_port=0x30)
    restored.load_state(state)
    restored_uart = restored.devices["serial8250"].uart
    assert restored_uart.read(restored_uart.LSR) & restored_uart.LSR_TEMT == 0


def test_8085_8250_transmit_irq_requests_intr():
    machine = Intel8085Machine.create(serial_8250_port=0x30)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x31, uart.IER_THRE)
    machine.devices["serial8250"].tick(0)
    assert machine.cpu.intr_pending
    assert machine.cpu.interrupt_opcode == 0xFF


def test_8085_8250_receive_irq_is_masked_until_enabled():
    machine = Intel8085Machine.create(serial_8250_port=0x30)
    uart = machine.devices["serial8250"].uart
    uart.receive_byte(0x5A)
    machine.devices["serial8250"].tick(0)
    assert not machine.cpu.intr_pending
    machine.io.write(0x31, uart.IER_RDA)
    assert machine.cpu.intr_pending


def test_8085_8250_interrupt_is_accepted_through_intr():
    machine = Intel8085Machine.create(
        program=bytes((0xFB, 0x00)),
        serial_8250_port=0x30,
        serial_8250_interrupt_opcode=0xCF,
    )
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x31, uart.IER_RDA)
    uart.receive_byte(0xA5)
    machine.devices["serial8250"].tick(0)
    assert machine.cpu.intr_pending
    machine.step()
    assert machine.cpu.interrupt_enable_pending
    machine.step()
    assert machine.cpu.interrupt_enabled
    machine.step()
    assert machine.cpu.pc == 0x0008
    assert not machine.cpu.intr_pending


def test_8085_8250_state_round_trip_preserves_interrupt_configuration():
    machine = Intel8085Machine.create(
        serial_8250_port=0x40,
        serial_8250_interrupt_opcode=0xC7,
    )
    state = machine.save_state()
    restored = Intel8085Machine.create(
        serial_8250_port=0x40,
        serial_8250_interrupt_opcode=0xFF,
    )
    restored.load_state(state)
    adapter = restored.devices["serial8250"]
    assert adapter.base_port == 0x40
    assert adapter.interrupt_opcode == 0xC7
