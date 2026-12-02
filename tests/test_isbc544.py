# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.machines.isbc544 import IntelISBC544Machine


def test_isbc544_standard_io_decode_and_ack_paths():
    machine = IntelISBC544Machine.create()

    machine._update_io_control(0xE6)
    assert machine.io_control.selected_device == "pic"
    assert machine.io_control.selected_output == 5
    assert machine.on_board_io
    assert machine.io_ack
    assert machine.io_bus_allow
    assert machine.onbd and machine.ioack and machine.ioba

    machine._update_io_control(0xF0)
    assert machine.io_control.selected_device is None
    assert not machine.on_board_io
    assert not machine.io_ack


def test_isbc544_standard_device_population_and_addresses():
    machine = IntelISBC544Machine.create()

    assert len(machine.usarts) == 4
    assert len(machine.pits) == 2
    assert machine.PIC_BASE in [entry.port for entry in machine.io.ports]
    assert machine.PPI_BASE in [entry.port for entry in machine.io.ports]
    for base in machine.USART_PORTS:
        assert base in [entry.port for entry in machine.io.ports]
        assert base + 1 in [entry.port for entry in machine.io.ports]


def test_isbc544_master_mode_latch():
    machine = IntelISBC544Machine.create()
    assert not machine.master_mode
    machine.io_write(0xE4, 0)
    assert machine.master_mode
    machine.io_write(0xE5, 0)
    assert not machine.master_mode


def test_isbc544_routes_eight_serial_interrupt_sources_to_8259():
    machine = IntelISBC544Machine.create()
    calls = []

    class FakePIC:
        def set_irq(self, line, asserted):
            calls.append((line, asserted))

    machine.pic = FakePIC()
    for index, adapter in enumerate(machine.usart_adapters):
        adapter._irq_asserted = False
        adapter._rx_irq_asserted = False
        adapter._tx_irq_asserted = False
        machine._set_serial_irq(index, adapter.INTERRUPT_RX, True)
        machine._set_serial_irq(index, adapter.INTERRUPT_TX, True)
    assert calls == [
        (0, True),
        (1, True),
        (2, True),
        (3, True),
        (4, True),
        (5, True),
        (6, True),
        (7, True),
    ]


def test_isbc544_serial_interrupt_lines_are_stable_metadata():
    machine = IntelISBC544Machine.create()
    assert machine.serial_irq_lines == ((0, 1), (2, 3), (4, 5), (6, 7))


def test_isbc544_timer_sources_route_to_rst75():
    machine = IntelISBC544Machine.create()
    machine.cpu.rst75_pending = False
    machine._pit_timer_interrupt()
    assert machine.cpu.rst75_pending
    machine.cpu.rst75_pending = False
    machine._8155_timer_interrupt(True)
    assert machine.cpu.rst75_pending
