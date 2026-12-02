# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device


class Intel8205(Device):
    """Intel 8205 high-speed one-of-eight binary decoder.

    A0-A2 select one of eight active-low outputs when the device is enabled.
    E1 and E2 are active low; E3 is active high.  The logical enable condition
    is therefore ``not E1 and not E2 and E3``.  This model represents the
    externally useful combinational pin behavior and does not claim to model
    the specified propagation delay or transistor-level Schottky circuitry.
    """

    name = "intel-8205"

    def __init__(
        self, *, address: int = 0, e1: bool = True, e2: bool = True, e3: bool = False
    ) -> None:
        self.address = 0
        self.e1 = True
        self.e2 = True
        self.e3 = False
        self.set_address(address)
        self.set_enable(e1, e2, e3)

    @property
    def enabled(self) -> bool:
        """Return the active decoder-enable condition."""
        return not self.e1 and not self.e2 and self.e3

    @property
    def outputs(self) -> tuple[int, ...]:
        """Return O0-O7 as logic levels, with the selected output low."""
        if not self.enabled:
            return (1,) * 8
        result = [1] * 8
        result[self.address] = 0
        return tuple(result)

    def output(self, index: int) -> int:
        """Return one decoded output level, 0 for asserted and 1 for idle."""
        if not 0 <= index < 8:
            raise ValueError("decoder output index must be 0..7")
        return self.outputs[index]

    def set_address(self, address: int) -> None:
        """Set A0-A2 as a three-bit binary value; A0 is the least significant bit."""
        address = int(address)
        if not 0 <= address < 8:
            raise ValueError("decoder address must be 0..7")
        self.address = address

    def set_address_inputs(self, a0: bool, a1: bool, a2: bool) -> None:
        """Set the three address input pins explicitly."""
        self.address = int(bool(a0)) | (int(bool(a1)) << 1) | (int(bool(a2)) << 2)

    def set_enable(self, e1: bool, e2: bool, e3: bool) -> None:
        """Set the three enable input pin levels."""
        self.e1 = bool(e1)
        self.e2 = bool(e2)
        self.e3 = bool(e3)

    def peek(self, port: int = 0) -> int:
        """Inspect O0-O7 without consuming or changing device state."""
        return self.output(port)

    def reset(self) -> None:
        self.address = 0
        self.e1 = True
        self.e2 = True
        self.e3 = False

    def save_state(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "e1": self.e1,
            "e2": self.e2,
            "e3": self.e3,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.set_address(int(state.get("address", 0)))
        self.set_enable(
            bool(state.get("e1", True)),
            bool(state.get("e2", True)),
            bool(state.get("e3", False)),
        )
