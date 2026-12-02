# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8155 import (
    Intel8155,
    Intel8155H,
    Intel8155IOAdapter,
    Intel8155MemoryAdapter,
)


def test_8155_has_256_bytes_of_internal_ram():
    dev = Intel8155()
    dev.write_memory(0xFF, 0xA5)
    assert dev.read_memory(0xFF) == 0xA5
    assert dev.peek_memory(0xFF) == 0xA5


def test_8155_port_direction_and_inputs():
    dev = Intel8155()
    dev.write_io(0, 0x12)  # A input, B output, C input, A interrupt enable
    dev.set_inputs(a=0x5A, b=0xA5, c=0x2D)
    assert dev.read_io(1) == 0x5A
    dev.write_io(2, 0xC3)
    assert dev.read_io(2) == 0xC3
    assert dev.read_io(3) == 0x2D


def test_8155_command_status_timer_bit_is_latched_and_read_clears_it():
    dev = Intel8155()
    dev.write_io(4, 3)
    dev.write_io(5, 0x40)  # mode 1, count 3
    dev.write_io(0, 0xC0)  # start
    dev.tick(3)
    assert dev.peek_io(0) & 0x40
    assert dev.read_io(0) & 0x40
    assert not (dev.peek_io(0) & 0x40)


def test_8155_timer_mode_1_reloads():
    dev = Intel8155()
    dev.write_io(4, 2)
    dev.write_io(5, 0x40)  # mode 1, count 2
    dev.write_io(0, 0xC0)
    dev.tick(2)
    assert dev.timer_running
    assert dev.timer_count == 2


def test_8155_timer_mode_2_stops_after_terminal_count():
    dev = Intel8155()
    dev.write_io(4, 2)
    dev.write_io(5, 0x80)  # mode 2, count 2
    dev.write_io(0, 0xC0)
    dev.tick(2)
    assert not dev.timer_running
    assert dev.timer_status
    assert not dev.timer_output


def test_8155_timer_mode_3_repetitive_pulses():
    dev = Intel8155()
    dev.write_io(4, 3)
    dev.write_io(5, 0xC0)  # mode 3, count 3
    dev.write_io(0, 0xC0)
    initial = dev.timer_output
    dev.tick(3)
    assert dev.timer_running
    assert dev.timer_output != initial


def test_8155_non_consuming_peek_does_not_clear_timer_status():
    dev = Intel8155()
    dev.write_io(4, 1)
    dev.write_io(5, 0x80)
    dev.write_io(0, 0xC0)
    dev.tick(1)
    assert dev.peek_io(0) & 0x40
    assert dev.peek_io(0) & 0x40
    assert dev.read_io(0) & 0x40
    assert not (dev.peek_io(0) & 0x40)


def test_8155_adapters_share_device_state():
    dev = Intel8155()
    io = Intel8155IOAdapter(dev, 0xE8)
    mem = Intel8155MemoryAdapter(dev)
    io.write(0xE8, 0x02)  # A input, B output, C input
    io.write(0xEA, 0x66)
    mem.write(0x20, 0x77)
    assert io.read(0xEA) == 0x66
    assert mem.read(0x20) == 0x77


def test_8155_state_round_trip():
    dev = Intel8155()
    dev.write_memory(0x10, 0x55)
    dev.set_inputs(a=0x12, b=0x34, c=0x15)
    dev.write_io(0, 0x02)
    dev.write_io(4, 0x34)
    dev.write_io(5, 0x41)
    dev.write_io(0, 0xC2)
    dev.tick(5)
    state = dev.save_state()
    restored = Intel8155()
    restored.load_state(state)
    assert restored.save_state() == state


def test_8085_machine_can_attach_8155_memory_and_io():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    memory = MemoryBus(16)
    io = IOBus(8)
    bus = MCS80Bus()
    machine = Intel8085Machine(memory=memory, io=io, clock=Clock(3_072_000), bus=bus)
    dev = machine.attach_8155(base_port=0xE8, ram_base=0x0200)
    io.write(0xE8, 0x02)
    io.write(0xEA, 0xA5)
    assert io.read(0xEA) == 0xA5
    memory.write(0x0200, 0x5A)
    assert memory.read(0x0200) == 0x5A
    assert dev.read_memory(0) == 0x5A


def test_8155h_shares_logical_device_behavior():
    dev = Intel8155H()
    dev.write_memory(0x12, 0xA7)
    assert dev.read_memory(0x12) == 0xA7
    assert dev.RAM_SIZE == 0x100


def test_8155_port_a_strobed_input_sets_buffer_full_and_interrupt():
    dev = Intel8155()
    dev.write_io(dev.COMMAND, 0x18)  # PA input, ALT3, INTE-A
    dev.strobe_input("A", 0x5A)
    assert dev.peek_io(dev.COMMAND) & 0x07 == 0x03
    assert dev.read_io(dev.PORT_A) == 0x5A
    assert dev.peek_io(dev.COMMAND) & 0x03 == 0


def test_8155_port_a_strobed_output_acknowledges_buffer():
    dev = Intel8155()
    dev.write_io(dev.COMMAND, 0x19)  # PA output, ALT3, INTE-A
    dev.write_io(dev.PORT_A, 0xA5)
    assert dev.peek_io(dev.COMMAND) & 0x03 == 0x03
    dev.acknowledge_output("A")
    assert dev.peek_io(dev.COMMAND) & 0x03 == 0


def test_8155_alt4_exposes_port_b_handshake_state():
    dev = Intel8155()
    dev.write_io(dev.COMMAND, 0x3E)  # PA input, PB output, ALT4, both INTE
    dev.strobe_input("A", 0x11)
    dev.write_io(dev.PORT_B, 0x22)
    status = dev.peek_io(dev.COMMAND)
    assert status & 0x03 == 0x03
    assert status & 0x18 == 0x18
    dev.acknowledge_output("B")
    assert dev.peek_io(dev.COMMAND) & 0x18 == 0
