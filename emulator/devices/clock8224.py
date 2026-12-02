# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .device import Device


class Intel8224(Device):
    """Functional model of the Intel 8224 clock generator/driver for 8080A.

    The model exposes the externally useful 8224 boundary: a crystal/oscillator
    divided by nine into the two-phase 8080 clock, synchronized READY and RESET
    outputs, the oscillator output, and the active-low status strobe generated
    from the 8080 SYNC signal.  Analog oscillator behavior and transistor-level
    pulse widths are intentionally outside this model.
    """

    name = "8224"
    CRYSTAL_TO_CPU_DIVISOR = 9

    def __init__(self, crystal_hz: int = 18_000_000):
        if crystal_hz <= 0:
            raise ValueError("8224 crystal_hz must be positive")
        self.crystal_hz = int(crystal_hz)
        self.oscillator_divider = 0
        self.phase = 0
        self.phi1 = False
        self.phi2 = False
        self.phi2_ttl = False
        self.oscillator = False
        self.resin = True
        self.reset_output = True
        self.rdyin = False
        self.ready_output = True
        self.sync = False
        self.status_strobe = True
        self._sync_pending = False
        self._reset_observers: list[Callable[[bool], None]] = []
        self._ready_observers: list[Callable[[bool], None]] = []
        self.reset()

    @property
    def cpu_clock_hz(self) -> float:
        return self.crystal_hz / self.CRYSTAL_TO_CPU_DIVISOR

    @property
    def output_clock_hz(self) -> float:
        return self.cpu_clock_hz

    def add_reset_observer(self, callback: Callable[[bool], None]) -> None:
        self._reset_observers.append(callback)

    def add_ready_observer(self, callback: Callable[[bool], None]) -> None:
        self._ready_observers.append(callback)

    def set_resin(self, active: bool) -> None:
        active = bool(active)
        previous = self.reset_output
        self.resin = active
        self.reset_output = active
        if active:
            self.oscillator_divider = 0
            self.phase = 0
            self._set_clocks(False, False)
            self.status_strobe = False
        elif previous:
            self.status_strobe = True
        if self.reset_output != previous:
            for callback in tuple(self._reset_observers):
                callback(self.reset_output)

    def set_rdyin(self, active: bool) -> None:
        self.rdyin = bool(active)

    def set_sync(self, active: bool) -> None:
        active = bool(active)
        if active and not self.sync:
            self._sync_pending = True
        self.sync = active

    def _set_clocks(self, phi1: bool, phi2: bool) -> None:
        if phi1 and phi2:
            raise ValueError("8224 phi1 and phi2 must not overlap")
        self.phi1 = bool(phi1)
        self.phi2 = bool(phi2)
        self.phi2_ttl = self.phi2

    def oscillator_tick(self) -> dict[str, bool | int]:
        """Advance one oscillator tick and return the logical pin state."""
        if self.resin:
            self.status_strobe = False
            return self.outputs()

        position = self.oscillator_divider
        self.phase = position
        self.oscillator = True

        # The 8224 divides the crystal by nine.  These logical windows retain
        # the required non-overlap and two-phase relationship without claiming
        # exact analog pulse widths.
        self._set_clocks(position in (0, 1, 2), position in (5, 6, 7))

        if self._sync_pending and position == 0:
            self.status_strobe = False
            self._sync_pending = False
        elif position == 1:
            self.status_strobe = True
        elif not self.sync and position == 0:
            self.status_strobe = True

        # READY is sampled through the 8224's synchronizing flip-flop.
        if position == 8:
            previous = self.ready_output
            self.ready_output = not self.rdyin
            if self.ready_output != previous:
                for callback in tuple(self._ready_observers):
                    callback(self.ready_output)

        self.oscillator_divider = (position + 1) % self.CRYSTAL_TO_CPU_DIVISOR
        self.oscillator = False
        return self.outputs()

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("8224 cycles must not be negative")
        for _ in range(cycles * self.CRYSTAL_TO_CPU_DIVISOR):
            self.oscillator_tick()

    def outputs(self) -> dict[str, bool | int]:
        return {
            "phi1": self.phi1,
            "phi2": self.phi2,
            "phi2_ttl": self.phi2_ttl,
            "oscillator": self.oscillator,
            "reset": self.reset_output,
            "ready": self.ready_output,
            "status_strobe": self.status_strobe,
            "phase": self.phase,
            "divider": self.oscillator_divider,
        }

    def peek(self, selector: int = 0) -> int:
        values = (
            self.crystal_hz,
            int(self.cpu_clock_hz),
            self.oscillator_divider,
            self.phase,
            int(self.phi1),
            int(self.phi2),
            int(self.phi2_ttl),
            int(self.reset_output),
            int(self.ready_output),
            int(self.status_strobe),
        )
        selector = int(selector)
        if not 0 <= selector < len(values):
            raise ValueError("8224 peek selector must be 0..9")
        return values[selector]

    def reset(self) -> None:
        self.oscillator_divider = 0
        self.phase = 0
        self._set_clocks(False, False)
        self.oscillator = False
        self.resin = True
        self.reset_output = True
        self.rdyin = False
        self.ready_output = True
        self.sync = False
        self.status_strobe = False
        self._sync_pending = False

    def save_state(self) -> dict[str, Any]:
        return {
            "crystal_hz": self.crystal_hz,
            "oscillator_divider": self.oscillator_divider,
            "phase": self.phase,
            "phi1": self.phi1,
            "phi2": self.phi2,
            "phi2_ttl": self.phi2_ttl,
            "oscillator": self.oscillator,
            "resin": self.resin,
            "reset_output": self.reset_output,
            "rdyin": self.rdyin,
            "ready_output": self.ready_output,
            "sync": self.sync,
            "status_strobe": self.status_strobe,
            "sync_pending": self._sync_pending,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.crystal_hz = int(state["crystal_hz"])
        if self.crystal_hz <= 0:
            raise ValueError("8224 crystal_hz must be positive")
        self.oscillator_divider = int(state["oscillator_divider"]) % self.CRYSTAL_TO_CPU_DIVISOR
        self.phase = int(state["phase"]) % self.CRYSTAL_TO_CPU_DIVISOR
        self.phi1 = bool(state["phi1"])
        self.phi2 = bool(state["phi2"])
        self.phi2_ttl = bool(state["phi2_ttl"])
        self.oscillator = bool(state["oscillator"])
        self.resin = bool(state["resin"])
        self.reset_output = bool(state["reset_output"])
        self.rdyin = bool(state["rdyin"])
        self.ready_output = bool(state["ready_output"])
        self.sync = bool(state["sync"])
        self.status_strobe = bool(state["status_strobe"])
        self._sync_pending = bool(state.get("sync_pending", False))
