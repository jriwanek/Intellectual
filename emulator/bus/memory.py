# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol


class MemoryDevice(Protocol):
    def read(self, offset: int) -> int: ...

    def peek(self, offset: int) -> int: ...

    def write(self, offset: int, value: int) -> None: ...

    def reset(self) -> None: ...

    def save_state(self) -> dict[str, Any]: ...

    def load_state(self, state: dict[str, Any]) -> None: ...


@dataclass(frozen=True, slots=True)
class MemoryTransaction:
    """A generic memory-bus transaction observed by the framework."""

    operation: str
    address: int
    value: int
    region: str = ""
    wait_states: int = 0


@dataclass(frozen=True, slots=True)
class MemoryRegion:
    start: int
    end: int
    device: MemoryDevice
    name: str = ""

    @property
    def size(self) -> int:
        return self.end - self.start + 1

    def contains(self, address: int) -> bool:
        return self.start <= address <= self.end


class MemoryBus:
    """Address decoder over mapped memory devices."""

    def __init__(self, address_width: int) -> None:
        if address_width <= 0:
            raise ValueError("address_width must be positive")
        self.address_width = address_width
        self._regions: list[MemoryRegion] = []
        self._observers: list[Callable[[MemoryTransaction], None]] = []
        self._last_region: MemoryRegion | None = None
        # Wait states of every access made so far. Machine.step reads the difference across
        # one CPU step, so timing needs no per-access observer or transaction object.
        self.wait_state_total = 0

    @property
    def address_limit(self) -> int:
        return (1 << self.address_width) - 1

    def subscribe(self, observer: Callable[[MemoryTransaction], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def unsubscribe(self, observer: Callable[[MemoryTransaction], None]) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def _publish(self, transaction: MemoryTransaction) -> None:
        for observer in tuple(self._observers):
            observer(transaction)

    @property
    def regions(self) -> tuple[MemoryRegion, ...]:
        return tuple(self._regions)

    def map(
        self,
        start: int,
        end: int,
        device: MemoryDevice,
        *,
        name: str = "",
    ) -> None:
        self._validate_range(start, end)
        if any(start <= region.end and end >= region.start for region in self._regions):
            raise ValueError("memory region overlaps an existing region")
        self._regions.append(MemoryRegion(start, end, device, name))

    def read(self, address: int) -> int:
        region = self._last_region
        if region is None or not region.start <= address <= region.end:
            region = self._last_region = self._find(address)
        offset = address - region.start
        device = region.device
        value = device.read(offset) & 0xFF
        timing = getattr(device, "access_wait_states", None)
        wait_states = 0 if timing is None else self._checked_wait_states(timing("read", offset))
        self.wait_state_total += wait_states
        if self._observers:
            self._publish(MemoryTransaction("read", address, value, region.name, wait_states))
        return value

    def peek(self, address: int) -> int:
        """Read a mapped byte without consuming device state or publishing a bus transaction."""
        region = self._find(address)
        return region.device.peek(address - region.start) & 0xFF

    def write(self, address: int, value: int) -> None:
        if not 0 <= value <= 0xFF:
            raise ValueError("memory value must be an 8-bit integer")
        region = self._last_region
        if region is None or not region.start <= address <= region.end:
            region = self._last_region = self._find(address)
        offset = address - region.start
        device = region.device
        device.write(offset, value)
        timing = getattr(device, "access_wait_states", None)
        wait_states = 0 if timing is None else self._checked_wait_states(timing("write", offset))
        self.wait_state_total += wait_states
        if self._observers:
            self._publish(MemoryTransaction("write", address, value, region.name, wait_states))

    def reset(self) -> None:
        for region in self._regions:
            region.device.reset()

    def save_state(self) -> dict[str, Any]:
        return {
            "regions": [
                {
                    "name": region.name,
                    "state": region.device.save_state(),
                }
                for region in self._regions
            ]
        }

    def load_state(self, state: dict[str, Any]) -> None:
        states = state["regions"]
        if len(states) != len(self._regions):
            raise ValueError("memory map differs from saved state")
        for region, saved in zip(self._regions, states):
            region.device.load_state(saved["state"])

    @staticmethod
    def _checked_wait_states(value: Any) -> int:
        wait_states = int(value)
        if wait_states < 0:
            raise ValueError("device wait states must not be negative")
        return wait_states

    @staticmethod
    def _access_wait_states(device: MemoryDevice, operation: str, offset: int) -> int:
        timing = getattr(device, "access_wait_states", None)
        if timing is None:
            return 0
        return MemoryBus._checked_wait_states(timing(operation, offset))

    def wait_states(self, address: int, operation: str = "read") -> int:
        """Return device-defined wait states without performing an access."""
        if operation not in {"read", "write"}:
            raise ValueError(f"unsupported memory operation: {operation}")
        region = self._find(address)
        return self._access_wait_states(region.device, operation, address - region.start)

    def _find(self, address: int) -> MemoryRegion:
        if not 0 <= address <= self.address_limit:
            raise ValueError(f"address outside bus width: {address:#x}")
        for region in self._regions:
            if region.contains(address):
                return region
        raise KeyError(f"unmapped memory address: {address:#x}")

    def _validate_range(self, start: int, end: int) -> None:
        if start < 0 or end < start or end > self.address_limit:
            raise ValueError("invalid memory region")
