# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol


class IODevice(Protocol):
    def read(self, port: int) -> int: ...

    def peek(self, port: int) -> int: ...

    def write(self, port: int, value: int) -> None: ...

    def reset(self) -> None: ...

    def save_state(self) -> dict[str, Any]: ...

    def load_state(self, state: dict[str, Any]) -> None: ...


@dataclass(frozen=True, slots=True)
class IOTransaction:
    """A generic I/O-bus transaction observed by the framework."""

    operation: str
    port: int
    value: int
    name: str = ""
    wait_states: int = 0


@dataclass(frozen=True, slots=True)
class IOPort:
    port: int
    device: IODevice
    name: str = ""


class IOBus:
    """Simple port decoder. CPU-specific buses can replace this later."""

    def __init__(self, port_width: int = 8) -> None:
        if port_width <= 0:
            raise ValueError("port_width must be positive")
        self.port_width = port_width
        self._ports: dict[int, IOPort] = {}
        self._observers: list[Callable[[IOTransaction], None]] = []
        # Wait states of every access made so far (see MemoryBus.wait_state_total).
        self.wait_state_total = 0

    def subscribe(self, observer: Callable[[IOTransaction], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def unsubscribe(self, observer: Callable[[IOTransaction], None]) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def _publish(self, transaction: IOTransaction) -> None:
        for observer in tuple(self._observers):
            observer(transaction)

    @property
    def port_limit(self) -> int:
        return (1 << self.port_width) - 1

    @property
    def ports(self) -> tuple[IOPort, ...]:
        return tuple(self._ports.values())

    def map(self, port: int, device: IODevice, *, name: str = "") -> None:
        if not 0 <= port <= self.port_limit:
            raise ValueError("port outside bus width")
        if port in self._ports:
            raise ValueError(f"I/O port already mapped: {port:#x}")
        self._ports[port] = IOPort(port, device, name)

    def unmap(self, port: int) -> None:
        """Remove the device mapped at *port*; an unmapped port is ignored."""
        self._ports.pop(port, None)

    def read(self, port: int) -> int:
        entry = self._ports[port]
        value = entry.device.read(port) & 0xFF
        wait_states = self._access_wait_states(entry.device, "read", port)
        self.wait_state_total += wait_states
        if self._observers:
            self._publish(IOTransaction("read", port, value, entry.name, wait_states))
        return value

    def peek(self, port: int) -> int:
        """Read a mapped port without publishing an I/O-bus transaction.

        This is an inspection/planning operation at the bus boundary.  It
        must not consume device state or emit an I/OTransaction.  Devices
        whose normal read operation is stateful therefore provide an explicit
        non-consuming peek implementation.
        """
        entry = self._ports[port]
        return entry.device.peek(port) & 0xFF

    def write(self, port: int, value: int) -> None:
        if not 0 <= value <= 0xFF:
            raise ValueError("I/O value must be an 8-bit integer")
        entry = self._ports[port]
        entry.device.write(port, value)
        wait_states = self._access_wait_states(entry.device, "write", port)
        self.wait_state_total += wait_states
        if self._observers:
            self._publish(IOTransaction("write", port, value, entry.name, wait_states))

    @staticmethod
    def _access_wait_states(device: IODevice, operation: str, port: int) -> int:
        timing = getattr(device, "access_wait_states", None)
        if timing is None:
            return 0
        wait_states = int(timing(operation, port))
        if wait_states < 0:
            raise ValueError("device wait states must not be negative")
        return wait_states

    def wait_states(self, port: int, operation: str = "read") -> int:
        """Return device-defined wait states without performing an access."""
        if operation not in {"read", "write"}:
            raise ValueError(f"unsupported I/O operation: {operation}")
        entry = self._ports[port]
        return self._access_wait_states(entry.device, operation, port)

    def reset(self) -> None:
        for entry in self._ports.values():
            entry.device.reset()

    def save_state(self) -> dict[str, Any]:
        return {str(port): entry.device.save_state() for port, entry in self._ports.items()}

    def load_state(self, state: dict[str, Any]) -> None:
        for port_text, device_state in state.items():
            port = int(port_text)
            self._ports[port].device.load_state(device_state)
