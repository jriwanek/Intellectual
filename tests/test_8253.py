# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.pit8253 import Intel8253
from emulator.devices.usart8251 import Intel8251A


def test_8253_mode3_generates_square_wave_rising_edges():
    pit = Intel8253(clock_hz=1_000_000)
    rising = []
    pit.add_rising_edge_observer(0, lambda: rising.append(1))
    pit.write(3, 0x36)  # counter 0, lobyte/hibyte, mode 3, binary
    pit.write(0, 10)
    pit.write(0, 0)
    assert pit.output[0] is True
    pit.tick(10)
    assert len(rising) == 1
    pit.tick(10)
    assert len(rising) == 2


def test_8253_110_baud_clock_configuration():
    pit = Intel8253(clock_hz=1_116_800)
    pit.write(3, 0x36)
    pit.write(0, 0xBA)
    pit.write(0, 0x02)  # 698
    assert pit.reload[0] == 698
    assert pit.clock_hz / pit.reload[0] == 1600


def test_8251_can_consume_external_8253_clock_edges():
    pit = Intel8253(clock_hz=1_116_800)
    usart = Intel8251A(clock_hz=1600)
    output = []
    usart.add_output_observer(output.append)
    usart.write(1, 0x4E)  # 8N1, x16
    usart.write(1, 0x05)
    pit.write(3, 0x36)
    pit.write(0, 0xBA)
    pit.write(0, 0x02)
    pit.add_rising_edge_observer(0, usart.clock_edge)
    usart.write(0, 0x41)
    pit.tick(698 * 10 * 16)
    assert output == [0x41]


def test_intellec_110_baud_divider_reference_value():
    pit = Intel8253(clock_hz=1_228_800)
    pit.write(3, 0x36)
    pit.write(0, 0xBA)
    pit.write(0, 0x02)
    output_hz = pit.clock_hz / pit.reload[0]
    assert abs(output_hz - 1760) < 1
    assert abs(output_hz / 16 - 110) < 0.1
