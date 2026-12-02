# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.keyboard8279 import Intel8279, Intel8279IOAdapter


def test_mode_and_clock_commands():
    dev = Intel8279()
    dev.write_command(0x0D)
    assert dev.display_mode == 1
    assert dev.keyboard_mode == 5
    dev.write_command(0x3A)
    assert dev.prescaler == 0x1A


def test_display_write_read_and_autoincrement():
    dev = Intel8279()
    dev.write_command(0x91)
    dev.write(0, 0x41)
    dev.write(0, 0x42)
    dev.write_command(0x71)
    assert dev.read(0) == 0x41
    assert dev.read(0) == 0x42


def test_clear_and_display_modes():
    dev = Intel8279()
    dev.write_command(0xC5)
    assert all(value == 0 for value in dev.display_ram)
    assert not dev.fifo
    dev.write_command(0x0F)
    assert len(dev.display_data()) == 16


def test_keyboard_fifo_and_irq():
    dev = Intel8279()
    seen = []
    dev.add_interrupt_observer(lambda: seen.append(True))
    assert dev.signal_key(3, 5, shift=True)
    assert dev.read_status() & 0x0F == 1
    assert dev.read(0) == 0x3D
    assert seen


def test_fifo_overrun_and_underrun():
    dev = Intel8279()
    dev.write_command(0x06)
    for value in range(8):
        dev.signal_strobe(value)
    dev.signal_strobe(8)
    assert dev.read_status() & Intel8279.STATUS_FIFO_OVERRUN
    dev.write_command(0xC5)
    assert dev.read(0) == 0
    assert dev.read_status() & Intel8279.STATUS_FIFO_UNDERRUN


def test_sensor_matrix():
    dev = Intel8279()
    dev.write_command(0x04)
    dev.update_sensor(2, 0xA5)
    assert dev.read_status() & Intel8279.STATUS_SENSOR_ERROR
    dev.write_command(0x52)
    assert dev.read(0) == 0xA5


def test_display_inhibit_and_blank_controls():
    dev = Intel8279()
    dev.write_command(0x80)
    dev.write(0, 0x12)
    dev.write_command(0xA8)
    dev.write_command(0x80)
    dev.write(0, 0x34)
    assert dev.display_ram[0] == 0x12


def test_state_round_trip_and_adapter():
    dev = Intel8279()
    dev.write_command(0x80)
    dev.write(0, 0x55)
    state = dev.save_state()
    restored = Intel8279()
    restored.load_state(state)
    assert restored.display_ram[0] == 0x55
    adapter = Intel8279IOAdapter(restored, 0x40)
    adapter.write(0x41, 0x80)
    adapter.write(0x40, 0x66)
    assert restored.display_ram[0] == 0x66


def test_8085_machine_attachment():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    machine = Intel8085Machine(
        memory=MemoryBus(0x10000), io=IOBus(), clock=Clock(1_000_000), bus=MCS80Bus()
    )
    keyboard = machine.attach_8279(base_port=0x90)
    machine.io.write(0x91, 0x06)
    machine.io.write(0x91, 0x80)
    machine.io.write(0x90, 0x5A)
    assert keyboard.display_ram[0] == 0x5A
