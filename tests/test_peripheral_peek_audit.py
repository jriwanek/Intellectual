# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8212 import Intel8212
from emulator.devices.io8212_adapter import Intel8212PortAdapter
from emulator.devices.mcs8 import MCS8USARTAdapter
from emulator.devices.peripherals825x import (
    Intel8237,
    Intel8237Adapter,
    Intel8254,
    Intel8255,
    Intel8255Adapter,
    Intel8259,
    Intel8259Adapter,
)
from emulator.devices.usart8251 import Intel8251A


def test_8254_peek_does_not_consume_readback_status_or_latched_count():
    pit = Intel8254()
    pit.write(pit.CONTROL, 0x00)
    pit.tick(7)
    before = pit.save_state()
    assert pit.peek(0) == 0
    assert pit.save_state() == before


def test_8255_peek_matches_read_without_state_change():
    ppi = Intel8255()
    ppi.set_inputs(a=0x12, b=0x34, c=0x56)
    before = ppi.save_state()
    assert ppi.peek(0) == ppi.read(0)
    assert ppi.peek(1) == ppi.read(1)
    assert ppi.peek(2) == ppi.read(2)
    assert ppi.peek(3) == ppi.read(3)
    assert ppi.save_state() == before


def test_8255_adapter_provides_non_consuming_peek():
    ppi = Intel8255()
    ppi.set_inputs(a=0xA6)
    adapter = Intel8255Adapter(ppi, 0x20)
    before = ppi.save_state()
    assert adapter.peek(0x20) == 0xA6
    assert ppi.save_state() == before


def test_8259_adapter_provides_non_consuming_peek():
    pic = Intel8259()
    pic.set_irq(3, True)
    adapter = Intel8259Adapter(pic, 0x20)
    before = pic.save_state()
    assert adapter.peek(0x20) == pic.irr
    assert pic.save_state() == before


def test_8237_peek_does_not_toggle_flip_flop_or_clear_status():
    dma = Intel8237()
    dma.channels[0].address = 0x1234
    dma.channels[0].count = 0x5678
    dma.status = 0x09
    dma.flip_flop = False
    before = dma.save_state()
    assert dma.peek(0) == 0x34
    assert dma.save_state() == before
    dma.flip_flop = True
    before = dma.save_state()
    assert dma.peek(0) == 0x12
    assert dma.save_state() == before
    assert dma.peek(8) == 0x09
    assert dma.save_state() == before


def test_8237_adapter_provides_non_consuming_peek():
    dma = Intel8237()
    dma.channels[1].count = 0xBEEF
    dma.flip_flop = True
    adapter = Intel8237Adapter(dma, 0x00)
    before = dma.save_state()
    assert adapter.peek(3) == 0xBE
    assert dma.save_state() == before


def test_8212_adapter_peek_does_not_change_port_state():
    port = Intel8212()
    port.set_mode(False)
    port.set_device_select(False, True)
    port.write_data(0xC7)
    adapter = Intel8212PortAdapter(port, output=False)
    before = port.save_state()
    assert adapter.peek(0) == adapter.read(0)
    assert port.save_state() == before


def test_mcs8_usart_adapter_forwards_non_consuming_peek():
    usart = Intel8251A()
    usart.write(usart.STATUS_CONTROL, 0x4E)
    usart.write(usart.STATUS_CONTROL, usart.CMD_RXEN)
    usart.receive_byte(0x5D)
    adapter = MCS8USARTAdapter(usart, 0)
    before = usart.save_state()
    assert adapter.peek(0) == 0x5D
    assert usart.save_state() == before
