# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8214(Device):
    """Intel 8214 eight-level priority interrupt control unit.

    This is a pin-level standalone model.  It deliberately does not provide
    a CPU-specific interrupt acknowledge or I/O mapping; those belong to a
    later 8080/8085 machine integration.
    """

    name = "intel-8214"

    def __init__(self) -> None:
        self.requests = 0xFF  # R0-R7 are active low.
        self.current_status = 0
        self.sgs = False
        self.inte = True
        self.elr = True
        self.etlg = True
        self.clock = False
        self._request_latch = 0xFF
        self._interrupt_disable = False
        self._int = False
        self._a = 0
        self._enlg = True
        self._interrupt_observers: list[Callable[[bool], None]] = []

    @property
    def pending_level(self) -> int | None:
        for level in range(7, -1, -1):
            if not (self._request_latch & (1 << level)):
                return level
        return None

    @property
    def interrupt(self) -> bool:
        """Return INT as a logical assertion (True = active low asserted)."""
        return self._int

    @property
    def vector(self) -> int | None:
        """Return A0-A2, or None while the level outputs are disabled."""
        if not self.elr:
            return None
        return self._a

    @property
    def enable_next_level_group(self) -> bool:
        return self._enlg

    def add_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def remove_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer in self._interrupt_observers:
            self._interrupt_observers.remove(observer)

    def set_requests(self, requests: int) -> None:
        """Set active-low R0-R7 inputs and capture asserted requests when open."""
        self.requests = requests & 0xFF
        if not self._interrupt_disable:
            self._request_latch |= self.requests
            self._request_latch &= 0xFF
            # Active-low request latch: an asserted input clears its bit.
            for level in range(8):
                if not (self.requests & (1 << level)):
                    self._request_latch &= ~(1 << level)
        self._update_outputs()

    def set_request(self, level: int, asserted: bool) -> None:
        if not 0 <= level < 8:
            raise ValueError("interrupt level must be 0..7")
        requests = self.requests
        if asserted:
            requests &= ~(1 << level)
        else:
            requests |= 1 << level
        self.set_requests(requests)

    def write_current_status(self, value: int) -> None:
        """Load B0-B2 and SGS through ECS, clearing interrupt-disable state."""
        value &= 0x0F
        self.current_status = value & 0x07
        self.sgs = bool(value & 0x08)
        self._interrupt_disable = False
        self._int = False
        self._update_outputs()

    def set_inte(self, enabled: bool) -> None:
        self.inte = bool(enabled)
        self._update_outputs()

    def set_elr(self, enabled: bool) -> None:
        self.elr = bool(enabled)

    def set_etlg(self, enabled: bool) -> None:
        self.etlg = bool(enabled)
        self._update_outputs()

    def clock_edge(self) -> None:
        """Apply the interrupt flip-flop on a rising CLK edge."""
        if self.clock:
            return
        self.clock = True
        previous = self._int
        eligible = self._eligible()
        self._int = bool(self.inte and self.etlg and eligible and not self._interrupt_disable)
        if self._int:
            self._interrupt_disable = True
        if self._int != previous:
            for observer in tuple(self._interrupt_observers):
                observer(self._int)
        self._update_outputs()

    def set_clock(self, level: bool) -> None:
        level = bool(level)
        if level and not self.clock:
            self.clock_edge()
        elif not level:
            self.clock = False
            # INT is a one-clock-period output; it drops with the clock.
            if self._int:
                self._int = False
                for observer in tuple(self._interrupt_observers):
                    observer(False)

    def clear_request(self, level: int) -> None:
        if not 0 <= level < 8:
            raise ValueError("interrupt level must be 0..7")
        self._request_latch |= 1 << level
        self._update_outputs()

    def _eligible(self) -> bool:
        level = self.pending_level
        if level is None:
            return False
        if self.sgs:
            return True
        return level > self.current_status

    def _update_outputs(self) -> None:
        level = self.pending_level
        self._a = 0 if level is None else ((~level) & 0x07)
        self._enlg = not (self.etlg and level is not None)

    def reset(self) -> None:
        self.requests = 0xFF
        self.current_status = 0
        self.sgs = False
        self.inte = True
        self.elr = True
        self.etlg = True
        self.clock = False
        self._request_latch = 0xFF
        self._interrupt_disable = False
        self._int = False
        self._a = 0
        self._enlg = True

    def save_state(self) -> dict[str, Any]:
        return {
            "requests": self.requests,
            "current_status": self.current_status,
            "sgs": self.sgs,
            "inte": self.inte,
            "elr": self.elr,
            "etlg": self.etlg,
            "clock": self.clock,
            "request_latch": self._request_latch,
            "interrupt_disable": self._interrupt_disable,
            "int": self._int,
            "a": self._a,
            "enlg": self._enlg,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.requests = int(state.get("requests", 0xFF)) & 0xFF
        self.current_status = int(state.get("current_status", 0)) & 0x07
        self.sgs = bool(state.get("sgs", False))
        self.inte = bool(state.get("inte", True))
        self.elr = bool(state.get("elr", True))
        self.etlg = bool(state.get("etlg", True))
        self.clock = bool(state.get("clock", False))
        self._request_latch = int(state.get("request_latch", 0xFF)) & 0xFF
        self._interrupt_disable = bool(state.get("interrupt_disable", False))
        self._int = bool(state.get("int", False))
        self._a = int(state.get("a", 0)) & 0x07
        self._enlg = bool(state.get("enlg", True))
