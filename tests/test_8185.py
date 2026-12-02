# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.ram8185 import Intel8185, Intel8185MemoryAdapter


def enable(dev: Intel8185, address: int) -> None:
    dev.latch_address(address & 0xFF, (address >> 8) & 1, (address >> 9) & 1, ce1=False, ce2=True)
    dev.set_cs(False)


def test_8185_latches_10_bit_address_and_chip_enables():
    dev = Intel8185()
    enable(dev, 0x2A5)
    assert dev.latched_address == 0x2A5
    assert dev.powered_up
    assert dev.chip_enabled


def test_8185_ce1_or_ce2_disables_and_cs_is_live():
    dev = Intel8185(bytes([0x5A]))
    dev.latch_address(0, 0, 0, ce1=True, ce2=True)
    dev.set_cs(False)
    assert not dev.powered_up
    assert not dev.chip_enabled
    dev.latch_address(0, 0, 0, ce1=False, ce2=True)
    dev.set_cs(True)
    assert dev.powered_up
    assert not dev.chip_enabled
    dev.set_cs(False)
    assert dev.chip_enabled


def test_8185_read_and_write_truth_table():
    dev = Intel8185()
    enable(dev, 0x155)
    dev.write_memory(0x155, 0xA6)
    assert dev.read_cycle(rd=False, wr=True) == 0xA6
    assert dev.read_cycle(rd=True, wr=False) is None
    assert dev.read_cycle(rd=True, wr=True) is None
    assert dev.write_cycle(0x3C, rd=True, wr=False) is False
    assert dev.write_cycle(0x3C, rd=False, wr=True) is True
    assert dev.read_cycle(rd=False, wr=True) == 0x3C


def test_8185_disabled_cycle_does_not_write():
    dev = Intel8185()
    enable(dev, 0x020)
    dev.write_memory(0x020, 0x11)
    dev.set_cs(True)
    assert dev.write_cycle(0xEE, rd=False, wr=True) is False
    dev.set_cs(False)
    assert dev.read_cycle(rd=False, wr=True) == 0x11


def test_8185_state_round_trip():
    dev = Intel8185(bytes(range(16)))
    enable(dev, 0x2F0)
    dev.write_cycle(0xC7, rd=False, wr=True)
    state = dev.save_state()
    restored = Intel8185()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.read_memory(0x2F0) == 0xC7


def test_8185_memory_adapter_is_non_consuming():
    dev = Intel8185(bytes([0x42]))
    adapter = Intel8185MemoryAdapter(dev)
    assert adapter.read(0) == 0x42
    state = dev.save_state()
    assert adapter.peek(0) == 0x42
    assert dev.save_state() == state


def test_8085_machine_8185_attachment_and_timing_bridge():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    machine = Intel8085Machine(
        memory=MemoryBus(16), io=IOBus(8), clock=Clock(1_000_000), bus=MCS80Bus()
    )
    dev = machine.attach_8185(ram_base=0x1200)
    assert machine.memory.regions[-1].name == "8185-RAM"

    class Event:
        address = 0x1234
        io_m = 0
        ale = True

    machine.drive_8185_timing(Event())
    assert dev.latched_address == 0x234
    assert dev.chip_enabled

    assert dev.write_cycle(0xA5, rd=True, wr=False) is False
    dev.write_memory(0x034, 0xA5)
    assert machine.memory.read(0x1234) == 0xA5


def test_8085_8185_timing_bridge_powers_down_on_io_cycle():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    machine = Intel8085Machine(
        memory=MemoryBus(16), io=IOBus(8), clock=Clock(1_000_000), bus=MCS80Bus()
    )
    dev = machine.attach_8185(ram_base=0x0000)

    class Event:
        address = 0x0042
        io_m = 1
        ale = True

    machine.drive_8185_timing(Event())
    assert not dev.powered_up
    assert dev.read_cycle(rd=False, wr=True) is None
