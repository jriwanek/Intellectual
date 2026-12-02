# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.bus.io import IOBus, IOTransaction
from emulator.bus.memory import MemoryBus, MemoryTransaction


class MCS80Bus:
    """MCS-80 platform memory and I/O bus boundary for the Intel 8080/8085 family."""

    def __init__(self, *, memory: MemoryBus | None = None, io: IOBus | None = None) -> None:
        if (memory is None) != (io is None):
            raise ValueError("memory and io must be supplied together")
        self.program = bytearray(0x10000) if memory is None else None
        self.ports = bytearray(0x100) if io is None else None
        self.memory = memory
        self.io = io
        self.ready = True
        self.hold = False
        self.reset = False
        self.wait_states = 0
        self._transaction_observers = []
        # Memory/IO transactions are forwarded only while someone is listening, so an
        # unobserved machine does not build a transaction object for every bus access.
        self._forwarding = False

    @property
    def integrated(self) -> bool:
        return self.memory is not None

    def subscribe_transactions(self, observer) -> None:
        if observer not in self._transaction_observers:
            self._transaction_observers.append(observer)
            self._sync_forwarding()

    def unsubscribe_transactions(self, observer) -> None:
        if observer in self._transaction_observers:
            self._transaction_observers.remove(observer)
            self._sync_forwarding()

    def _sync_forwarding(self) -> None:
        wanted = bool(self._transaction_observers)
        if wanted == self._forwarding:
            return
        for bus in (self.memory, self.io):
            if bus is not None:
                if wanted:
                    bus.subscribe(self._forward_transaction)
                else:
                    bus.unsubscribe(self._forward_transaction)
        self._forwarding = wanted

    def _publish_transaction(self, transaction) -> None:
        for observer in tuple(self._transaction_observers):
            observer(transaction)

    def _forward_transaction(self, transaction) -> None:
        self._publish_transaction(transaction)

    def read_program(self, address: int) -> int:
        address &= 0xFFFF
        if self.memory is not None:
            return self.memory.read(address)
        assert self.program is not None
        value = self.program[address]
        self._publish_transaction(MemoryTransaction("read", address, value))
        return value

    def peek_program(self, address: int) -> int:
        address &= 0xFFFF
        if self.memory is not None:
            return self.memory.peek(address)
        assert self.program is not None
        return self.program[address]

    def write_program(self, address: int, value: int) -> None:
        address &= 0xFFFF
        value &= 0xFF
        if self.memory is not None:
            self.memory.write(address, value)
            return
        assert self.program is not None
        self.program[address] = value
        self._publish_transaction(MemoryTransaction("write", address, value))

    def read_port(self, port: int) -> int:
        port &= 0xFF
        if self.io is not None:
            return self.io.read(port)
        assert self.ports is not None
        value = self.ports[port]
        self._publish_transaction(IOTransaction("read", port, value))
        return value

    def peek_port(self, port: int) -> int:
        port &= 0xFF
        if self.io is not None:
            return self.io.peek(port) & 0xFF
        assert self.ports is not None
        return self.ports[port]

    def write_port(self, port: int, value: int) -> None:
        port &= 0xFF
        value &= 0xFF
        if self.io is not None:
            self.io.write(port, value)
            return
        assert self.ports is not None
        self.ports[port] = value
        self._publish_transaction(IOTransaction("write", port, value))

    # Compatibility aliases matching the terminology used by some 8008 code.
    read_memory = read_program
    peek_memory = peek_program
    write_memory = write_program
    read_io = read_port
    write_io = write_port

    def set_ready(self, active: bool = True) -> None:
        """Drive the external READY input."""
        self.ready = bool(active)

    def assert_hold(self) -> None:
        """Assert the external HOLD request input."""
        self.hold = True

    def release_hold(self) -> None:
        """Release the external HOLD request input."""
        self.hold = False

    def assert_reset(self) -> None:
        """Assert the external RESET input."""
        self.reset = True

    def release_reset(self) -> None:
        """Release the external RESET input."""
        self.reset = False

    def set_wait_states(self, count: int = 0) -> None:
        """Set a non-negative platform-level wait-state count."""
        count = int(count)
        if count < 0:
            raise ValueError("wait state count must not be negative")
        self.wait_states = count

    def reset_bus(self) -> None:
        """Return external MCS-80 bus controls to their inactive state."""
        self.ready = True
        self.hold = False
        self.reset = False
        self.wait_states = 0

    def save_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {
            "ready": self.ready,
            "hold": self.hold,
            "wait_states": self.wait_states,
            "reset": self.reset,
            "integrated": self.integrated,
        }
        if self.memory is None:
            assert self.program is not None and self.ports is not None
            state["program"] = bytes(self.program)
            state["ports"] = bytes(self.ports)
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        if bool(state.get("integrated", False)) != self.integrated:
            raise ValueError("8080 bus mode differs from saved state")
        if self.memory is None:
            assert self.program is not None and self.ports is not None
            program = bytes(state["program"])
            ports = bytes(state["ports"])
            if len(program) != 0x10000 or len(ports) != 0x100:
                raise ValueError("invalid 8080 bus state")
            self.program[:] = program
            self.ports[:] = ports
        self.ready = bool(state.get("ready", True))
        self.hold = bool(state.get("hold", False))
        self.wait_states = max(0, int(state.get("wait_states", 0)))
        self.reset = bool(state.get("reset", False))
