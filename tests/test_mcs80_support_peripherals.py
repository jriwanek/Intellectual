# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.peripherals825x import Intel8237, Intel8254, Intel8255, Intel8257, Intel8259
from emulator.machines.historical_peripherals import (
    create_mcs80_8257_reference,
    create_mcs80_dma_reference,
    create_mcs80_peripheral_reference,
)


def test_8254_programming_and_readback():
    pit = Intel8254(clock_hz=1_193_182)
    pit.write(3, 0x36)
    pit.write(0, 0x00)
    pit.write(0, 0x10)
    assert pit.reload[0] == 0x1000
    pit.write(3, 0xC0)
    assert pit.read(0) == 0x00
    assert pit.read(0) == 0x10


def test_8255_mode_zero_and_bsr():
    ppi = Intel8255()
    ppi.write(3, 0x80)
    ppi.write(0, 0xA5)
    ppi.write(1, 0x5A)
    ppi.write(2, 0x3C)
    assert (ppi.read(0), ppi.read(1), ppi.read(2)) == (0xA5, 0x5A, 0x3C)
    ppi.write(3, 0x01)
    assert ppi.port_c & 1
    ppi.write(3, 0x00)
    assert not (ppi.port_c & 1)


def test_8259_initialization_and_vector():
    pic = Intel8259()
    pic.write(0, 0x11)
    pic.write(1, 0x20)
    pic.write(1, 0x00)
    pic.write(1, 0x01)
    pic.set_irq(3, True)
    assert pic.pending == 3
    assert pic.acknowledge() == 0xDF
    assert pic.isr & 0x08
    pic.write(0, 0x20)
    assert not (pic.isr & 0x08)


def test_8237_channel_programming_and_transfer_callback():
    dma = Intel8237()
    seen = []
    dma.add_transfer_observer(lambda channel, address: seen.append((channel, address)))
    dma.write(0x0C, 0)
    dma.write(0, 0x00)
    dma.write(0, 0x10)
    dma.write(1, 0x01)
    dma.write(1, 0x00)
    dma.write(0x0A, 0x00)
    dma.write(0x09, 0x04)
    dma.tick(1)
    assert seen == [(0, 0x1000)]


def test_8257_is_available_as_separate_controller_type():
    assert isinstance(Intel8257(), Intel8237)


def test_reference_machine_profiles():
    machine = create_mcs80_peripheral_reference()
    assert {"pit8254", "ppi8255", "pic8259"} <= set(machine.devices)
    dma = create_mcs80_dma_reference()
    assert "dma8237" in dma.devices
    dma2 = create_mcs80_8257_reference()
    assert "dma8257" in dma2.devices
