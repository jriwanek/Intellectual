# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8276(Device):
    """Logical Intel 8276 small-system CRT controller.

    Models the seven documented CPU commands, programmable screen format,
    dual 80-character row buffers, cursor state, special-character handling,
    and interrupt/status state. Raster/character-clock electrical timing and
    external character-ROM generation remain outside this model.
    """

    name = "intel-8276"

    # The 8276-2 documentation specifies a 3 MHz maximum character clock.
    # Exact silicon AC timing is intentionally not synthesized here.
    MAX_CHARACTER_CLOCK_HZ = 3_000_000

    DATA = 0
    STATUS = 1

    CMD_RESET = 0x00
    CMD_START_DISPLAY = 0x20
    CMD_STOP_DISPLAY = 0x40
    CMD_LOAD_CURSOR = 0x80
    CMD_ENABLE_INTERRUPT = 0xA0
    CMD_DISABLE_INTERRUPT = 0xC0
    CMD_PRESET_COUNTERS = 0xE0

    STATUS_BUFFER_UNDERRUN = 0x02
    STATUS_VIDEO_ENABLE = 0x04
    STATUS_IMPROPER_COMMAND = 0x10
    STATUS_INTERRUPT_REQUEST = 0x20
    STATUS_INTERRUPT_ENABLE = 0x40

    SPECIAL_END_ROW = 0xF0
    SPECIAL_END_ROW_STOP = 0xF1
    SPECIAL_END_SCREEN = 0xF2
    SPECIAL_END_SCREEN_STOP = 0xF3

    def __init__(self) -> None:
        self.command = 0
        self.parameters: list[int] = []
        self.expected_parameters = 0
        self.status = 0
        self.display_enabled = False
        self.interrupt_enabled = False
        self.interrupt_request = False
        self.screen_parameters = [0, 0, 0, 0]
        self.spaced_rows = False
        self.columns = 80
        self.rows = 64
        self.lines_per_row = 1
        self.underline_line = 0
        self.field_attribute_mode = 0
        self.cursor_format = 0
        self.vertical_retrace_rows = 0
        self.horizontal_retrace_count = 0
        self.top_blank = False
        self.bottom_blank = False
        self.cursor_x = 0
        self.cursor_y = 0
        self.counters_preset = False
        self.row_buffers = [bytearray(), bytearray()]
        self.active_row_buffer = 0
        self.frame_row = 0
        self.character_clock_count = 0
        self.character_in_row = 0
        self.raster_in_row = 0
        self.frame_line = 0
        self.hrtc = False
        self.vrtc = False
        self.brdy = False
        self.buffer_loading = False
        self.buffer_load_count = 0
        self.buffer_load_target = 0
        self.current_character = 0
        self.current_scan_line = 0
        self._interrupt_observers: list[Callable[[], None]] = []
        self.character_clock_hz = 1_000_000
        self.character_clock_count = 0
        self.character_in_row = 0
        self.raster_in_row = 0
        self.frame_line = 0
        self.hrtc = False
        self.vrtc = False
        self.brdy = False
        self.buffer_loading = False
        self.buffer_load_count = 0
        self.buffer_load_target = 0
        self.current_character = 0
        self.current_scan_line = 0

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _raise_interrupt(self) -> None:
        for observer in tuple(self._interrupt_observers):
            observer()

    def _set_interrupt(self) -> None:
        if self.interrupt_enabled:
            self.interrupt_request = True
            self._raise_interrupt()

    def write_command(self, value: int) -> None:
        value &= 0xFF
        if self.expected_parameters and len(self.parameters) < self.expected_parameters:
            self.status |= self.STATUS_IMPROPER_COMMAND
        self.command = value
        self.parameters.clear()
        self.expected_parameters = {
            self.CMD_RESET: 4,
            self.CMD_START_DISPLAY: 0,
            self.CMD_STOP_DISPLAY: 0,
            self.CMD_LOAD_CURSOR: 2,
            self.CMD_ENABLE_INTERRUPT: 0,
            self.CMD_DISABLE_INTERRUPT: 0,
            self.CMD_PRESET_COUNTERS: 0,
        }.get(value, -1)
        if self.expected_parameters < 0:
            self.command = 0
            self.expected_parameters = 0
            self.status |= self.STATUS_IMPROPER_COMMAND
            return
        if not self.expected_parameters:
            self._execute_command()

    def write_data(self, value: int) -> None:
        value &= 0xFF
        if self.expected_parameters:
            self.parameters.append(value)
            if len(self.parameters) == self.expected_parameters:
                self._execute_command()
            return
        if self.buffer_loading:
            self._load_buffer_character(value)
            return
        if self.display_enabled:
            self._load_display_character(value)

    def read_status(self) -> int:
        value = self.status
        if self.interrupt_request:
            value |= self.STATUS_INTERRUPT_REQUEST
        if self.interrupt_enabled:
            value |= self.STATUS_INTERRUPT_ENABLE
        if self.display_enabled:
            value |= self.STATUS_VIDEO_ENABLE
        self.interrupt_request = False
        self.status &= ~self.STATUS_IMPROPER_COMMAND
        return value & 0xFF

    def _finish_command(self) -> None:
        self.command = 0
        self.parameters.clear()
        self.expected_parameters = 0

    def _execute_command(self) -> None:
        command = self.command
        if command == self.CMD_RESET:
            self._execute_reset()
        elif command == self.CMD_START_DISPLAY:
            self.display_enabled = True
        elif command == self.CMD_STOP_DISPLAY:
            self.display_enabled = False
        elif command == self.CMD_LOAD_CURSOR:
            self.cursor_x = self.parameters[0] & 0x7F
            self.cursor_y = self.parameters[1] & 0x7F
        elif command == self.CMD_ENABLE_INTERRUPT:
            self.interrupt_enabled = True
        elif command == self.CMD_DISABLE_INTERRUPT:
            self.interrupt_enabled = False
            self.interrupt_request = False
        elif command == self.CMD_PRESET_COUNTERS:
            self.counters_preset = True
            self.frame_row = 0
            self.active_row_buffer = 0
        self._finish_command()

    def _execute_reset(self) -> None:
        p = self.parameters
        self.screen_parameters = list(p)
        self.spaced_rows = bool(p[0] & 0x80)
        self.columns = (p[0] & 0x7F) + 1
        self.rows = (p[1] & 0x3F) + 1
        self.vertical_retrace_rows = (p[1] >> 6) & 0x03
        self.underline_line = (p[2] >> 4) & 0x0F
        self.lines_per_row = (p[2] & 0x0F) + 1
        self.field_attribute_mode = (p[3] >> 4) & 0x01
        self.cursor_format = (p[3] >> 2) & 0x03
        self.horizontal_retrace_count = p[3] & 0x0F
        self.top_blank = bool(p[2] & 0x80)
        self.bottom_blank = bool(p[2] & 0x40)
        self.display_enabled = False
        self.interrupt_enabled = False
        self.interrupt_request = False
        self.counters_preset = False
        self.row_buffers = [bytearray(), bytearray()]
        self.active_row_buffer = 0
        self.frame_row = 0

    def _load_buffer_character(self, value: int) -> None:
        row = self.row_buffers[self.buffer_load_target]
        if len(row) < self.columns:
            row.append(value)
        else:
            self.status |= self.STATUS_BUFFER_UNDERRUN
        self.buffer_load_count += 1
        if self.buffer_load_count >= self.columns:
            self.buffer_loading = False
            self.brdy = False

    def _load_display_character(self, value: int) -> None:
        row = self.row_buffers[self.active_row_buffer]
        if value == self.SPECIAL_END_ROW:
            self._finish_row()
            return
        if value == self.SPECIAL_END_SCREEN:
            self._finish_row()
            self.display_enabled = False
            return
        if value == self.SPECIAL_END_ROW_STOP:
            self._finish_row()
            self.status &= ~self.STATUS_BUFFER_UNDERRUN
            return
        if value == self.SPECIAL_END_SCREEN_STOP:
            self._finish_row()
            self.display_enabled = False
            self.status &= ~self.STATUS_BUFFER_UNDERRUN
            return
        if len(row) < self.columns:
            row.append(value)
        else:
            self.status |= self.STATUS_BUFFER_UNDERRUN

    def _finish_row(self) -> None:
        self.status |= self.STATUS_BUFFER_UNDERRUN
        self.active_row_buffer ^= 1
        self.frame_row = (self.frame_row + 1) % max(1, self.rows)
        self.row_buffers[self.active_row_buffer].clear()

    def set_character_clock(self, frequency_hz: int) -> None:
        frequency_hz = int(frequency_hz)
        if frequency_hz <= 0:
            raise ValueError("character clock must be positive")
        if frequency_hz > self.MAX_CHARACTER_CLOCK_HZ:
            raise ValueError("character clock exceeds documented 8276-2 maximum")
        self.character_clock_hz = frequency_hz

    @property
    def character_clock_period_ns(self) -> float:
        return 1_000_000_000.0 / self.character_clock_hz

    @property
    def horizontal_period_ns(self) -> float:
        return self.horizontal_period_characters * self.character_clock_period_ns

    @property
    def vertical_period_ns(self) -> float:
        return self.vertical_period_lines * self.character_clock_period_ns

    @property
    def horizontal_period_characters(self) -> int:
        return max(1, self.columns + self.horizontal_retrace_count)

    @property
    def vertical_period_lines(self) -> int:
        return max(1, self.rows * self.lines_per_row + self.vertical_retrace_rows)

    def tick_character_clocks(self, clocks: int = 1) -> None:
        if clocks < 0:
            raise ValueError("clock count must not be negative")
        for _ in range(clocks):
            self.character_clock_count += 1
            self.hrtc = self.character_in_row >= self.columns
            self.vrtc = self.frame_line >= self.rows * self.lines_per_row
            self.current_character = self.character_in_row if not self.hrtc else -1
            self.current_scan_line = self.raster_in_row

            if self.character_in_row == 0 and self.raster_in_row == 0 and not self.brdy:
                self.brdy = True
                self.buffer_loading = True
                self.buffer_load_count = 0
                self.buffer_load_target = self.active_row_buffer ^ 1
                self.row_buffers[self.buffer_load_target].clear()
                self.status &= ~self.STATUS_BUFFER_UNDERRUN
                self._set_interrupt()

            self.character_in_row += 1
            if self.character_in_row >= self.horizontal_period_characters:
                self.character_in_row = 0
                self.raster_in_row += 1
                self.frame_line += 1
                self.hrtc = False
                if self.raster_in_row >= self.lines_per_row:
                    self.raster_in_row = 0
                    self.frame_row += 1
                    if self.frame_row >= self.rows:
                        self.frame_row = 0
                if self.frame_line >= self.vertical_period_lines:
                    self.frame_line = 0
                    self.vrtc = False
                    self.brdy = False
                elif self.frame_line >= self.rows * self.lines_per_row:
                    self.vrtc = True

    def signal_vertical_retrace(self) -> None:
        self.frame_row = 0
        self._set_interrupt()

    def signal_buffer_ready(self) -> None:
        self.brdy = True
        self.buffer_loading = True
        self.buffer_load_count = 0
        self.buffer_load_target = self.active_row_buffer ^ 1
        self.row_buffers[self.buffer_load_target].clear()
        self.status &= ~self.STATUS_BUFFER_UNDERRUN
        self._set_interrupt()

    def load_row(self, row: int, data: bytes | bytearray) -> None:
        if row not in (0, 1):
            raise ValueError("row buffer must be 0 or 1")
        self.row_buffers[row] = bytearray(data[: self.columns])
        if self.buffer_loading and row == self.buffer_load_target:
            self.buffer_load_count = len(self.row_buffers[row])
            if self.buffer_load_count >= self.columns:
                self.buffer_loading = False
                self.brdy = False

    def display_row(self, row: int | None = None) -> bytes:
        if row is None:
            row = self.active_row_buffer
        return bytes(self.row_buffers[row & 1])

    def write(self, offset: int, value: int) -> None:
        if offset == self.DATA:
            self.write_data(value)
        elif offset == self.STATUS:
            self.write_command(value)

    def read(self, offset: int) -> int:
        if offset == self.STATUS:
            return self.read_status()
        return 0xFF

    def peek(self, offset: int = 0) -> int:
        if offset == self.STATUS:
            value = self.status
            if self.interrupt_request:
                value |= self.STATUS_INTERRUPT_REQUEST
            if self.interrupt_enabled:
                value |= self.STATUS_INTERRUPT_ENABLE
            if self.display_enabled:
                value |= self.STATUS_VIDEO_ENABLE
            return value & 0xFF
        return 0xFF

    def reset(self) -> None:
        self.__init__()

    def save_state(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "parameters": list(self.parameters),
            "expected_parameters": self.expected_parameters,
            "status": self.status,
            "display_enabled": self.display_enabled,
            "interrupt_enabled": self.interrupt_enabled,
            "interrupt_request": self.interrupt_request,
            "screen_parameters": list(self.screen_parameters),
            "spaced_rows": self.spaced_rows,
            "columns": self.columns,
            "rows": self.rows,
            "lines_per_row": self.lines_per_row,
            "underline_line": self.underline_line,
            "field_attribute_mode": self.field_attribute_mode,
            "cursor_format": self.cursor_format,
            "vertical_retrace_rows": self.vertical_retrace_rows,
            "horizontal_retrace_count": self.horizontal_retrace_count,
            "top_blank": self.top_blank,
            "bottom_blank": self.bottom_blank,
            "cursor_x": self.cursor_x,
            "cursor_y": self.cursor_y,
            "counters_preset": self.counters_preset,
            "row_buffers": [bytes(row) for row in self.row_buffers],
            "active_row_buffer": self.active_row_buffer,
            "frame_row": self.frame_row,
            "character_clock_hz": self.character_clock_hz,
            "character_clock_count": self.character_clock_count,
            "character_in_row": self.character_in_row,
            "raster_in_row": self.raster_in_row,
            "frame_line": self.frame_line,
            "hrtc": self.hrtc,
            "vrtc": self.vrtc,
            "brdy": self.brdy,
            "buffer_loading": self.buffer_loading,
            "buffer_load_count": self.buffer_load_count,
            "buffer_load_target": self.buffer_load_target,
            "current_character": self.current_character,
            "current_scan_line": self.current_scan_line,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.__init__()
        for key, value in state.items():
            if key == "row_buffers":
                self.row_buffers = [bytearray(row) for row in value]
            elif hasattr(self, key):
                setattr(self, key, value)


class Intel8276IOAdapter:
    """Map an 8276 to two consecutive I/O ports."""

    def __init__(self, device: Intel8276, base_port: int = 0xF0) -> None:
        self.device = device
        self.base_port = base_port & 0xFF

    def handles(self, port: int) -> bool:
        return port in (self.base_port, (self.base_port + 1) & 0xFF)

    def read(self, port: int) -> int:
        if port == self.base_port:
            return self.device.read(self.device.DATA)
        if port == ((self.base_port + 1) & 0xFF):
            return self.device.read(self.device.STATUS)
        return 0xFF

    def write(self, port: int, value: int) -> None:
        if port == self.base_port:
            self.device.write(self.device.DATA, value)
        elif port == ((self.base_port + 1) & 0xFF):
            self.device.write(self.device.STATUS, value)
