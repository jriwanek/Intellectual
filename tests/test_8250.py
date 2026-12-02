# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.serial_endpoint import SerialLogEndpoint, VirtualSerialEndpoint
from emulator.devices.uart8250 import Intel8250


def test_8250_divisor_and_line_format():
    uart = Intel8250(clock_hz=1_843_200)
    uart.write(uart.LCR, uart.LCR_DLAB)
    uart.write(uart.DLL, 1)
    uart.write(uart.DLM, 0)
    uart.write(uart.LCR, 0x03)
    assert uart.divisor == 1
    assert uart.baud_rate == 115_200
    assert uart.character_bits == 8
    assert uart.stop_bits == 1.0


def test_8250_transmit_timing_and_status():
    uart = Intel8250(clock_hz=16_000)
    uart.write(uart.LCR, 0x03)
    uart.divisor = 1
    log = []
    uart.add_output_observer(log.append)
    uart.write(uart.THR, ord("A"))
    assert not (uart.read(uart.LSR) & uart.LSR_TEMT)
    uart.tick(uart.character_time_cycles - 1)
    assert log == []
    uart.tick(1)
    assert log == [ord("A")]
    assert uart.read(uart.LSR) & uart.LSR_TEMT


def test_8250_receive_and_interrupt_identification():
    uart = Intel8250()
    uart.write(uart.LCR, 0x03)
    uart.write(uart.IER, uart.IER_RDA)
    uart.receive_byte(ord("X"))
    assert uart.read(uart.IIR) == uart.IIR_RECEIVED_DATA
    assert uart.read(uart.LSR) & uart.LSR_DR
    assert uart.read(uart.RBR) == ord("X")
    assert uart.read(uart.IIR) == uart.IIR_NO_INTERRUPT


def test_8250_error_interrupt():
    uart = Intel8250()
    uart.write(uart.LCR, 0x03)
    uart.write(uart.IER, uart.IER_RLS)
    uart.receive_byte(ord("X"), parity_error=True)
    assert uart.read(uart.LSR) & uart.LSR_PE
    assert uart.read(uart.IIR) == uart.IIR_RECEIVER_LINE_STATUS


def test_8250_loopback():
    uart = Intel8250(clock_hz=16_000)
    uart.write(uart.LCR, 0x03)
    uart.write(uart.MCR, uart.MCR_LOOP)
    uart.write(uart.THR, 0x5A)
    uart.tick(uart.character_time_cycles)
    assert uart.read(uart.RBR) == 0x5A


def test_8250_endpoint_and_state_round_trip():
    uart = Intel8250()
    endpoint = VirtualSerialEndpoint()
    log = SerialLogEndpoint()
    uart.attach_endpoint(endpoint)
    uart.add_output_observer(log.send)
    uart.write(uart.THR, 0x41)
    state = uart.save_state()
    restored = Intel8250()
    restored.load_state(state)
    assert restored.read(uart.LSR) & uart.LSR_THRE
    assert restored.read(uart.LSR) & uart.LSR_TEMT == 0
    restored.tick(restored.character_time_cycles)
    assert bytes(log.log) == b""


def test_8250_revision_boundaries():
    from emulator.devices.uart8250 import (
        Intel8250,
        Intel8250A,
        Intel8250B,
        Intel16450,
        Intel16550,
        Intel16550A,
        Intel16550D,
    )

    assert Intel8250.REVISION == "8250"
    assert Intel8250().read(7) == 0
    assert Intel8250A().read(7) == 0
    uart_b = Intel8250B()
    uart_b.write(7, 0x5A)
    assert uart_b.read(7) == 0
    uart = Intel16450()
    uart.write(7, 0x5A)
    assert uart.read(7) == 0x5A
    assert Intel8250B.REVISION == "8250B"
    assert Intel16550.FIFO_RELIABLE is False
    assert Intel16550A.FIFO_RELIABLE is True
    assert Intel16550D.REVISION == "16550D"


def test_16550a_fifo_transmit():
    from emulator.devices.uart8250 import Intel16550A

    uart = Intel16550A(clock_hz=16_000)
    uart.write(uart.LCR, 0x03)
    uart.write(uart.FCR, 0x01)
    out = []
    uart.add_output_observer(out.append)
    uart.write(uart.THR, ord("A"))
    uart.write(uart.THR, ord("B"))
    uart.tick(uart.character_time_cycles)
    uart.tick(uart.character_time_cycles)
    assert out == [ord("A"), ord("B")]
    assert uart.read(uart.IIR) & 0xC0 == 0xC0


def test_16550a_fifo_receive_capacity():
    from emulator.devices.uart8250 import Intel16550A

    uart = Intel16550A()
    uart.write(uart.FCR, 0x01)
    for value in range(16):
        uart.receive_byte(value)
    uart.receive_byte(0xFF)
    assert uart.read(uart.LSR) & uart.LSR_OE
    assert uart.read(uart.RBR) == 0
    assert uart.read(uart.RBR) == 1


def test_16550a_fifo_keeps_temt_clear_while_transmitting():
    from emulator.devices.uart8250 import Intel16550A

    uart = Intel16550A(clock_hz=16_000)
    uart.write(uart.LCR, 0x03)
    uart.write(uart.FCR, 0x01)
    uart.write(uart.THR, 0x41)
    uart.write(uart.THR, 0x42)
    assert not (uart.read(uart.LSR) & uart.LSR_TEMT)
    uart.tick(uart.character_time_cycles)
    assert not (uart.read(uart.LSR) & uart.LSR_TEMT)


def test_uart_revision_metadata():
    from emulator.devices.uart8250 import (
        Intel8250,
        Intel8250A,
        Intel8250B,
        Intel16450,
        Intel16550,
        Intel16550A,
    )

    assert Intel8250.BUS_TIMING_GRADE == "8250"
    assert Intel8250B.BUS_TIMING_GRADE == "8250B"
    assert Intel8250A.INTR_LEVEL_SENSITIVE
    assert Intel16450.TEMT_REQUIRES_HOLDING_EMPTY
    assert Intel16550.BUS_TIMING_GRADE == "16550"
    assert Intel16550A.BUS_TIMING_GRADE == "16550A"


def test_cmos_uart_reset_requires_divisor_rewrite():
    from emulator.devices.uart8250 import Intel82C50A, IntelNS16C450

    for cls in (Intel82C50A, IntelNS16C450):
        uart = cls(clock_hz=1_843_200)
        uart.write(uart.LCR, uart.LCR_DLAB)
        uart.write(uart.DLL, 1)
        uart.write(uart.DLM, 0)
        assert uart.baud_rate == 115_200
        uart.reset()
        assert uart.baud_rate == 0
        uart.write(uart.LCR, uart.LCR_DLAB)
        uart.write(uart.DLL, 1)
        uart.write(uart.DLM, 0)
        assert uart.baud_rate == 115_200


def test_tl16c550b_and_c_revision_boundaries():
    from emulator.devices.uart8250 import TexasInstrumentsTL16C550B, TexasInstrumentsTL16C550C

    assert TexasInstrumentsTL16C550B.HAS_FIFO
    assert TexasInstrumentsTL16C550B.HAS_AUTO_FLOW is False
    assert TexasInstrumentsTL16C550C.HAS_AUTO_FLOW is True
    assert TexasInstrumentsTL16C550B.REVISION == "TL16C550B"
    assert TexasInstrumentsTL16C550C.REVISION == "TL16C550C"


def test_tl16c550c_auto_cts_blocks_transmit():
    from emulator.devices.uart8250 import TexasInstrumentsTL16C550C

    uart = TexasInstrumentsTL16C550C(clock_hz=16_000)
    uart.write(uart.LCR, 0x03)
    uart.write(uart.MCR, uart.MCR_AUTO_FLOW | uart.MCR_RTS)
    uart.msr &= ~uart.MSR_CTS
    uart.write(uart.FCR, 0x01)
    uart.write(uart.THR, 0x41)
    assert uart._tx_shift is None
    uart.msr |= uart.MSR_CTS
    uart.tick(0)
    assert uart._tx_shift == 0x41


def test_tl16c550c_auto_rts_follows_receive_trigger():
    from emulator.devices.uart8250 import TexasInstrumentsTL16C550C

    uart = TexasInstrumentsTL16C550C()
    uart.write(uart.FCR, 0x01 | 0xC0)
    uart.write(uart.MCR, uart.MCR_AUTO_FLOW | uart.MCR_RTS)
    for value in range(14):
        uart.receive_byte(value)
    assert not (uart.mcr & uart.MCR_RTS)
    assert uart.read(uart.RBR) == 0
    assert uart.mcr & uart.MCR_RTS
