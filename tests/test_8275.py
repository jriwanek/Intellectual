# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.devices.crt8275 import Intel8275, Intel8275IOAdapter
from emulator.devices.mcs80 import MCS80Bus
from emulator.machines.intel8085 import Intel8085Machine


def test_command_interface_and_status_flags():
    crt = Intel8275()
    crt.write_command(Intel8275.CMD_ENABLE_INTERRUPT)
    assert crt.interrupt_enabled
    assert crt.read_status() & Intel8275.STATUS_INTERRUPT_ENABLE
    crt.write_command(Intel8275.CMD_STOP_DISPLAY)
    assert not crt.display_enabled


def test_reset_accepts_four_screen_parameters():
    crt = Intel8275()
    crt.write_command(Intel8275.CMD_RESET)
    for value in (0x50, 0x40, 0x14, 0x12):
        crt.write_parameter(value)
    assert crt.screen_parameters == [0x50, 0x40, 0x14, 0x12]
    assert not crt.display_enabled
    assert crt.line_count == 4
    assert crt.burst_count_code == 1
    assert crt.burst_space_code == 2


def test_cursor_and_light_pen():
    crt = Intel8275()
    crt.write_command(Intel8275.CMD_LOAD_CURSOR)
    crt.write_parameter(17)
    crt.write_parameter(4)
    assert (crt.cursor_x, crt.cursor_y) == (17, 4)
    crt.signal_light_pen(22, 7)
    assert crt.read_status() & Intel8275.STATUS_LIGHT_PEN
    crt.write_command(Intel8275.CMD_READ_LIGHT_PEN)
    assert crt.read_parameter() == 22
    assert crt.read_parameter() == 7


def test_display_and_row_buffers():
    crt = Intel8275()
    crt.load_row(0, b"HELLO")
    crt.load_row(1, b"WORLD")
    crt.write_command(Intel8275.CMD_START_DISPLAY | 0x01)
    assert crt.display_enabled
    assert crt.display_row(0) == b"HELLO"
    assert crt.display_row(1) == b"WORLD"
    crt.write_command(Intel8275.CMD_STOP_DISPLAY)
    assert not crt.display_enabled


def test_vertical_retrace_interrupt():
    crt = Intel8275()
    interrupts = []
    crt.add_interrupt_observer(lambda: interrupts.append(True))
    crt.write_command(Intel8275.CMD_ENABLE_INTERRUPT)
    crt.signal_vertical_retrace()
    assert interrupts == [True]
    assert crt.peek(1) & Intel8275.STATUS_INTERRUPT_REQUEST
    assert crt.read_status() & Intel8275.STATUS_INTERRUPT_REQUEST
    assert not crt.interrupt_request


def test_improper_command_and_state_round_trip():
    crt = Intel8275()
    crt.write_command(Intel8275.CMD_RESET)
    crt.write_parameter(1)
    crt.write_command(Intel8275.CMD_START_DISPLAY)
    assert crt.read_status() & Intel8275.STATUS_IMPROPER_COMMAND
    crt.signal_light_pen(3, 9)
    crt.load_row(0, b"ABC")
    state = crt.save_state()
    restored = Intel8275()
    restored.load_state(state)
    assert restored.save_state() == state


def test_io_adapter():
    crt = Intel8275()
    adapter = Intel8275IOAdapter(crt, 0x80)
    adapter.write(0x81, Intel8275.CMD_ENABLE_INTERRUPT)
    assert adapter.read(0x81) & Intel8275.STATUS_INTERRUPT_ENABLE
    adapter.write(0x81, Intel8275.CMD_LOAD_CURSOR)
    adapter.write(0x80, 5)
    adapter.write(0x80, 6)
    assert (crt.cursor_x, crt.cursor_y) == (5, 6)


def test_8085_machine_attachment():
    machine = Intel8085Machine(
        memory=MemoryBus(0x10000), io=IOBus(), clock=Clock(1_000_000), bus=MCS80Bus()
    )
    crt = machine.attach_8275(base_port=0x90)
    assert machine.io.read(0x91) == 0
    machine.io.write(0x91, Intel8275.CMD_ENABLE_INTERRUPT)
    assert crt.interrupt_enabled
