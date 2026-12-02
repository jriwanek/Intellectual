# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class _Intel828x(Device):
    """Logical Intel 8282/8283 8-bit transparent octal latch.

    STB is active high and transparent while high; the input value is latched
    on the high-to-low transition. OE is active low and controls the 3-state
    output buffer. The 8283 is the inverting-output version.
    """

    invert = False
    name = "intel-828x"

    # Intel 8282/8283 AC characteristics at VCC=5 V +/-5%,
    # TA=0..70 C, CL=300 pF. Values are maximums unless noted.
    @property
    def timing_parameters(self) -> dict[str, int]:
        return {
            "input_to_output_max": 25 if self.invert else 35,
            "strobe_to_output_max": 45 if self.invert else 55,
            "output_disable_max": 25,
            "output_enable_min": 10,
            "output_enable_max": 50,
            "input_setup_to_strobe_min": 0,
            "input_hold_after_strobe_min": 25,
            "strobe_high_min": 15,
        }

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.data_input = 0
        self.latched_data = 0
        self.stb = False
        self.oe = True
        self._previous_stb = False
        self._outputs: int | None = None
        self._update_outputs()

    def set_inputs(
        self, data: int | None = None, *, stb: bool | None = None, oe: bool | None = None
    ) -> int | None:
        if data is not None:
            data = int(data)
            if not 0 <= data <= 0xFF:
                raise ValueError(f"{self.name} data must be 0..255")
            self.data_input = data
        if stb is not None:
            self.set_strobe(stb)
        if oe is not None:
            self.oe = bool(oe)
            self._update_outputs()
        elif data is not None and self.stb:
            self.latched_data = self.data_input
            self._update_outputs()
        return self.outputs

    def set_strobe(self, level: bool) -> int | None:
        level = bool(level)
        if level:
            self.stb = True
            self.latched_data = self.data_input
        else:
            if self.stb and not level:
                self.latched_data = self.data_input
            self.stb = False
        self._previous_stb = self.stb
        self._update_outputs()
        return self.outputs

    def strobe_high(self) -> int | None:
        return self.set_strobe(True)

    def strobe_low(self) -> int | None:
        return self.set_strobe(False)

    def set_output_enable(self, level: bool) -> int | None:
        self.oe = bool(level)
        self._update_outputs()
        return self.outputs

    @property
    def outputs(self) -> int | None:
        return self._outputs

    @property
    def output_enabled(self) -> bool:
        return not self.oe

    def _update_outputs(self) -> None:
        if self.oe:
            self._outputs = None
        else:
            self._outputs = self.latched_data ^ (0xFF if self.invert else 0)

    def drive(self, data: int) -> int | None:
        return self.set_inputs(data)

    def apply_ale(self, data: int, ale: bool, *, oe: bool | None = None) -> int | None:
        """Apply an 8086 ALE/data-bus phase to the latch.

        Intel documents the 8282/8283 for 8086 systems.  During the active
        ALE interval STB is high and the latch is transparent; the trailing
        edge of ALE is therefore the latch boundary.  ``data`` is the local
        bus value for the current phase.
        """
        if not 0 <= int(data) <= 0xFF:
            raise ValueError(f"{self.name} data must be 0..255")
        if oe is not None:
            self.oe = bool(oe)
        self.data_input = int(data)
        self.set_strobe(bool(ale))
        if not ale:
            self.latched_data = self.data_input
            self._update_outputs()
        return self.outputs

    def peek(self, selector: int = 0) -> int:
        if selector == 0:
            return self.latched_data
        if selector == 1:
            return self.data_input
        if selector == 2:
            return 0xFF if self.outputs is None else self.outputs
        if selector == 3:
            return int(self.stb)
        if selector == 4:
            return int(self.oe)
        raise ValueError(f"{self.name} peek selector must be 0..4")

    def save_state(self) -> dict[str, Any]:
        return {
            "data_input": self.data_input,
            "latched_data": self.latched_data,
            "stb": self.stb,
            "oe": self.oe,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for key in ("data_input", "latched_data"):
            value = int(state[key])
            if not 0 <= value <= 0xFF:
                raise ValueError(f"{self.name} saved {key} must be 0..255")
            setattr(self, key, value)
        self.stb = bool(state.get("stb", False))
        self.oe = bool(state.get("oe", True))
        self._previous_stb = self.stb
        self._update_outputs()


class Intel8282(_Intel828x):
    """Intel 8282 non-inverting octal latch with 3-state outputs."""

    name = "intel-8282"
    invert = False


class Intel8283(_Intel828x):
    """Intel 8283 inverting octal latch with 3-state outputs."""

    name = "intel-8283"
    invert = True
