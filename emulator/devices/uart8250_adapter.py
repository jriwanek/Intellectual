# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device
from emulator.devices.uart8250 import Intel8250


class MCS80UART8250Adapter(Device):
    """Map an Intel 8250 onto an 8080/8085 eight-port I/O window.

    The 8250 itself has no universal 8080 I/O address assignment.  This
    adapter therefore keeps the port base and interrupt vector configurable
    instead of pretending that one particular system mapping is universal.
    """

    def __init__(self, uart: Intel8250, base_port: int, *, interrupt_opcode: int = 0xFF) -> None:
        if not 0 <= base_port <= 0xF8:
            raise ValueError("8250 base port must leave eight consecutive ports")
        self.uart = uart
        self.base_port = base_port
        self.interrupt_opcode = interrupt_opcode & 0xFF
        self._interrupt_observers: list[Callable[[], None]] = []
        self._irq_asserted = False

    def _offset(self, port: int) -> int:
        offset = (port & 0xFF) - self.base_port
        if not 0 <= offset < 8:
            raise ValueError(f"port {port:#x} is outside the 8250 window")
        return offset

    def read(self, port: int) -> int:
        value = self.uart.read(self._offset(port))
        self._update_interrupt()
        return value

    def peek(self, port: int) -> int:
        return self.uart.peek(self._offset(port))

    def write(self, port: int, value: int) -> None:
        self.uart.write(self._offset(port), value)
        self._update_interrupt()

    def tick(self, cycles: int) -> None:
        self.uart.tick(cycles)
        self._update_interrupt()

    def reset(self) -> None:
        self.uart.reset()
        self._irq_asserted = False

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        return self.uart.access_wait_states(operation, offset)

    @property
    def interrupt_asserted(self) -> bool:
        return self._interrupt_asserted()

    def _interrupt_asserted(self) -> bool:
        return self.uart._interrupt_id() != self.uart.IIR_NO_INTERRUPT

    def _update_interrupt(self) -> None:
        asserted = self._interrupt_asserted()
        rising = asserted and not self._irq_asserted
        self._irq_asserted = asserted
        if rising:
            for observer in tuple(self._interrupt_observers):
                observer()

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def remove_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer in self._interrupt_observers:
            self._interrupt_observers.remove(observer)

    def attach_endpoint(self, endpoint) -> None:
        self.uart.attach_endpoint(endpoint)

    def detach_endpoint(self) -> None:
        self.uart.detach_endpoint()

    def save_state(self) -> dict[str, Any]:
        return {
            "base_port": self.base_port,
            "interrupt_opcode": self.interrupt_opcode,
            "uart": self.uart.save_state(),
            "irq_asserted": self._irq_asserted,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        base_port = int(state.get("base_port", self.base_port))
        if base_port != self.base_port:
            raise ValueError("8250 adapter base port differs from saved state")
        self.interrupt_opcode = int(state.get("interrupt_opcode", self.interrupt_opcode)) & 0xFF
        self.uart.load_state(state.get("uart", {}))
        self._irq_asserted = bool(state.get("irq_asserted", False))
