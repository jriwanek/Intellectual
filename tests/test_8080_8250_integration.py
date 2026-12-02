# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.machines.intel8080 import Intel8080Machine


def test_8080_machine_maps_8250_register_window():
    machine = Intel8080Machine.create(serial_8250_port=0x20, serial_8250_clock_hz=16_000)
    machine.io.write(0x23, 0x03)
    machine.io.write(0x20, 0x41)
    uart = machine.devices["serial8250"].uart
    assert uart.read(uart.LSR) & uart.LSR_TEMT == 0
    machine.tick(uart.character_time_cycles)
    assert uart.read(uart.LSR) & uart.LSR_TEMT


def test_8080_8250_receive_irq_requests_rst7():
    machine = Intel8080Machine.create(serial_8250_port=0x20)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x21, uart.IER_RDA)
    uart.receive_byte(0x5A)
    machine.devices["serial8250"].tick(0)
    assert machine.cpu.interrupt_pending
    assert machine.cpu.interrupt_opcode == 0xFF


def test_8080_8250_irq_is_raised_on_bus_access_after_enable():
    machine = Intel8080Machine.create(serial_8250_port=0x20)
    uart = machine.devices["serial8250"].uart
    uart.receive_byte(0xA5)
    machine.io.write(0x21, uart.IER_RDA)
    assert machine.cpu.interrupt_pending
    assert machine.cpu.interrupt_opcode == 0xFF


def test_8080_8250_state_round_trip():
    machine = Intel8080Machine.create(serial_8250_port=0x20)
    assert machine.devices["serial8250"].uart is not None
    machine.io.write(0x23, 0x03)
    machine.io.write(0x20, 0x42)
    state = machine.save_state()
    restored = Intel8080Machine.create(serial_8250_port=0x20)
    restored.load_state(state)
    restored_uart = restored.devices["serial8250"].uart
    assert restored_uart.read(restored_uart.LSR) & restored_uart.LSR_TEMT == 0
