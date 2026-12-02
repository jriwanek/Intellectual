# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Callable

from emulator.devices.device import Device

# ITA2 / Baudot-Murray letters and figures alphabets. The shift codes are
# intentionally represented as characters so the codec remains independent of
# any GUI or terminal transport.
ITA2_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ITA2_FIGURES = "-3\n8\r9 0, .\n"  # unused placeholder; table below is authoritative
ITA2_LTRS = 0x1F
ITA2_FIGS = 0x1B
ITA2_TABLE = {
    0x00: "\x00",
    0x01: "E",
    0x02: "\n",
    0x03: "A",
    0x04: " ",
    0x05: "S",
    0x06: "I",
    0x07: "U",
    0x08: "\r",
    0x09: "D",
    0x0A: "R",
    0x0B: "J",
    0x0C: "N",
    0x0D: "F",
    0x0E: "C",
    0x0F: "K",
    0x10: "T",
    0x11: "Z",
    0x12: "L",
    0x13: "W",
    0x14: "H",
    0x15: "Y",
    0x16: "P",
    0x17: "Q",
    0x18: "O",
    0x19: "B",
    0x1A: "G",
    0x1B: "FIGS",
    0x1C: "M",
    0x1D: "X",
    0x1E: "V",
    0x1F: "LTRS",
}
ITA2_FIGURES_BY_CODE = {
    0x01: "3",
    0x02: "\n",
    0x03: "-",
    0x04: " ",
    0x05: "'",
    0x06: "8",
    0x07: "7",
    0x08: "\r",
    0x09: "$",
    0x0A: "4",
    0x0B: "\x07",
    0x0C: ",",
    0x0D: "!",
    0x0E: ":",
    0x0F: "(",
    0x10: "5",
    0x11: '"',
    0x12: ")",
    0x13: "2",
    0x14: "#",
    0x15: "6",
    0x16: "0",
    0x17: "1",
    0x18: "9",
    0x19: "?",
    0x1A: "&",
    0x1C: ".",
    0x1D: "/",
    0x1E: ";",
    0x1F: "LTRS",
}
ITA2_ENCODE_LETTERS = {value: code for code, value in ITA2_TABLE.items() if value.isalpha()}
ITA2_ENCODE_FIGURES = {
    value: code for code, value in ITA2_FIGURES_BY_CODE.items() if value not in {"LTRS", "FIGS"}
}


class BaudotCodec:
    """Small stateful ITA2 codec suitable for Model 32/42 style terminals."""

    def __init__(self) -> None:
        self.figures = False

    def reset(self) -> None:
        self.figures = False

    def decode(self, value: int) -> str:
        code = value & 0x1F
        if code == ITA2_LTRS:
            self.figures = False
            return ""
        if code == ITA2_FIGS:
            self.figures = True
            return ""
        if self.figures:
            return ITA2_FIGURES_BY_CODE.get(code, "")
        return ITA2_TABLE.get(code, "")

    def encode(self, char: str) -> list[int]:
        char = char.upper()
        if char in ITA2_ENCODE_LETTERS:
            target_figures = False
            code = ITA2_ENCODE_LETTERS[char]
        elif char in ITA2_ENCODE_FIGURES:
            target_figures = True
            code = ITA2_ENCODE_FIGURES[char]
        elif char == "\n":
            target_figures = False
            code = 0x02
        elif char == "\r":
            target_figures = False
            code = 0x08
        else:
            return []
        result = []
        if target_figures != self.figures:
            result.append(ITA2_FIGS if target_figures else ITA2_LTRS)
            self.figures = target_figures
        result.append(code)
        return result


@dataclass(frozen=True, slots=True)
class TeletypeProfile:
    """Historical, software-visible capabilities of a Teletype model."""

    model: str
    code: str
    default_baud: int
    baud_rates: tuple[int | float, ...]
    characters_per_second: float
    columns: int
    reader: bool = True
    punch: bool = True
    uppercase: bool = False
    lowercase: bool = False
    parity: str = "even"
    levels: int = 8
    description: str = ""

    @property
    def timing_ms_per_character(self) -> float:
        if self.characters_per_second > 0:
            return 1000.0 / self.characters_per_second
        return 10000.0 / self.default_baud


TELETYPE_PROFILES = {
    "ASR-32": TeletypeProfile(
        "ASR-32",
        "baudot",
        75,
        (45, 49.5, 75),
        10.0,
        72,
        uppercase=True,
        levels=5,
        description="Five-level Baudot automatic send/receive terminal; 49.5-baud service option.",
    ),
    "ASR-33": TeletypeProfile(
        "ASR-33",
        "ascii",
        110,
        (66, 74, 82.5, 110),
        10.0,
        72,
        uppercase=True,
        parity="even",
        levels=8,
        description=(
            "Light-duty ASCII terminal; special-assembly line speeds include "
            "66, 74, and 82.5 baud."
        ),
    ),
    "ASR-35": TeletypeProfile(
        "ASR-35",
        "ascii",
        110,
        (66, 74, 82.5, 110),
        10.0,
        72,
        uppercase=True,
        parity="even",
        levels=8,
        description=(
            "Heavy-duty ASCII terminal; special-assembly line speeds include "
            "66, 74, and 82.5 baud."
        ),
    ),
    "ASR-37": TeletypeProfile(
        "ASR-37",
        "ascii",
        150,
        (110, 150),
        15.0,
        80,
        lowercase=True,
        parity="even",
        levels=8,
        description=(
            "Higher-speed ASCII terminal; 150 baud standard, with an optional "
            "110-baud 100-wpm configuration."
        ),
    ),
    "ASR-38": TeletypeProfile(
        "ASR-38",
        "ascii",
        110,
        (110,),
        10.0,
        132,
        lowercase=True,
        parity="even",
        levels=8,
        description="132-column ASCII automatic send/receive terminal.",
    ),
    "ASR-42": TeletypeProfile(
        "ASR-42",
        "baudot",
        50,
        (45, 50, 56, 75, 100, 200, 225),
        30.0,
        80,
        uppercase=True,
        levels=5,
        description="Later five-level Baudot automatic send/receive terminal.",
    ),
    "ASR-43": TeletypeProfile(
        "ASR-43",
        "ascii",
        110,
        (110, 300),
        30.0,
        132,
        lowercase=True,
        parity="even",
        levels=8,
        description="Basic electronic ASCII automatic send/receive teleprinter; 110 or 300 baud.",
    ),
    "ASR-43 BSR": TeletypeProfile(
        "Model 43 BSR",
        "ascii",
        110,
        (110, 200, 300, 600, 1200, 1800, 2400),
        30.0,
        132,
        lowercase=True,
        parity="even",
        levels=8,
        description=(
            "Buffered Model 43 send/receive terminal; selectable from 110 through "
            "2400 baud."
        ),
    ),
}


def get_teletype_profile(model: str) -> TeletypeProfile:
    key = str(model).upper().replace("MODEL ", "ASR-")
    if key in TELETYPE_PROFILES:
        return TELETYPE_PROFILES[key]
    raise ValueError(f"unsupported teletype model: {model}")


class TeletypeTerminal(Device):
    """Generic byte/frame-level Teletype endpoint shared by UI and headless code."""

    INPUT_PORT = 0
    STATUS_PORT = 1
    OUTPUT_PORT = 2
    READER_CONTROL_PORT = 3

    def __init__(self, profile: TeletypeProfile | str = "ASR-33") -> None:
        self.profile = get_teletype_profile(profile) if isinstance(profile, str) else profile
        self.baud_rate = self.profile.default_baud
        self.rx = deque()
        self.tx = deque()
        self.enabled = True
        self.uppercase = self.profile.uppercase
        self.input_newline = "cr"
        self.output_newline = "raw"
        self.reader_enabled = False
        self.pacing = True
        self.input_port = self.INPUT_PORT
        self.output_port = self.OUTPUT_PORT
        self.reader_control_port = self.READER_CONTROL_PORT
        self._output_observers: list[Callable[[int], None]] = []
        self._codec_in = BaudotCodec()
        self._codec_out = BaudotCodec()

    @property
    def BAUD_RATE(self) -> int | float:
        return self.baud_rate

    @property
    def timing_ms_per_character(self) -> float:
        return (
            1000.0 * 11.0 / self.baud_rate
            if self.profile.code == "ascii"
            else 1000.0 * 7.5 / self.baud_rate
        )

    def configure(
        self, *, baud_rate: int | float | None = None, profile: TeletypeProfile | str | None = None
    ) -> None:
        next_profile = self.profile
        if profile is not None:
            next_profile = get_teletype_profile(profile) if isinstance(profile, str) else profile
            if baud_rate is None:
                baud_rate = next_profile.default_baud

        next_baud = self.baud_rate
        if baud_rate is not None:
            numeric_baud = float(baud_rate)
            next_baud = int(numeric_baud) if numeric_baud.is_integer() else numeric_baud
            if next_baud not in next_profile.baud_rates:
                raise ValueError(f"{next_baud:g} baud is not supported by {next_profile.model}")

        self.profile = next_profile
        if profile is not None:
            self.uppercase = next_profile.uppercase
        if baud_rate is not None:
            self.baud_rate = next_baud

    def add_output_observer(self, observer) -> None:
        if observer not in self._output_observers:
            self._output_observers.append(observer)

    def remove_output_observer(self, observer) -> None:
        if observer in self._output_observers:
            self._output_observers.remove(observer)

    def close(self) -> None:
        self._output_observers.clear()

    def reset(self) -> None:
        self.rx.clear()
        self.tx.clear()
        self.reader_enabled = False
        self._codec_in.reset()
        self._codec_out.reset()

    def tick(self, _cycles: int) -> None:
        return None

    def receive_text(self, text: str) -> None:
        for char in text:
            if char == "\n" and self.input_newline == "cr":
                char = "\r"
            elif char == "\n" and self.input_newline == "crlf":
                self.rx.append(13)
                continue
            code = ord(char)
            if self.uppercase and 0x61 <= code <= 0x7A:
                code -= 0x20
                char = chr(code)
            if self.profile.code == "baudot":
                for frame in self._codec_in.encode(char):
                    self.rx.append(frame)
            elif 0 <= code <= 0x7F:
                self.rx.append(code)

    def receive_frame(self, value: int) -> None:
        if self.profile.code == "baudot":
            decoded = self._codec_in.decode(value)
            if decoded:
                self.rx.append(ord(decoded) & 0x7F)
        else:
            self.rx.append(value & 0x7F)

    def read_port(self, port: int) -> int:
        port &= 0x1F
        if port == self.input_port:
            return self.rx.popleft() if self.rx else 0
        if port == self.STATUS_PORT:
            return (1 if self.rx else 0) | 2
        return 0

    def write_port(self, port: int, value: int) -> None:
        port &= 0x1F
        value &= 0xFF
        if port == self.output_port:
            if self.profile.code == "baudot":
                frames = self._codec_out.encode(chr(value & 0x7F))
            else:
                frames = [value & 0x7F]
            for frame in frames:
                for byte in self._newline_frames(frame):
                    self.tx.append(byte)
                    for observer in tuple(self._output_observers):
                        observer(byte)
        elif port == self.reader_control_port:
            self.reader_enabled = bool(value & 1)

    def _newline_frames(self, value: int) -> tuple[int, ...]:
        if self.output_newline == "crlf" and value == 13:
            return (13, 10)
        if self.output_newline == "lf" and value == 13:
            return (10,)
        return (value,)

    def take_output(self) -> bytes:
        data = bytes(self.tx)
        self.tx.clear()
        return data

    def pending_input(self) -> int:
        return len(self.rx)

    def pending_output(self) -> int:
        return len(self.tx)

    def save_state(self) -> dict[str, Any]:
        return {
            "model": self.profile.model,
            "baud_rate": self.baud_rate,
            "enabled": self.enabled,
            "uppercase": self.uppercase,
            "input_newline": self.input_newline,
            "output_newline": self.output_newline,
            "reader_enabled": self.reader_enabled,
            "pacing": self.pacing,
            "input_port": self.input_port,
            "output_port": self.output_port,
            "reader_control_port": self.reader_control_port,
            "rx": bytes(self.rx),
            "tx": bytes(self.tx),
            "input_figures": self._codec_in.figures,
            "output_figures": self._codec_out.figures,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.profile = get_teletype_profile(state.get("model", self.profile.model))
        self.baud_rate = self.profile.default_baud
        self.configure(baud_rate=state.get("baud_rate", self.profile.default_baud))
        self.enabled = bool(state.get("enabled", True))
        self.uppercase = bool(state.get("uppercase", self.profile.uppercase))
        self.input_newline = str(state.get("input_newline", "cr"))
        self.output_newline = str(state.get("output_newline", "raw"))
        self.reader_enabled = bool(state.get("reader_enabled", False))
        self.pacing = bool(state.get("pacing", True))
        self.input_port = int(state.get("input_port", self.INPUT_PORT)) & 0x1F
        self.output_port = int(state.get("output_port", self.OUTPUT_PORT)) & 0x1F
        self.reader_control_port = (
            int(state.get("reader_control_port", self.READER_CONTROL_PORT)) & 0x1F
        )
        self.rx.clear()
        self.rx.extend(bytes(state.get("rx", b"")))
        self.tx.clear()
        self.tx.extend(bytes(state.get("tx", b"")))
        self._codec_in.figures = bool(state.get("input_figures", False))
        self._codec_out.figures = bool(state.get("output_figures", False))


class ASR33SerialConsole(TeletypeTerminal):
    """Backward-compatible name for the historical ASR-33 endpoint."""

    @property
    def BAUD_RATE(self) -> int:
        return 110

    def __init__(self) -> None:
        super().__init__("ASR-33")


class MCS4SerialAdapter(Device):
    """External serial adapter for 4004/4040 ROM I/O ports."""

    def __init__(self, console: TeletypeTerminal) -> None:
        self.console = console
        self.input_nibble_pending = None
        self.output_nibble_pending = None
        self.reader_control = False

    def close(self) -> None:
        self.input_nibble_pending = None
        self.output_nibble_pending = None
        self.reader_control = False

    def reset(self) -> None:
        self.input_nibble_pending = None
        self.output_nibble_pending = None
        self.reader_control = False

    def tick(self, _cycles: int) -> None:
        return None

    def read_nibble(self, _chip: int = 0) -> int:
        if self.input_nibble_pending is None:
            if not self.console.pending_input():
                return 0
            byte = self.console.read_port(self.console.input_port) & 0x7F
            self.input_nibble_pending = byte
            return byte & 0x0F
        byte = self.input_nibble_pending
        self.input_nibble_pending = None
        return (byte >> 4) & 0x0F

    def write_nibble(self, _chip: int, value: int) -> None:
        value &= 0x0F
        if self.output_nibble_pending is None:
            self.output_nibble_pending = value
            return
        byte = self.output_nibble_pending | (value << 4)
        self.output_nibble_pending = None
        self.console.write_port(self.console.output_port, byte)

    def write_reader_control(self, _chip: int, value: int) -> None:
        self.reader_control = bool(value & 1)
        self.console.reader_enabled = self.reader_control

    def save_state(self) -> dict[str, Any]:
        return {
            "input_nibble_pending": self.input_nibble_pending,
            "output_nibble_pending": self.output_nibble_pending,
            "reader_control": self.reader_control,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.input_nibble_pending = state.get("input_nibble_pending")
        self.output_nibble_pending = state.get("output_nibble_pending")
        self.reader_control = bool(state.get("reader_control", False))
