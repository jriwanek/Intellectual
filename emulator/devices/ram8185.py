# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device


class Intel8185(Device):
    """Intel 8185/8185-2 1K x 8 multiplexed static RAM.

    The 8185 latches AD0-AD7, A8, A9 and CE1/CE2 on the falling edge of ALE.
    CS remains an unlatched active-low chip select.  The model exposes the
    documented pin-level boundary without pretending to reproduce analog bus
    drive, propagation delay, or power-supply behavior.
    """

    name = "intel-8185"
    RAM_SIZE = 0x400

    def __init__(self, contents: bytes | bytearray = b"") -> None:
        if len(contents) > self.RAM_SIZE:
            raise ValueError("8185 RAM image must not exceed 1024 bytes")
        self.memory = bytearray(self.RAM_SIZE)
        self.memory[: len(contents)] = contents
        self.latched_address = 0
        self.latched_ce1 = True
        self.latched_ce2 = False
        self.cs = True
        self.last_data_bus = 0

    @property
    def chip_enabled(self) -> bool:
        """Return CS* from the documented latched CE and live CS inputs."""
        return not self.latched_ce1 and self.latched_ce2 and not self.cs

    @property
    def powered_up(self) -> bool:
        return not self.latched_ce1 and self.latched_ce2

    def latch_address(self, ad_low: int, a8: int, a9: int, *, ce1: bool, ce2: bool) -> None:
        """Latch address/control inputs at the falling edge of ALE."""
        ad_low = int(ad_low)
        a8 = int(a8)
        a9 = int(a9)
        if not 0 <= ad_low <= 0xFF:
            raise ValueError("8185 AD0-AD7 value must be 0..255")
        if a8 not in (0, 1) or a9 not in (0, 1):
            raise ValueError("8185 A8/A9 values must be 0 or 1")
        self.latched_address = ad_low | (a8 << 8) | (a9 << 9)
        self.latched_ce1 = bool(ce1)
        self.latched_ce2 = bool(ce2)

    def set_cs(self, level: bool) -> None:
        """Set the live, active-low CS input."""
        self.cs = bool(level)

    def read_cycle(self, *, rd: bool, wr: bool) -> int | None:
        """Perform the documented read/no-drive portion of a bus cycle.

        ``rd`` and ``wr`` are active-low levels.  A read occurs only for
        CS*=1, RD=0, WR=1.  Other combinations either write, leave the bus
        undriven, or are not a valid read cycle.
        """
        if not self.chip_enabled:
            return None
        rd = bool(rd)
        wr = bool(wr)
        if not rd and wr:
            value = self.memory[self.latched_address]
            self.last_data_bus = value
            return value
        return None

    def write_cycle(self, value: int, *, rd: bool, wr: bool) -> bool:
        """Perform the documented write portion of a bus cycle."""
        value = int(value)
        if not 0 <= value <= 0xFF:
            raise ValueError("8185 data value must be 0..255")
        if not self.chip_enabled or bool(rd) or not bool(wr):
            return False
        self.memory[self.latched_address] = value
        self.last_data_bus = value
        return True

    def read_memory(self, address: int) -> int:
        address = int(address)
        if not 0 <= address < self.RAM_SIZE:
            raise IndexError(address)
        return self.memory[address]

    def peek_memory(self, address: int) -> int:
        return self.read_memory(address)

    def write_memory(self, address: int, value: int) -> None:
        address = int(address)
        value = int(value)
        if not 0 <= address < self.RAM_SIZE:
            raise IndexError(address)
        if not 0 <= value <= 0xFF:
            raise ValueError("8185 memory value must be 0..255")
        self.memory[address] = value

    def peek(self, port: int = 0) -> int:
        if port == 0:
            return self.last_data_bus
        if port == 1:
            return self.latched_address & 0xFF
        if port == 2:
            return (self.latched_address >> 8) & 0x03
        raise ValueError("8185 peek port must be 0, 1, or 2")

    def reset(self) -> None:
        self.latched_address = 0
        self.latched_ce1 = True
        self.latched_ce2 = False
        self.cs = True
        self.last_data_bus = 0

    def save_state(self) -> dict[str, Any]:
        return {
            "memory": bytes(self.memory),
            "latched_address": self.latched_address,
            "latched_ce1": self.latched_ce1,
            "latched_ce2": self.latched_ce2,
            "cs": self.cs,
            "last_data_bus": self.last_data_bus,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        memory = bytes(state["memory"])
        if len(memory) != self.RAM_SIZE:
            raise ValueError("8185 RAM size differs from saved state")
        address = int(state.get("latched_address", 0))
        if not 0 <= address < self.RAM_SIZE:
            raise ValueError("8185 latched address is outside RAM")
        self.memory[:] = memory
        self.latched_address = address
        self.latched_ce1 = bool(state.get("latched_ce1", True))
        self.latched_ce2 = bool(state.get("latched_ce2", False))
        self.cs = bool(state.get("cs", True))
        self.last_data_bus = int(state.get("last_data_bus", 0)) & 0xFF


class Intel8185MemoryAdapter(Device):
    """Expose an 8185 as a conventional byte-addressed memory window.

    This adapter intentionally abstracts the multiplexed ALE/AD bus.  Use the
    device's cycle methods when the pin-level interface itself is under test.
    """

    def __init__(self, device: Intel8185) -> None:
        self.device = device

    def read(self, offset: int) -> int:
        return self.device.read_memory(offset)

    def peek(self, offset: int = 0) -> int:
        return self.device.peek_memory(offset)

    def write(self, offset: int, value: int) -> None:
        self.device.write_memory(offset, value)

    def reset(self) -> None:
        self.device.reset()

    def save_state(self) -> dict[str, Any]:
        return self.device.save_state()

    def load_state(self, state: dict[str, Any]) -> None:
        self.device.load_state(state)
