# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.bus.io import IOBus, IOTransaction
from emulator.bus.memory import MemoryBus, MemoryTransaction
from emulator.devices.device import Device


class MCS8Bus:
    """Intel 8008 bus boundary.

    The default form retains the simple 16 KiB program store and 32-byte port
    latches used by the CPU conformance tests.  A MemoryBus/IOBus pair can be
    supplied to integrate the 8008 with the generic emulator framework.
    """

    def __init__(
        self,
        program_size: int = 0x4000,
        *,
        memory: MemoryBus | None = None,
        io: IOBus | None = None,
    ) -> None:
        if program_size != 0x4000:
            raise ValueError("8008 program memory must be exactly 16 KiB")
        if (memory is None) != (io is None):
            raise ValueError("memory and io must be supplied together")
        self.program = bytearray(program_size) if memory is None else None
        self.ports = bytearray(32) if io is None else None
        self.memory = memory
        self.io = io
        self.interrupt_opcode = 0x05
        self.ready = True
        self.wait_states = 0
        self._transaction_observers = []
        self._port_read_hooks = {}
        self._port_write_hooks = {}
        # Memory/IO transactions are forwarded only while someone is listening (see
        # MCS80Bus), so an unobserved machine builds no transaction per bus access.
        self._forwarding = False

    def attach_port_device(self, port: int, *, read=None, write=None) -> None:
        port &= 0x1F
        if read is not None:
            self._port_read_hooks[port] = read
        else:
            self._port_read_hooks.pop(port, None)
        if write is not None:
            self._port_write_hooks[port] = write
        else:
            self._port_write_hooks.pop(port, None)

    def detach_port_device(self, port: int, *, read: bool = True, write: bool = True) -> None:
        """Remove device hooks from an I/O port."""
        port &= 0x1F
        if read:
            self._port_read_hooks.pop(port, None)
        if write:
            self._port_write_hooks.pop(port, None)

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

    @property
    def integrated(self) -> bool:
        return self.memory is not None

    def read_program(self, address: int) -> int:
        address &= 0x3FFF
        if self.memory is not None:
            return self.memory.read(address)
        assert self.program is not None
        value = self.program[address]
        self._publish_transaction(MemoryTransaction("read", address, value))
        return value

    def peek_program(self, address: int) -> int:
        """Read program memory for timing reconstruction without a bus transaction."""
        address &= 0x3FFF
        if self.memory is not None:
            return self.memory.peek(address)
        assert self.program is not None
        return self.program[address]

    def write_program(self, address: int, value: int) -> None:
        address &= 0x3FFF
        if self.memory is not None:
            self.memory.write(address, value & 0xFF)
            return
        assert self.program is not None
        self.program[address] = value & 0xFF
        self._publish_transaction(MemoryTransaction("write", address, value & 0xFF))

    def read_port(self, port: int) -> int:
        port &= 0x1F
        hook = self._port_read_hooks.get(port)
        if hook is not None:
            value = int(hook(port)) & 0xFF
            self._publish_transaction(IOTransaction("read", port, value))
            return value
        if self.io is not None:
            return self.io.read(port)
        assert self.ports is not None
        value = self.ports[port]
        self._publish_transaction(IOTransaction("read", port, value))
        return value

    def write_port(self, port: int, value: int) -> None:
        port &= 0x1F
        hook = self._port_write_hooks.get(port)
        if hook is not None:
            hook(port, value & 0xFF)
            self._publish_transaction(IOTransaction("write", port, value & 0xFF))
            return
        if self.io is not None:
            self.io.write(port, value & 0xFF)
            return
        assert self.ports is not None
        self.ports[port] = value & 0xFF
        self._publish_transaction(IOTransaction("write", port, value & 0xFF))

    def save_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {
            "interrupt_opcode": self.interrupt_opcode,
            "ready": self.ready,
            "wait_states": self.wait_states,
            "integrated": self.integrated,
        }
        if self.memory is None:
            assert self.program is not None and self.ports is not None
            state["program"] = bytes(self.program)
            state["ports"] = bytes(self.ports)
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        if bool(state.get("integrated", False)) != self.integrated:
            raise ValueError("MCS-8 bus mode differs from saved state")
        if self.memory is None:
            assert self.program is not None and self.ports is not None
            program = bytes(state["program"])
            ports = bytes(state["ports"])
            if len(program) != 0x4000 or len(ports) != 32:
                raise ValueError("invalid MCS-8 state")
            self.program[:] = program
            self.ports[:] = ports
        self.interrupt_opcode = int(state["interrupt_opcode"]) & 0xFF
        self.ready = bool(state.get("ready", True))
        self.wait_states = max(0, int(state.get("wait_states", 0)))


class MCS8USARTAdapter(Device):
    """Expose an 8251-compatible USART on a pair of 8008 I/O ports.

    ``base_port`` selects the data register; ``base_port + 1`` selects the
    control/status register.  The mapping is deliberately configurable because
    the 8008 itself does not define a universal 8251 port assignment.
    """

    def __init__(self, usart, base_port: int) -> None:
        if not 0 <= base_port <= 0x1E:
            raise ValueError("8251 base port must leave room for two 8008 ports")
        self.usart = usart
        self.base_port = base_port

    def _register(self, port: int) -> int:
        offset = (port - self.base_port) & 0x1F
        if offset not in (0, 1):
            raise ValueError("8251 adapter accessed outside its two-port window")
        return offset

    def read(self, port: int) -> int:
        return self.usart.read(self._register(port))

    def peek(self, port: int) -> int:
        return self.usart.peek(self._register(port))

    def write(self, port: int, value: int) -> None:
        self.usart.write(self._register(port), value)

    def reset(self) -> None:
        self.usart.reset()

    def tick(self, cycles: int) -> None:
        self.usart.tick(cycles)

    def access_wait_states(self, operation: str, port: int = 0) -> int:
        if operation not in {"read", "write"}:
            raise ValueError(f"unsupported device access operation: {operation}")
        self._register(port)
        return 0

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "usart": self.usart.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8251 base port differs from saved state")
        self.usart.load_state(state["usart"])
