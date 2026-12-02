# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device


class Intel8216(Device):
    """Intel 8216 four-bit non-inverting bidirectional bus driver.

    The 8216 has separate DI and DO pins on the device side and a shared
    bidirectional DB bus on the system side.  CS is active low and DIEN selects
    the direction when the device is enabled:

    * CS=0, DIEN=0: DI -> DB; DO is high impedance.
    * CS=0, DIEN=1: DB -> DO; DB is high impedance from this device.
    * CS=1: both driven sides are high impedance.

    This is a logical pin-boundary model.  It does not model propagation delay,
    output current, voltage levels, or analog bus contention.
    """

    name = "intel-8216"

    def __init__(
        self, *, data_input: int = 0, bus_input: int = 0, dien: bool = False, cs: bool = True
    ) -> None:
        self.data_input = 0
        self.bus_input = 0
        self.dien = False
        self.cs = True
        self.set_data_input(data_input)
        self.set_bus_input(bus_input)
        self.set_controls(dien=dien, cs=cs)

    @property
    def enabled(self) -> bool:
        """Return whether CS selects the device."""
        return not self.cs

    @property
    def db_output(self) -> int | None:
        """Return DB0-DB3 drive value, or None for high impedance."""
        if not self.enabled or self.dien:
            return None
        return self.data_input

    @property
    def do_output(self) -> int | None:
        """Return DO0-DO3 drive value, or None for high impedance."""
        if not self.enabled or not self.dien:
            return None
        return self.bus_input

    def set_data_input(self, value: int) -> None:
        """Set the four DI input pins as a packed low-nibble value."""
        value = int(value)
        if not 0 <= value <= 0x0F:
            raise ValueError("8216 data input must be 0..15")
        self.data_input = value

    def set_bus_input(self, value: int) -> None:
        """Present a four-bit value on the external bidirectional DB pins."""
        value = int(value)
        if not 0 <= value <= 0x0F:
            raise ValueError("8216 bus input must be 0..15")
        self.bus_input = value

    def set_controls(self, *, dien: bool | None = None, cs: bool | None = None) -> None:
        """Set the DIEN direction-control and active-low CS input levels."""
        if dien is not None:
            self.dien = bool(dien)
        if cs is not None:
            self.cs = bool(cs)

    def set_dien(self, level: bool) -> None:
        """Set the DIEN direction-control input."""
        self.dien = bool(level)

    def set_cs(self, level: bool) -> None:
        """Set the active-low CS input."""
        self.cs = bool(level)

    def peek(self, port: int = 0) -> int | None:
        """Inspect a driven pin group without changing device state.

        ``port=0`` selects the DB output side and ``port=1`` selects the DO
        output side.  ``None`` represents the high-impedance condition.
        """
        if port == 0:
            return self.db_output
        if port == 1:
            return self.do_output
        raise ValueError("8216 peek port must be 0 (DB) or 1 (DO)")

    def reset(self) -> None:
        self.data_input = 0
        self.bus_input = 0
        self.dien = False
        self.cs = True

    def save_state(self) -> dict[str, Any]:
        return {
            "data_input": self.data_input,
            "bus_input": self.bus_input,
            "dien": self.dien,
            "cs": self.cs,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.set_data_input(int(state.get("data_input", 0)))
        self.set_bus_input(int(state.get("bus_input", 0)))
        self.set_controls(
            dien=bool(state.get("dien", False)),
            cs=bool(state.get("cs", True)),
        )
