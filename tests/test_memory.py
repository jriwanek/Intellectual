# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.memory import MemoryBus
from emulator.devices.ram import RAM
from emulator.devices.rom import ROM


def test_memory_mapping_and_access() -> None:
    bus = MemoryBus(12)
    ram = RAM(0x100)
    bus.map(0x100, 0x1FF, ram, name="RAM")

    bus.write(0x123, 0x5A)
    assert bus.read(0x123) == 0x5A


def test_rom_rejects_writes() -> None:
    bus = MemoryBus(12)
    rom = ROM(bytes(range(16)))
    bus.map(0, 15, rom, name="ROM")

    assert bus.read(3) == 3

    try:
        bus.write(3, 0xFF)
    except PermissionError:
        pass
    else:
        raise AssertionError("ROM write should fail")


def test_overlapping_regions_rejected() -> None:
    bus = MemoryBus(8)
    bus.map(0, 15, RAM(16))

    try:
        bus.map(15, 31, RAM(17))
    except ValueError:
        pass
    else:
        raise AssertionError("overlap should fail")
