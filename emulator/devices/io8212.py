# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8212(Device):
    """Intel 8212 eight-bit input/output port.

    The 8212 is modeled at its pin/control boundary rather than as a generic
    CPU I/O register.  This preserves its selectable input/output, tri-state
    output, strobe, clear, and service-request behavior without inventing a
    machine-specific port mapping.
    """

    name = "intel-8212"

    def __init__(self) -> None:
        self.data_latch = 0
        self.data_input = 0
        self.ds1 = True
        self.ds2 = False
        self.md = False
        self.stb = True
        self._sr = True
        self._output_observers: list[Callable[[int], None]] = []
        self._interrupt_observers: list[Callable[[bool], None]] = []

    @property
    def selected(self) -> bool:
        """Return the active-low/active-high DS1/DS2 selection state."""
        return not self.ds1 and self.ds2

    @property
    def service_request(self) -> bool:
        """Return the internal service-request flip-flop state."""
        return self._sr

    @property
    def interrupt(self) -> bool:
        """Return INT as a logical level; True means active low asserted."""
        return self.selected and not self._sr

    @property
    def output_enabled(self) -> bool:
        """Return whether the three-state output buffer is enabled."""
        return self.md or self.selected

    @property
    def data_output(self) -> int | None:
        """Return driven output data, or None for the three-state condition."""
        if not self.output_enabled:
            return None
        return self.data_latch

    def add_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._output_observers:
            self._output_observers.append(observer)

    def remove_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._output_observers:
            self._output_observers.remove(observer)

    def add_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def remove_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer in self._interrupt_observers:
            self._interrupt_observers.remove(observer)

    def _notify_interrupt(self, previous: bool) -> None:
        current = self.interrupt
        if current == previous:
            return
        for observer in tuple(self._interrupt_observers):
            observer(current)

    def set_device_select(self, ds1: bool, ds2: bool) -> None:
        """Set DS1/DS2 and apply selection-triggered latch/SR behavior."""
        previous_interrupt = self.interrupt
        previous_selected = self.selected
        self.ds1 = bool(ds1)
        self.ds2 = bool(ds2)
        if self.selected and not previous_selected:
            self._sr = True
            if self.md:
                self.data_latch = self.data_input
                self._notify_output()
        self._notify_interrupt(previous_interrupt)

    def set_mode(self, output: bool) -> None:
        """Set MD: True selects output mode, False selects input mode."""
        previous_interrupt = self.interrupt
        self.md = bool(output)
        self._notify_interrupt(previous_interrupt)

    def write_data(self, value: int) -> None:
        """Present a byte on D0-D7; latch timing is controlled by MD/STB."""
        self.data_input = value & 0xFF
        if not self.md and self.stb:
            self.data_latch = self.data_input
            self._notify_output()

    def read_data(self) -> int | None:
        """Read the externally visible D0-D7 value."""
        return self.data_output

    def set_strobe(self, level: bool) -> None:
        """Set STB; a falling edge latches input data and clears SR."""
        previous_interrupt = self.interrupt
        level = bool(level)
        falling = self.stb and not level
        self.stb = level
        if falling:
            if not self.md:
                self.data_latch = self.data_input
                self._notify_output()
            self._sr = False
        self._notify_interrupt(previous_interrupt)

    def clear(self) -> None:
        """Assert the active-low CLR input."""
        previous_interrupt = self.interrupt
        self.data_latch = 0
        self._sr = True
        self._notify_output()
        self._notify_interrupt(previous_interrupt)

    def _notify_output(self) -> None:
        value = self.data_output
        if value is None:
            return
        for observer in tuple(self._output_observers):
            observer(value)

    def reset(self) -> None:
        self.data_latch = 0
        self.data_input = 0
        self.ds1 = True
        self.ds2 = False
        self.md = False
        self.stb = True
        self._sr = True

    def save_state(self) -> dict[str, Any]:
        return {
            "data_latch": self.data_latch,
            "data_input": self.data_input,
            "ds1": self.ds1,
            "ds2": self.ds2,
            "md": self.md,
            "stb": self.stb,
            "sr": self._sr,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.data_latch = int(state.get("data_latch", 0)) & 0xFF
        self.data_input = int(state.get("data_input", 0)) & 0xFF
        self.ds1 = bool(state.get("ds1", True))
        self.ds2 = bool(state.get("ds2", False))
        self.md = bool(state.get("md", False))
        self.stb = bool(state.get("stb", True))
        self._sr = bool(state.get("sr", True))
