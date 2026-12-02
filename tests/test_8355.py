# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.io8355 import Intel8355, Intel8355IOAdapter, Intel8355MemoryAdapter


def test_8355_rom_is_2k_and_read_only():
    dev = Intel8355(bytes([0x12, 0x34]))
    assert dev.read_memory(0) == 0x12
    assert dev.read_memory(1) == 0x34
    assert dev.read_memory(0x7FF) == 0xFF
    dev.write_memory(0, 0xAA)
    assert dev.read_memory(0) == 0x12


def test_8355_ddr_and_mixed_port_reads():
    dev = Intel8355()
    dev.set_inputs(a=0xF0, b=0x0F)
    dev.write_io(2, 0x0F)
    dev.write_io(3, 0xF0)
    dev.write_io(0, 0xAA)
    dev.write_io(1, 0x55)
    assert dev.read_io(0) == 0xFA
    assert dev.read_io(1) == 0x5F


def test_8355_ddrs_are_write_only():
    dev = Intel8355()
    dev.write_io(2, 0xFF)
    dev.write_io(3, 0xFF)
    assert dev.read_io(2) == 0xFF
    assert dev.read_io(3) == 0xFF


def test_8355_chip_enable_is_ce1_active_low_ce2_active_high():
    dev = Intel8355(bytes([0xA5]))
    assert dev.chip_enabled
    assert dev.read_memory(0) == 0xA5
    dev.set_chip_enable(True, True)
    assert not dev.chip_enabled
    assert dev.read_memory(0) == 0xFF
    assert dev.peek_io(0) == 0xFF
    dev.set_chip_enable(False, False)
    assert not dev.chip_enabled
    dev.set_chip_enable(False, True)
    assert dev.read_memory(0) == 0xA5


def test_8355_disabled_writes_do_not_change_state():
    dev = Intel8355()
    dev.write_io(0, 0x55)
    dev.write_io(2, 0xFF)
    dev.set_chip_enable(True, True)
    assert dev.read_io(0) == 0xFF
    dev.write_io(0, 0xAA)
    dev.write_io(2, 0x00)
    dev.set_chip_enable(False, True)
    assert dev.read_io(0) == 0x55
    assert dev.read_io(2) == 0xFF


def test_8355_state_round_trip():
    dev = Intel8355(bytes(range(8)))
    dev.write_io(0, 0xA5)
    dev.write_io(2, 0xF0)
    dev.set_inputs(a=0x0F)
    dev.set_chip_enable(True, False)
    state = dev.save_state()
    restored = Intel8355()
    restored.load_state(state)
    assert restored.save_state() == state
    assert not restored.chip_enabled
    restored.set_chip_enable(False, True)
    assert restored.read_memory(3) == 3


def test_8355_adapters_share_device_state():
    dev = Intel8355(bytes([0x5A]))
    io = Intel8355IOAdapter(dev, 0xE0)
    mem = Intel8355MemoryAdapter(dev)
    io.write(0xE2, 0xFF)
    io.write(0xE0, 0xA5)
    assert io.read(0xE0) == 0xA5
    assert mem.read(0) == 0x5A


def test_8085_machine_can_attach_8355():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    memory = MemoryBus(16)
    io = IOBus(8)
    machine = Intel8085Machine(memory=memory, io=io, clock=Clock(3_072_000), bus=MCS80Bus())
    dev = machine.attach_8355(
        base_port=0xE0, rom_base=0x0800, device=Intel8355(bytes([0xC3, 0x00, 0x08]))
    )
    assert memory.read(0x0800) == 0xC3
    io.write(0xE2, 0xFF)
    io.write(0xE0, 0xA5)
    assert io.read(0xE0) == 0xA5
    assert dev.read_memory(1) == 0x00
