# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.devices.uart8250 import Intel8250
from emulator.devices.usart8251 import Intel8251A


def test_8250_peek_does_not_consume_received_byte_or_modem_status():
    uart = Intel8250()
    uart.receive_byte(0x01)
    uart.msr = 0x8F
    assert uart.peek(uart.RBR) == 0x01
    assert list(uart.rx) == [0x01]
    assert uart.peek(uart.MSR) == 0x8F
    assert uart.msr == 0x8F


def test_8251_peek_does_not_consume_received_byte():
    usart = Intel8251A()
    usart.mode = 0x4E
    usart._mode_written = True
    usart._rx_enabled = True
    usart.receive_byte(0x52)
    assert usart.peek(usart.DATA) == 0x52
    assert list(usart.rx) == [0x52]


def test_iobus_requires_explicit_non_consuming_peek_for_stateful_devices():
    class StatefulDevice:
        def read(self, port):
            return 0xA5

        def write(self, port, value):
            pass

        def reset(self):
            pass

        def save_state(self):
            return {}

        def load_state(self, state):
            pass

    bus = IOBus()
    bus.map(0x10, StatefulDevice())
    try:
        bus.peek(0x10)
    except AttributeError:
        pass
    else:
        raise AssertionError("peek must not silently call a stateful read")
