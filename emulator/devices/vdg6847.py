# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from emulator.devices.device import Device


@dataclass(frozen=True)
class MC6847Mode:
    name: str
    width: int
    height: int
    colors: int
    memory_bytes: int
    bits_per_pixel: int
    pixels_per_byte: int
    row_scale: int


@dataclass(frozen=True)
class MC6847VideoLevel:
    """Documented MC6847 analog Y, R-Y (phiA), and B-Y (phiB) voltage levels."""

    name: str
    y: float
    r_y: float
    b_y: float


# Motorola MC6847 datasheet Table (Video Output Levels, p. 317):
# Y: Black=0.72V, White Low=0.65V, White Medium=0.54V, White High=0.42V.
# phiA (R-Y) and phiB (B-Y): Output Low=1.0V, Reference=1.5V, Output High=2.0V.
MC6847_PALETTE: dict[str, MC6847VideoLevel] = {
    "black": MC6847VideoLevel("black", 0.72, 1.5, 1.5),
    "green": MC6847VideoLevel("green", 0.54, 1.0, 1.0),
    "yellow": MC6847VideoLevel("yellow", 0.65, 1.5, 1.0),
    "blue": MC6847VideoLevel("blue", 0.42, 1.5, 2.0),
    "red": MC6847VideoLevel("red", 0.42, 2.0, 1.5),
    "buff": MC6847VideoLevel("buff", 0.65, 1.5, 1.5),
    "cyan": MC6847VideoLevel("cyan", 0.54, 1.0, 1.5),
    "magenta": MC6847VideoLevel("magenta", 0.54, 2.0, 2.0),
    "orange": MC6847VideoLevel("orange", 0.54, 2.0, 1.0),
    "dark_green": MC6847VideoLevel("dark_green", 0.72, 1.0, 1.0),
    "dark_orange": MC6847VideoLevel("dark_orange", 0.72, 2.0, 1.0),
}

SG_COLORS: tuple[str, ...] = (
    "green",
    "yellow",
    "blue",
    "red",
    "buff",
    "cyan",
    "magenta",
    "orange",
)

# Standard 64-character 5x7 internal ROM (codes 0x00-0x3F: @, A-Z, [, \, ], ^, _, space, !-?).
# Each entry holds 7 rows of 5-bit MSB-first pixel masks.
INTERNAL_CHAR_ROM: dict[int, tuple[int, int, int, int, int, int, int]] = {
    0x00: (0b01110, 0b10001, 0b10111, 0b10101, 0b10111, 0b10000, 0b01110),  # @
    0x01: (0b00100, 0b01010, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001),  # A
    0x02: (0b11110, 0b10001, 0b10001, 0b11110, 0b10001, 0b10001, 0b11110),  # B
    0x03: (0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110),  # C
    0x04: (0b11100, 0b10010, 0b10001, 0b10001, 0b10001, 0b10010, 0b11100),  # D
    0x05: (0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111),  # E
    0x06: (0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000),  # F
    0x07: (0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01111),  # G
    0x08: (0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001),  # H
    0x09: (0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110),  # I
    0x0A: (0b00111, 0b00010, 0b00010, 0b00010, 0b00010, 0b10010, 0b01100),  # J
    0x0B: (0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001),  # K
    0x0C: (0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111),  # L
    0x0D: (0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001),  # M
    0x0E: (0b10001, 0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001),  # N
    0x0F: (0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110),  # O
    0x10: (0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000),  # P
    0x11: (0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101),  # Q
    0x12: (0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001),  # R
    0x13: (0b01111, 0b10000, 0b10000, 0b01110, 0b00001, 0b00001, 0b11110),  # S
    0x14: (0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100),  # T
    0x15: (0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110),  # U
    0x16: (0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100),  # V
    0x17: (0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b11011, 0b10001),  # W
    0x18: (0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001),  # X
    0x19: (0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100),  # Y
    0x1A: (0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111),  # Z
    0x1B: (0b01110, 0b01000, 0b01000, 0b01000, 0b01000, 0b01000, 0b01110),  # [
    0x1C: (0b00000, 0b10000, 0b01000, 0b00100, 0b00010, 0b00001, 0b00000),  # backslash
    0x1D: (0b01110, 0b00010, 0b00010, 0b00010, 0b00010, 0b00010, 0b01110),  # ]
    0x1E: (0b00100, 0b01110, 0b10101, 0b00100, 0b00100, 0b00100, 0b00100),  # up arrow
    0x1F: (0b00000, 0b00100, 0b01000, 0b11111, 0b01000, 0b00100, 0b00000),  # left arrow
    0x20: (0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b00000),  # space
    0x21: (0b00100, 0b00100, 0b00100, 0b00100, 0b00000, 0b00000, 0b00100),  # !
    0x22: (0b01010, 0b01010, 0b01010, 0b00000, 0b00000, 0b00000, 0b00000),  # "
    0x23: (0b01010, 0b01010, 0b11111, 0b01010, 0b11111, 0b01010, 0b01010),  # #
    0x24: (0b00100, 0b01111, 0b10100, 0b01110, 0b00101, 0b11110, 0b00100),  # $
    0x25: (0b11000, 0b11001, 0b00010, 0b00100, 0b01000, 0b10011, 0b00011),  # %
    0x26: (0b01100, 0b10010, 0b10100, 0b01000, 0b10101, 0b10010, 0b01101),  # &
    0x27: (0b00100, 0b00100, 0b01000, 0b00000, 0b00000, 0b00000, 0b00000),  # '
    0x28: (0b00010, 0b00100, 0b01000, 0b01000, 0b01000, 0b00100, 0b00010),  # (
    0x29: (0b01000, 0b00100, 0b00010, 0b00010, 0b00010, 0b00100, 0b01000),  # )
    0x2A: (0b00000, 0b00100, 0b10101, 0b01110, 0b10101, 0b00100, 0b00000),  # *
    0x2B: (0b00000, 0b00100, 0b00100, 0b11111, 0b00100, 0b00100, 0b00000),  # +
    0x2C: (0b00000, 0b00000, 0b00000, 0b00000, 0b00100, 0b00100, 0b01000),  # ,
    0x2D: (0b00000, 0b00000, 0b00000, 0b11111, 0b00000, 0b00000, 0b00000),  # -
    0x2E: (0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b01100, 0b01100),  # .
    0x2F: (0b00000, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b00000),  # /
    0x30: (0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110),  # 0
    0x31: (0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110),  # 1
    0x32: (0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0b01000, 0b11111),  # 2
    0x33: (0b11111, 0b00010, 0b00100, 0b00010, 0b00001, 0b10001, 0b01110),  # 3
    0x34: (0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010),  # 4
    0x35: (0b11111, 0b10000, 0b11110, 0b00001, 0b00001, 0b10001, 0b01110),  # 5
    0x36: (0b00110, 0b01000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110),  # 6
    0x37: (0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000),  # 7
    0x38: (0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110),  # 8
    0x39: (0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00010, 0b01100),  # 9
    0x3A: (0b00000, 0b01100, 0b01100, 0b00000, 0b01100, 0b01100, 0b00000),  # :
    0x3B: (0b00000, 0b01100, 0b01100, 0b00000, 0b01100, 0b01100, 0b01000),  # ;
    0x3C: (0b00010, 0b00100, 0b01000, 0b10000, 0b01000, 0b00100, 0b00010),  # <
    0x3D: (0b00000, 0b00000, 0b11111, 0b00000, 0b11111, 0b00000, 0b00000),  # =
    0x3E: (0b01000, 0b00100, 0b00010, 0b00001, 0b00010, 0b00100, 0b01000),  # >
    0x3F: (0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0b00000, 0b00100),  # ?
}


class MotorolaMC6847(Device):
    """Logical Motorola MC6847/MC6847Y video display generator.

    Models the documented mode-select inputs, display-memory address boundary,
    internal 5x7 character generator, semigraphics pixel decoding (SG4/SG6),
    and the documented Y / R-Y / B-Y analog video-output level table.
    """

    CLOCK_HZ = 3_579_545
    SCANLINE_CLOCKS = 228
    FIELD_LINES = 262

    MODES = {
        "internal_alphanumeric": MC6847Mode("internal_alphanumeric", 256, 192, 2, 512, 1, 8, 12),
        "internal_alphanumeric_inverted": MC6847Mode(
            "internal_alphanumeric_inverted", 256, 192, 2, 512, 1, 8, 12
        ),
        "external_alphanumeric": MC6847Mode("external_alphanumeric", 256, 192, 2, 512, 1, 8, 12),
        "external_alphanumeric_inverted": MC6847Mode(
            "external_alphanumeric_inverted", 256, 192, 2, 512, 1, 8, 12
        ),
        "sg4": MC6847Mode("sg4", 64, 32, 8, 512, 2, 4, 6),
        "sg6": MC6847Mode("sg6", 64, 48, 8, 512, 2, 4, 4),
        "cg1": MC6847Mode("cg1", 64, 64, 4, 1024, 2, 4, 3),
        "rg1": MC6847Mode("rg1", 128, 64, 2, 1024, 1, 8, 3),
        "cg2": MC6847Mode("cg2", 128, 64, 4, 2048, 2, 4, 3),
        "rg2": MC6847Mode("rg2", 128, 96, 2, 1536, 1, 8, 2),
        "cg3": MC6847Mode("cg3", 128, 96, 4, 3072, 2, 4, 2),
        "rg3": MC6847Mode("rg3", 128, 192, 2, 3072, 1, 8, 1),
        "cg6": MC6847Mode("cg6", 128, 192, 4, 6144, 2, 4, 1),
        "rg6": MC6847Mode("rg6", 256, 192, 2, 6144, 1, 8, 1),
    }

    def __init__(
        self,
        *,
        interlace: bool = False,
        external_char_rom: Callable[[int, int], int] | None = None,
    ) -> None:
        self.interlace = bool(interlace)
        self.external_char_rom = external_char_rom
        self.a_g = False
        self.a_s = False
        self.int_ext = False
        self.invert = False
        self.gm2 = False
        self.gm1 = False
        self.gm0 = False
        self.css = False
        self.scanline = 0
        self.clock = 0
        self.field = 0
        self.memory_address = 0
        self.reset()

    @property
    def name(self) -> str:
        return "motorola-mc6847y" if self.interlace else "motorola-mc6847"

    @property
    def mode(self) -> MC6847Mode:
        if not self.a_g:
            if not self.a_s:
                if self.int_ext:
                    return self.MODES[
                        "external_alphanumeric_inverted" if self.invert else "external_alphanumeric"
                    ]
                return self.MODES[
                    "internal_alphanumeric_inverted" if self.invert else "internal_alphanumeric"
                ]
            return self.MODES["sg6" if self.int_ext else "sg4"]
        names = ("cg1", "rg1", "cg2", "rg2", "cg3", "rg3", "cg6", "rg6")
        return self.MODES[names[(int(self.gm2) << 2) | (int(self.gm1) << 1) | int(self.gm0)]]

    @property
    def display_enabled(self) -> bool:
        return 13 + 25 <= self.scanline < 13 + 25 + self.mode.height

    @property
    def hsync(self) -> bool:
        return 10 <= self.clock < 26

    @property
    def field_sync(self) -> bool:
        return self.scanline >= 205

    def configure(
        self,
        *,
        a_g: bool = False,
        a_s: bool = False,
        int_ext: bool = False,
        invert: bool = False,
        gm2: bool = False,
        gm1: bool = False,
        gm0: bool = False,
        css: bool = False,
    ) -> None:
        self.a_g = bool(a_g)
        self.a_s = bool(a_s)
        self.int_ext = bool(int_ext)
        self.invert = bool(invert)
        self.gm2 = bool(gm2)
        self.gm1 = bool(gm1)
        self.gm0 = bool(gm0)
        self.css = bool(css)
        self._update_memory_address()

    def display_address(self, x: int, y: int) -> int:
        mode = self.mode
        if not 0 <= x < mode.width or not 0 <= y < mode.height:
            raise ValueError("display coordinate outside active mode")
        if not self.a_g:
            return (y // 12) * 32 + (x // 8)
        row = y // mode.row_scale
        return row * (mode.width // mode.pixels_per_byte) + (x // mode.pixels_per_byte)

    def decode_byte(self, value: int) -> tuple[int, ...]:
        value &= 0xFF
        mode = self.mode
        if mode.bits_per_pixel == 1:
            return tuple((value >> bit) & 1 for bit in range(7, -1, -1))
        return tuple((value >> bit) & 0x03 for bit in range(6, -1, -2))

    @staticmethod
    def video_output(color_name: str) -> MC6847VideoLevel:
        if color_name not in MC6847_PALETTE:
            raise ValueError(f"unknown MC6847 color: {color_name}")
        return MC6847_PALETTE[color_name]

    def palette_for_mode(self) -> tuple[str, ...]:
        mode = self.mode
        if not self.a_g and not self.a_s:
            bg, fg = ("dark_orange", "orange") if self.css else ("dark_green", "green")
            return (fg, bg) if self.invert else (bg, fg)
        if mode.name == "sg4":
            return ("black",) + SG_COLORS
        if mode.name == "sg6":
            active = SG_COLORS[4:] if self.css else SG_COLORS[:4]
            return ("black",) + active
        if mode.colors == 4:
            return SG_COLORS[4:] if self.css else SG_COLORS[:4]
        return ("black", "buff" if self.css else "green")

    def decode_semigraphics4(self, value: int) -> tuple[tuple[str, str], tuple[str, str]]:
        value &= 0xFF
        fg = SG_COLORS[(value >> 4) & 0x07]
        return (
            (fg if (value & 0x08) else "black", fg if (value & 0x04) else "black"),
            (fg if (value & 0x02) else "black", fg if (value & 0x01) else "black"),
        )

    def decode_semigraphics6(
        self, value: int
    ) -> tuple[tuple[str, str], tuple[str, str], tuple[str, str]]:
        value &= 0xFF
        color_set = SG_COLORS[4:] if self.css else SG_COLORS[:4]
        fg = color_set[(value >> 6) & 0x03]
        return (
            (fg if (value & 0x20) else "black", fg if (value & 0x10) else "black"),
            (fg if (value & 0x08) else "black", fg if (value & 0x04) else "black"),
            (fg if (value & 0x02) else "black", fg if (value & 0x01) else "black"),
        )

    def character_row_bits(self, value: int, row: int) -> tuple[int, ...]:
        if not 0 <= row < 12:
            raise ValueError("character row must be in range 0..11")
        value &= 0xFF
        if self.int_ext and self.external_char_rom is not None:
            raw = self.external_char_rom(value, row) & 0xFF
            bits = tuple((raw >> bit) & 1 for bit in range(7, -1, -1))
        else:
            glyph = INTERNAL_CHAR_ROM[value & 0x3F]
            if 2 <= row < 9:
                mask = glyph[row - 2]
                bits = (
                    0,
                    (mask >> 4) & 1,
                    (mask >> 3) & 1,
                    (mask >> 2) & 1,
                    (mask >> 1) & 1,
                    mask & 1,
                    0,
                    0,
                )
            else:
                bits = (0, 0, 0, 0, 0, 0, 0, 0)
        if self.invert:
            return tuple(bit ^ 1 for bit in bits)
        return bits

    def render_byte_row(self, value: int, row: int) -> tuple[str, ...]:
        value &= 0xFF
        mode = self.mode
        palette = self.palette_for_mode()
        if not self.a_g and not self.a_s:
            bg, fg = palette
            return tuple(fg if bit else bg for bit in self.character_row_bits(value, row))
        if mode.name == "sg4":
            if not 0 <= row < 12:
                raise ValueError("semigraphics row must be in range 0..11")
            blocks = self.decode_semigraphics4(value)
            left, right = blocks[0 if row < 6 else 1]
            return (left,) * 4 + (right,) * 4
        if mode.name == "sg6":
            if not 0 <= row < 12:
                raise ValueError("semigraphics row must be in range 0..11")
            blocks = self.decode_semigraphics6(value)
            left, right = blocks[row // 4]
            return (left,) * 4 + (right,) * 4
        return tuple(palette[index] for index in self.decode_byte(value))

    def _update_memory_address(self) -> None:
        if not self.display_enabled:
            self.memory_address = 0
            return
        y = self.scanline - 13 - 25
        self.memory_address = self.display_address(0, y)

    def reset(self) -> None:
        self.scanline = 0
        self.clock = 0
        self.field = 0
        self.memory_address = 0

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for _ in range(cycles):
            self.clock += 1
            if self.clock >= self.SCANLINE_CLOCKS:
                self.clock = 0
                self.scanline += 1
                if self.scanline >= self.FIELD_LINES:
                    self.scanline = 0
                    self.field ^= 1
                self._update_memory_address()

    def save_state(self) -> dict[str, Any]:
        return {
            "interlace": self.interlace,
            "a_g": self.a_g,
            "a_s": self.a_s,
            "int_ext": self.int_ext,
            "invert": self.invert,
            "gm2": self.gm2,
            "gm1": self.gm1,
            "gm0": self.gm0,
            "css": self.css,
            "scanline": self.scanline,
            "clock": self.clock,
            "field": self.field,
            "memory_address": self.memory_address,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.interlace = bool(state.get("interlace", self.interlace))
        for key in ("a_g", "a_s", "int_ext", "invert", "gm2", "gm1", "gm0", "css"):
            setattr(self, key, bool(state.get(key, False)))
        self.scanline = int(state.get("scanline", 0)) % self.FIELD_LINES
        self.clock = int(state.get("clock", 0)) % self.SCANLINE_CLOCKS
        self.field = int(state.get("field", 0)) & 1
        self.memory_address = int(state.get("memory_address", 0)) & 0x1FFF


class MotorolaMC6847Y(MotorolaMC6847):
    """Interlaced NTSC variant of the Motorola MC6847 VDG."""

    def __init__(self) -> None:
        super().__init__(interlace=True)
