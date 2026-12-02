# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device
from emulator.devices.usart8251 import Intel8251A


class MCS80USART8251Adapter(Device):
    """Map an Intel 8251/8251A onto an 8080/8085 two-port I/O window.

    The 8251 exposes separate data and control/status registers.  Its TXRDY
    and RXRDY pins are external interrupt-request sources rather than bits in
    a programmable interrupt controller, so a board may route either one or
    both to the processor interrupt input.  ``interrupt_source`` selects that
    board-level wiring without assigning a universal historical port map.
    """

    INTERRUPT_NONE = "none"
    INTERRUPT_RX = "rx"
    INTERRUPT_TX = "tx"
    INTERRUPT_BOTH = "both"

    def __init__(
        self,
        usart: Intel8251A,
        base_port: int,
        *,
        interrupt_source: str = INTERRUPT_RX,
        interrupt_opcode: int = 0xFF,
    ) -> None:
        if not 0 <= base_port <= 0xFE:
            raise ValueError("8251 base port must leave room for two ports")
        if interrupt_source not in {
            self.INTERRUPT_NONE,
            self.INTERRUPT_RX,
            self.INTERRUPT_TX,
            self.INTERRUPT_BOTH,
        }:
            raise ValueError("invalid 8251 interrupt source")
        self.usart = usart
        self.base_port = base_port
        self.interrupt_source = interrupt_source
        self.interrupt_opcode = interrupt_opcode & 0xFF
        self._interrupt_observers: list[Callable[[], None]] = []
        self._interrupt_line_observers: list[Callable[[str, bool], None]] = []
        self._irq_asserted = False
        self._rx_irq_asserted = False
        self._tx_irq_asserted = False

    def _register(self, port: int) -> int:
        offset = (port & 0xFF) - self.base_port
        if offset not in (0, 1):
            raise ValueError("8251 adapter accessed outside its two-port window")
        return offset

    def read(self, port: int) -> int:
        value = self.usart.read(self._register(port))
        self._update_interrupt()
        return value

    def peek(self, port: int) -> int:
        return self.usart.peek(self._register(port))

    def write(self, port: int, value: int) -> None:
        self.usart.write(self._register(port), value)
        self._update_interrupt()

    def tick(self, cycles: int) -> None:
        self.usart.tick(cycles)
        self._update_interrupt()

    def reset(self) -> None:
        self.usart.reset()
        self._irq_asserted = False
        self._rx_irq_asserted = False
        self._tx_irq_asserted = False

    def access_wait_states(self, operation: str, port: int = 0) -> int:
        if operation not in {"read", "write"}:
            raise ValueError(f"unsupported device access operation: {operation}")
        self._register(port)
        return 0

    @property
    def tx_ready(self) -> bool:
        return bool(self.usart.read(self.usart.STATUS_CONTROL) & self.usart.TXRDY)

    @property
    def rx_ready(self) -> bool:
        return bool(self.usart.read(self.usart.STATUS_CONTROL) & self.usart.RXRDY)

    @property
    def interrupt_asserted(self) -> bool:
        return self._interrupt_condition()

    def _interrupt_condition(self) -> bool:
        if self.interrupt_source == self.INTERRUPT_NONE:
            return False
        status = self.usart.read(self.usart.STATUS_CONTROL)
        if self.interrupt_source == self.INTERRUPT_RX:
            return bool(status & self.usart.RXRDY)
        if self.interrupt_source == self.INTERRUPT_TX:
            return bool(status & self.usart.TXRDY)
        return bool(status & (self.usart.RXRDY | self.usart.TXRDY))

    def _update_interrupt(self) -> None:
        status = self.usart.read(self.usart.STATUS_CONTROL)
        rx_asserted = (
            bool(status & self.usart.RXRDY)
            if self.interrupt_source in {self.INTERRUPT_RX, self.INTERRUPT_BOTH}
            else False
        )
        tx_asserted = (
            bool(status & self.usart.TXRDY)
            if self.interrupt_source in {self.INTERRUPT_TX, self.INTERRUPT_BOTH}
            else False
        )
        if rx_asserted != self._rx_irq_asserted:
            self._rx_irq_asserted = rx_asserted
            for observer in tuple(self._interrupt_line_observers):
                observer(self.INTERRUPT_RX, rx_asserted)
        if tx_asserted != self._tx_irq_asserted:
            self._tx_irq_asserted = tx_asserted
            for observer in tuple(self._interrupt_line_observers):
                observer(self.INTERRUPT_TX, tx_asserted)
        asserted = rx_asserted or tx_asserted
        rising = asserted and not self._irq_asserted
        self._irq_asserted = asserted
        if rising:
            for observer in tuple(self._interrupt_observers):
                observer()

    def add_interrupt_line_observer(self, observer: Callable[[str, bool], None]) -> None:
        if observer not in self._interrupt_line_observers:
            self._interrupt_line_observers.append(observer)

    def remove_interrupt_line_observer(self, observer: Callable[[str, bool], None]) -> None:
        if observer in self._interrupt_line_observers:
            self._interrupt_line_observers.remove(observer)

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def remove_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer in self._interrupt_observers:
            self._interrupt_observers.remove(observer)

    def attach_endpoint(self, endpoint) -> None:
        self.usart.attach_endpoint(endpoint)

    def detach_endpoint(self) -> None:
        self.usart.detach_endpoint()

    def save_state(self) -> dict[str, Any]:
        return {
            "base_port": self.base_port,
            "interrupt_source": self.interrupt_source,
            "interrupt_opcode": self.interrupt_opcode,
            "usart": self.usart.save_state(),
            "irq_asserted": self._irq_asserted,
            "rx_irq_asserted": self._rx_irq_asserted,
            "tx_irq_asserted": self._tx_irq_asserted,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8251 base port differs from saved state")
        source = str(state.get("interrupt_source", self.interrupt_source))
        if source not in {
            self.INTERRUPT_NONE,
            self.INTERRUPT_RX,
            self.INTERRUPT_TX,
            self.INTERRUPT_BOTH,
        }:
            raise ValueError("invalid saved 8251 interrupt source")
        self.interrupt_source = source
        self.interrupt_opcode = int(state.get("interrupt_opcode", self.interrupt_opcode)) & 0xFF
        self.usart.load_state(state["usart"])
        self._irq_asserted = bool(state.get("irq_asserted", False))
        self._rx_irq_asserted = bool(state.get("rx_irq_asserted", False))
        self._tx_irq_asserted = bool(state.get("tx_irq_asserted", False))
