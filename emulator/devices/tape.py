# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device
from emulator.devices.paper_tape import PaperTapeImage
from emulator.devices.serial import TeletypeTerminal


class PaperTapeReaderPunch(Device):
    """ASR-33-style paper-tape reader and punch.

    The reader presents raw 7-bit/8-bit tape frames to the terminal input at
    approximately ten characters per second. The punch records bytes emitted
    by the terminal transmitter while punch is enabled.

    This models the software-visible reader/punch behavior; mechanical tape
    transport, sprocket-hole sensing, and current-loop electronics are not
    modeled electrically.
    """

    name = "paper_tape"
    READER_CHARACTERS_PER_SECOND = 10

    def __init__(self, console: TeletypeTerminal, clock_hz: int = 500_000) -> None:
        self.console = console
        self.clock_hz = int(clock_hz)
        if self.clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.reader_tape = bytearray()
        self.reader_position = 0
        self.reader_running = False
        self.punch_enabled = False
        self.punched_tape = bytearray()
        self._reader_cycle_accumulator = 0
        self._punch_observer: Callable[[int], None] = self._observe_output
        self.console.add_output_observer(self._punch_observer)

    @property
    def cycles_per_character(self) -> int:
        rate = self.console.profile.characters_per_second or self.READER_CHARACTERS_PER_SECOND
        return max(1, int(self.clock_hz / rate))

    @property
    def reader_remaining(self) -> int:
        return max(0, len(self.reader_tape) - self.reader_position)

    @property
    def reader_loaded(self) -> bool:
        return bool(self.reader_tape)

    @property
    def reader_eof(self) -> bool:
        return self.reader_position >= len(self.reader_tape)

    def close(self) -> None:
        self.console.remove_output_observer(self._punch_observer)

    def reset(self) -> None:
        self.reader_position = 0
        self.reader_running = False
        self.punch_enabled = False
        self.punched_tape.clear()
        self._reader_cycle_accumulator = 0

    def load_reader(self, data: bytes | PaperTapeImage, *, position: int = 0) -> None:
        if isinstance(data, PaperTapeImage):
            data = data.data
        self.reader_tape = bytearray(data)
        self.reader_position = max(0, min(int(position), len(self.reader_tape)))
        self.reader_running = False
        self._reader_cycle_accumulator = 0

    def clear_reader(self) -> None:
        self.reader_tape.clear()
        self.reader_position = 0
        self.reader_running = False
        self._reader_cycle_accumulator = 0

    def start_reader(self) -> None:
        if self.reader_remaining:
            self.reader_running = True
            self.console.reader_enabled = True

    def stop_reader(self) -> None:
        self.reader_running = False
        self.console.reader_enabled = False

    def free_reader(self) -> None:
        self.stop_reader()
        self._reader_cycle_accumulator = 0

    def rewind_reader(self) -> None:
        self.reader_position = 0
        self._reader_cycle_accumulator = 0

    def set_punch_enabled(self, enabled: bool) -> None:
        self.punch_enabled = bool(enabled)

    def clear_punch(self) -> None:
        self.punched_tape.clear()

    def take_punched(self) -> bytes:
        data = bytes(self.punched_tape)
        self.punched_tape.clear()
        return data

    def _observe_output(self, value: int) -> None:
        if self.punch_enabled:
            self.punched_tape.append(
                value & (0x1F if self.console.profile.code == "baudot" else 0x7F)
            )

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        # The CPU-visible reader-control line is the authoritative start/stop
        # signal. This lets historical software control the reader directly.
        if self.console.reader_enabled and self.reader_remaining:
            self.reader_running = True
        elif not self.console.reader_enabled:
            self.reader_running = False
        if not self.reader_running or not self.reader_remaining:
            if self.reader_running and not self.reader_remaining:
                self.stop_reader()
            return
        self._reader_cycle_accumulator += int(cycles)
        char_cycles = self.cycles_per_character
        while self._reader_cycle_accumulator >= char_cycles and self.reader_remaining:
            self._reader_cycle_accumulator -= char_cycles
            value = self.reader_tape[self.reader_position] & 0x7F
            self.reader_position += 1
            self.console.receive_frame(value)
        if not self.reader_remaining:
            self.stop_reader()

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "reader_tape": bytes(self.reader_tape),
            "reader_position": self.reader_position,
            "reader_running": self.reader_running,
            "punch_enabled": self.punch_enabled,
            "punched_tape": bytes(self.punched_tape),
            "reader_cycle_accumulator": self._reader_cycle_accumulator,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        if self.clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.reader_tape = bytearray(state.get("reader_tape", b""))
        self.reader_position = max(
            0, min(int(state.get("reader_position", 0)), len(self.reader_tape))
        )
        self.reader_running = bool(state.get("reader_running", False)) and bool(self.reader_tape)
        self.punch_enabled = bool(state.get("punch_enabled", False))
        self.punched_tape = bytearray(state.get("punched_tape", b""))
        self._reader_cycle_accumulator = max(0, int(state.get("reader_cycle_accumulator", 0)))
