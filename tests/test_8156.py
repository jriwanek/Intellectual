# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8155 import (
    Intel8156,
    Intel8156H,
    Intel8156IOAdapter,
    Intel8156MemoryAdapter,
)


def test_8156_matches_8155_logical_ram_and_io_behavior():
    dev = Intel8156()
    dev.write_memory(0xFF, 0xA5)
    assert dev.read_memory(0xFF) == 0xA5
    dev.write_io(0x00, 0x02)
    dev.set_inputs(a=0x5A, b=0xA5, c=0x2D)
    assert dev.read_io(0x01) == 0x5A
    dev.write_io(0x02, 0x66)
    assert dev.read_io(0x02) == 0x66


def test_8156_chip_enable_is_active_high():
    dev = Intel8156()
    dev.write_memory(0x10, 0x55)
    dev.write_io(0x00, 0x02)
    dev.write_io(0x02, 0xAA)
    dev.set_chip_enable(False)
    assert not dev.chip_enabled
    assert dev.read_memory(0x10) == 0xFF
    assert dev.peek_memory(0x10) == 0xFF
    assert dev.read_io(0x02) == 0xFF
    assert dev.peek_io(0x02) == 0xFF
    dev.write_memory(0x10, 0x33)
    dev.write_io(0x02, 0x44)
    dev.set_chip_enable(True)
    assert dev.read_memory(0x10) == 0x55
    assert dev.read_io(0x02) == 0xAA


def test_8156_disabled_reads_do_not_consume_timer_status():
    dev = Intel8156()
    dev.write_io(0x04, 1)
    dev.write_io(0x05, 0x80)
    dev.write_io(0x00, 0xC0)
    dev.tick(1)
    dev.set_chip_enable(False)
    assert dev.peek_io(0x00) == 0xFF
    dev.set_chip_enable(True)
    assert dev.peek_io(0x00) & 0x40
    assert dev.read_io(0x00) & 0x40
    assert not (dev.peek_io(0x00) & 0x40)


def test_8156_state_round_trip_includes_chip_enable():
    dev = Intel8156()
    dev.write_memory(0x12, 0xA7)
    dev.set_chip_enable(False)
    state = dev.save_state()
    restored = Intel8156()
    restored.load_state(state)
    assert restored.save_state() == state
    assert not restored.chip_enabled
    restored.set_chip_enable(True)
    assert restored.read_memory(0x12) == 0xA7


def test_8156h_has_same_active_high_ce_boundary():
    dev = Intel8156H()
    assert dev.CHIP_ENABLE_ACTIVE_HIGH
    dev.set_chip_enable(False)
    assert dev.read_memory(0) == 0xFF


def test_8156_adapters_share_ce_gated_device_state():
    dev = Intel8156()
    io = Intel8156IOAdapter(dev, 0xE8)
    mem = Intel8156MemoryAdapter(dev)
    io.write(0xE8, 0x02)
    io.write(0xEA, 0x66)
    mem.write(0x20, 0x77)
    dev.set_chip_enable(False)
    assert io.read(0xEA) == 0xFF
    assert mem.read(0x20) == 0xFF
    dev.set_chip_enable(True)
    assert io.read(0xEA) == 0x66
    assert mem.read(0x20) == 0x77


def test_8085_machine_can_attach_8156():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    memory = MemoryBus(16)
    io = IOBus(8)
    machine = Intel8085Machine(memory=memory, io=io, clock=Clock(3_072_000), bus=MCS80Bus())
    dev = machine.attach_8156(base_port=0xE8, ram_base=0x0200)
    io.write(0xE8, 0x02)
    io.write(0xEA, 0xA5)
    memory.write(0x0200, 0x5A)
    assert io.read(0xEA) == 0xA5
    assert memory.read(0x0200) == 0x5A
    dev.set_chip_enable(False)
    assert io.read(0xEA) == 0xFF
    assert memory.read(0x0200) == 0xFF


def test_8156_port_a_strobed_input_handshake_matches_8155_family():
    dev = Intel8156()
    dev.write_io(dev.COMMAND, 0x18)
    dev.strobe_input("A", 0x5A)
    assert dev.peek_io(dev.COMMAND) & 0x07 == 0x03
    assert dev.read_io(dev.PORT_A) == 0x5A
    assert dev.peek_io(dev.COMMAND) & 0x03 == 0


def test_8156_alt4_port_b_output_acknowledges_buffer():
    dev = Intel8156()
    dev.write_io(dev.COMMAND, 0x3E)
    dev.write_io(dev.PORT_B, 0xA5)
    assert dev.peek_io(dev.COMMAND) & 0x18 == 0x18
    dev.acknowledge_output("B")
    assert dev.peek_io(dev.COMMAND) & 0x18 == 0


def test_8156_handshake_state_round_trip():
    dev = Intel8156()
    dev.write_io(dev.COMMAND, 0x3E)
    dev.strobe_input("A", 0x12)
    dev.write_io(dev.PORT_B, 0x34)
    state = dev.save_state()
    restored = Intel8156()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.peek_io(restored.COMMAND) & 0x1B == 0x1B
