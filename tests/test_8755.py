# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8755 import (
    Intel8755,
    Intel8755A,
    Intel8755IOAdapter,
    Intel8755MemoryAdapter,
)
from emulator.machines.intel8085 import Intel8085Machine


def test_8755_8755a_rom_size_and_variant_metadata():
    assert Intel8755.ROM_SIZE == 0x800
    assert Intel8755().variant == "8755"
    assert Intel8755A().variant == "8755A"
    assert Intel8755.ACCESS_TIME_NS != Intel8755A.ACCESS_TIME_NS


def test_8755_eprom_programming_is_one_way_until_erase():
    device = Intel8755()
    assert device.read_memory(0x12) == 0xFF
    device.program_byte(0x12, 0xA5)
    assert device.read_memory(0x12) == 0xA5
    device.program_byte(0x12, 0x81)
    assert device.read_memory(0x12) == 0x81
    try:
        device.program_byte(0x12, 0xFF)
    except ValueError:
        pass
    else:
        raise AssertionError("programming a 0 back to 1 must require erase")
    device.erase()
    assert device.read_memory(0x12) == 0xFF


def test_8755_cpu_bus_write_does_not_program_eprom():
    device = Intel8755()
    device.write_memory(0, 0x00)
    assert device.read_memory(0) == 0xFF


def test_8755_ports_ddr_and_ce_behavior():
    device = Intel8755()
    device.set_inputs(a=0x3C, b=0xC3)
    device.write_io(2, 0xF0)
    device.write_io(0, 0xA5)
    assert device.read_io(0) == 0xAC
    device.write_io(3, 0x0F)
    device.write_io(1, 0x5A)
    assert device.read_io(1) == 0xCA
    device.set_chip_enable(True, True)
    assert device.read_memory(0) == 0xFF
    assert device.read_io(0) == 0xFF
    device.write_io(2, 0)
    device.set_chip_enable(False, True)
    assert device.read_io(2) == 0xFF


def test_8755_state_round_trip_includes_eprom_and_io_state():
    device = Intel8755A()
    device.program_byte(0x234, 0x5A)
    device.write_io(2, 0xF0)
    device.write_io(0, 0xA5)
    device.set_inputs(a=0x0F)
    device.set_chip_enable(True, False)
    state = device.save_state()

    restored = Intel8755A()
    restored.load_state(state)
    assert restored.ce1 and not restored.ce2
    restored.set_chip_enable(False, True)
    assert restored.read_memory(0x234) == 0x5A
    assert restored.ddr_a == 0xF0
    assert restored.port_a == 0xA5
    assert restored.input_a == 0x0F
    restored.set_chip_enable(True, False)
    assert not restored.chip_enabled


def test_8755_adapters_share_device():
    device = Intel8755()
    io = Intel8755IOAdapter(device, 0xE0)
    mem = Intel8755MemoryAdapter(device)
    mem.write(4, 0x12)
    assert mem.read(4) == 0xFF
    io.write(0xE2, 0xFF)
    io.write(0xE0, 0x12)
    assert io.read(0xE0) == 0x12


def test_8085_machine_attach_8755_defaults_to_8755a():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus

    machine = Intel8085Machine(
        memory=MemoryBus(0x10000),
        io=IOBus(0x100),
        clock=Clock(3_072_000),
        bus=MCS80Bus(),
    )
    device = machine.attach_8755(base_port=0xD0, rom_base=0x4000)
    assert isinstance(device, Intel8755A)
    device.program_byte(0x10, 0xC3)
    assert machine.memory.read(0x4010) == 0xC3
    machine.io.write(0xD2, 0xFF)
    machine.io.write(0xD0, 0x66)
    assert machine.io.read(0xD0) == 0x66
