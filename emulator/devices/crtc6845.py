# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device


class MotorolaMC6845(Device):
    """Logical Motorola MC6845 CRT controller.

    The model exposes the documented 19-register interface and the externally
    visible character-clock timing/address-generation boundary.  It does not
    attempt to model analog CRT waveforms or a particular computer's memory
    bus wiring.
    """

    name = "motorola-mc6845"

    ADDRESS_REGISTER = 0x00
    HORIZONTAL_TOTAL = 0x00
    HORIZONTAL_DISPLAYED = 0x01
    HORIZONTAL_SYNC_POSITION = 0x02
    SYNC_WIDTH = 0x03
    VERTICAL_TOTAL = 0x04
    VERTICAL_TOTAL_ADJUST = 0x05
    VERTICAL_DISPLAYED = 0x06
    VERTICAL_SYNC_POSITION = 0x07
    INTERLACE_MODE = 0x08
    MAX_SCAN_LINE = 0x09
    CURSOR_START = 0x0A
    CURSOR_END = 0x0B
    START_ADDRESS_HIGH = 0x0C
    START_ADDRESS_LOW = 0x0D
    CURSOR_ADDRESS_HIGH = 0x0E
    CURSOR_ADDRESS_LOW = 0x0F
    LIGHT_PEN_HIGH = 0x10
    LIGHT_PEN_LOW = 0x11

    _WRITE_MASKS = (
        0xFF,
        0xFF,
        0xFF,
        0x0F,
        0x7F,
        0x1F,
        0x7F,
        0x7F,
        0x03,
        0x1F,
        0x7F,
        0x1F,
        0x3F,
        0xFF,
        0x3F,
        0xFF,
        0x3F,
        0xFF,
    )
    _READABLE = {0x0E, 0x0F, 0x10, 0x11}

    def __init__(self) -> None:
        self.registers = [0] * 18
        self.address_register = 0
        self._memory_address = 0
        self._raster_address = 0
        self._horizontal_count = 0
        self._vertical_row = 0
        self._adjust_count = 0
        self._display_enabled = False
        self._hsync = False
        self._vsync = False
        self._cursor = False
        self.reset()

    @property
    def memory_address(self) -> int:
        return self._memory_address & 0x3FFF

    @property
    def raster_address(self) -> int:
        return self._raster_address & 0x1F

    @property
    def display_enabled(self) -> bool:
        return self._display_enabled

    @property
    def hsync(self) -> bool:
        return self._hsync

    @property
    def vsync(self) -> bool:
        return self._vsync

    @property
    def cursor_active(self) -> bool:
        return self._cursor

    @property
    def start_address(self) -> int:
        return ((self.registers[0x0C] & 0x3F) << 8) | self.registers[0x0D]

    @property
    def cursor_address(self) -> int:
        return ((self.registers[0x0E] & 0x3F) << 8) | self.registers[0x0F]

    @property
    def light_pen_address(self) -> int:
        return ((self.registers[0x10] & 0x3F) << 8) | self.registers[0x11]

    @property
    def horizontal_sync_width(self) -> int:
        return self.registers[0x03] & 0x0F

    @property
    def vertical_sync_width(self) -> int:
        # The original MC6845 has no programmable vertical-sync width.
        return 16

    def reset(self) -> None:
        self.registers = [0] * 18
        self.address_register = 0
        self._memory_address = 0
        self._raster_address = 0
        self._horizontal_count = 0
        self._vertical_row = 0
        self._adjust_count = 0
        self._display_enabled = False
        self._hsync = False
        self._vsync = False
        self._cursor = False

    def select_register(self, register: int) -> None:
        self.address_register = register & 0x1F

    def write_register(self, register: int, value: int) -> None:
        register &= 0x1F
        if register >= 18:
            return
        self.registers[register] = value & self._WRITE_MASKS[register]
        if register in (0x0C, 0x0D) and not self._horizontal_count and not self._vertical_row:
            self._memory_address = self.start_address

    def read_register(self, register: int | None = None) -> int:
        register = self.address_register if register is None else (register & 0x1F)
        if register >= 18 or register not in self._READABLE:
            return 0
        return self.registers[register]

    def write(self, register: int, value: int | None = None) -> None:
        """Write either the address register or the currently selected register."""
        if value is None:
            self.select_register(register)
        else:
            self.write_register(register, value)

    def read(self, register: int | None = None) -> int:
        return self.read_register(register)

    def peek(self, port: int = 0) -> int:
        return self.read_register(port)

    def light_pen_strobe(self) -> None:
        self.registers[0x10] = (self._memory_address >> 8) & 0x3F
        self.registers[0x11] = self._memory_address & 0xFF

    def _update_outputs(self) -> None:
        self._display_enabled = (
            self._horizontal_count < self.registers[0x01]
            and self._vertical_row < self.registers[0x06]
        )
        self._hsync = self._horizontal_count >= self.registers[0x02]
        hwidth = self.horizontal_sync_width
        if hwidth and self._horizontal_count >= self.registers[0x02] + hwidth:
            self._hsync = False
        self._vsync = False
        vpos = self.registers[0x07]
        if self._vertical_row >= vpos and self._vertical_row < vpos + self.vertical_sync_width:
            self._vsync = self.vertical_sync_width != 0
        cursor_row = self._raster_address
        cursor_start = self.registers[0x0A] & 0x1F
        cursor_end = self.registers[0x0B] & 0x1F
        self._cursor = (
            self._memory_address == self.cursor_address and cursor_start <= cursor_row <= cursor_end
        )

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for _ in range(cycles):
            self._update_outputs()
            self._horizontal_count += 1
            total = self.registers[0x00] + 1
            if total <= 0 or self._horizontal_count < total:
                if self._display_enabled:
                    self._memory_address = (self._memory_address + 1) & 0x3FFF
                continue

            self._horizontal_count = 0
            max_raster = self.registers[0x09] + 1
            self._raster_address += 1
            if self._raster_address < max_raster:
                continue

            self._raster_address = 0
            self._vertical_row += 1
            vertical_total = self.registers[0x04] + 1
            if self._vertical_row < vertical_total:
                self._memory_address = self.start_address
                continue

            if self._adjust_count < self.registers[0x05]:
                self._adjust_count += 1
                self._memory_address = self.start_address
                continue

            self._adjust_count = 0
            self._vertical_row = 0
            self._memory_address = self.start_address

    def save_state(self) -> dict[str, Any]:
        return {
            "registers": list(self.registers),
            "address_register": self.address_register,
            "memory_address": self._memory_address,
            "raster_address": self._raster_address,
            "horizontal_count": self._horizontal_count,
            "vertical_row": self._vertical_row,
            "adjust_count": self._adjust_count,
            "display_enabled": self._display_enabled,
            "hsync": self._hsync,
            "vsync": self._vsync,
            "cursor": self._cursor,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        registers = state.get("registers")
        if not isinstance(registers, list) or len(registers) != 18:
            raise ValueError("invalid MC6845 register state")
        self.registers = [int(v) & mask for v, mask in zip(registers, self._WRITE_MASKS)]
        self.address_register = int(state.get("address_register", 0)) & 0x1F
        self._memory_address = int(state.get("memory_address", self.start_address)) & 0x3FFF
        self._raster_address = int(state.get("raster_address", 0)) & 0x1F
        self._horizontal_count = int(state.get("horizontal_count", 0))
        self._vertical_row = int(state.get("vertical_row", 0))
        self._adjust_count = int(state.get("adjust_count", 0))
        self._display_enabled = bool(state.get("display_enabled", False))
        self._hsync = bool(state.get("hsync", False))
        self._vsync = bool(state.get("vsync", False))
        self._cursor = bool(state.get("cursor", False))


class MotorolaMC6545(MotorolaMC6845):
    """MC6545 logical CRTC boundary; documented differences remain target-specific."""

    name = "motorola-mc6545"


class MotorolaMC6845_1(MotorolaMC6845):
    """Motorola MC6845-1 / Type-1 CRTC.

    Type-1 silicon adds programmable vertical-sync width in R3 and one-character
    cursor/display-enable output skew controls in R8.
    """

    name = "motorola-mc6845-1"
    _WRITE_MASKS = (
        MotorolaMC6845._WRITE_MASKS[:3]
        + (0xFF,)
        + MotorolaMC6845._WRITE_MASKS[4:8]
        + (0x33,)
        + MotorolaMC6845._WRITE_MASKS[9:]
    )

    @property
    def vertical_sync_width(self) -> int:
        width = (self.registers[0x03] >> 4) & 0x0F
        return 16 if width == 0 else width

    @property
    def display_enable_skew(self) -> int:
        return 1 if self.registers[0x08] & 0x10 else 0

    @property
    def cursor_skew(self) -> int:
        return 1 if self.registers[0x08] & 0x20 else 0

    def _update_outputs(self) -> None:
        display_count = self._horizontal_count - self.display_enable_skew
        self._display_enabled = (
            display_count >= 0
            and display_count < self.registers[0x01]
            and self._vertical_row < self.registers[0x06]
        )
        self._hsync = self._horizontal_count >= self.registers[0x02]
        hwidth = self.horizontal_sync_width
        if hwidth and self._horizontal_count >= self.registers[0x02] + hwidth:
            self._hsync = False
        self._vsync = False
        vpos = self.registers[0x07]
        if vpos <= self._vertical_row < vpos + self.vertical_sync_width:
            self._vsync = self.vertical_sync_width != 0
        cursor_row = self._raster_address
        cursor_start = self.registers[0x0A] & 0x1F
        cursor_end = self.registers[0x0B] & 0x1F
        cursor_count = self._horizontal_count - self.cursor_skew
        self._cursor = (
            cursor_count >= 0
            and self._memory_address == self.cursor_address
            and cursor_start <= cursor_row <= cursor_end
        )


class HitachiHD6845R(MotorolaMC6845):
    """Hitachi HD6845R/HD46505R, the MC6845-compatible variant."""

    name = "hitachi-hd6845r"
    bus_clock_hz = 1_000_000
    display_clock_hz_max = 3_000_000
    readable_start_address = False
    programmable_vertical_sync_width = False

    @property
    def vertical_sync_width(self) -> int:
        return 16


class HitachiHD6845S(HitachiHD6845R):
    """Hitachi HD6845S/HD46505S enhanced CRTC variant."""

    name = "hitachi-hd6845s"
    _WRITE_MASKS = MotorolaMC6845_1._WRITE_MASKS
    display_clock_hz_max = 3_700_000
    readable_start_address = True
    programmable_vertical_sync_width = True

    @property
    def vertical_sync_width(self) -> int:
        width = (self.registers[0x03] >> 4) & 0x0F
        return 16 if width == 0 else width

    def read_register(self, register: int | None = None) -> int:
        register = self.address_register if register is None else (register & 0x1F)
        if register in (0x0C, 0x0D):
            return self.registers[register]
        return super().read_register(register)


class HitachiHD46505(HitachiHD6845R):
    """Hitachi HD46505R-compatible part-number identity."""

    name = "hitachi-hd46505"


class HitachiHD46505R(HitachiHD6845R):
    """Explicit Hitachi HD46505R identity."""

    name = "hitachi-hd46505r"


class HitachiHD46505S(HitachiHD6845S):
    """Explicit Hitachi HD46505S enhanced identity."""

    name = "hitachi-hd46505s"


class HitachiHD68A45R(HitachiHD6845R):
    """Hitachi HD68A45R 1.5 MHz bus-speed grade."""

    name = "hitachi-hd68a45r"
    bus_clock_hz = 1_500_000


class HitachiHD68B45R(HitachiHD6845R):
    """Hitachi HD68B45R 2.0 MHz bus-speed grade."""

    name = "hitachi-hd68b45r"
    bus_clock_hz = 2_000_000


class HitachiHD68A45S(HitachiHD6845S):
    """Hitachi HD68A45S 1.5 MHz bus-speed grade."""

    name = "hitachi-hd68a45s"
    bus_clock_hz = 1_500_000


class HitachiHD68B45S(HitachiHD6845S):
    """Hitachi HD68B45S 2.0 MHz bus-speed grade."""

    name = "hitachi-hd68b45s"
    bus_clock_hz = 2_000_000
