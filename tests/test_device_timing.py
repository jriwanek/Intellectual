# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.devices.device import Device
from emulator.devices.ram import RAM
from emulator.devices.rom import ROM


def test_memory_transaction_reports_device_wait_states() -> None:
    bus = MemoryBus(8)
    ram = RAM(16, read_wait_states=2, write_wait_states=3)
    bus.map(0x20, 0x2F, ram, name="slow RAM")
    seen = []
    bus.subscribe(seen.append)

    bus.write(0x23, 0x5A)
    assert bus.read(0x23) == 0x5A
    assert [tx.wait_states for tx in seen] == [3, 2]
    assert bus.wait_states(0x23, "read") == 2
    assert bus.wait_states(0x23, "write") == 3


def test_rom_read_wait_states_are_deterministic() -> None:
    bus = MemoryBus(8)
    bus.map(0, 3, ROM(b"ABCD", read_wait_states=1))
    assert bus.wait_states(1) == 1
    assert bus.read(1) == ord("B")


def test_io_transaction_reports_device_wait_states() -> None:
    bus = IOBus()

    class IODevice(Device):
        def __init__(self) -> None:
            self.value = 0

        def read(self, port: int) -> int:
            return self.value

        def write(self, port: int, value: int) -> None:
            self.value = value

        def access_wait_states(self, operation: str, offset: int = 0) -> int:
            return 4 if operation == "read" else 5

    console = IODevice()
    bus.map(0, console, name="TTY")
    seen = []
    bus.subscribe(seen.append)

    bus.write(0, 0x41)
    assert seen[-1].wait_states == 5
    assert bus.wait_states(0, "read") == 4


def test_negative_device_wait_states_are_rejected() -> None:
    for kwargs in ({"read_wait_states": -1}, {"write_wait_states": -1}):
        try:
            RAM(1, **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("negative wait states should fail")
