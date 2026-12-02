# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8275(Device):
    """Logical Intel 8275 programmable CRT controller.

    Models the CPU-visible command/parameter/status interface, screen-format
    programming, cursor/light-pen registers, display enable state, and the
    two-row character buffering boundary.  Raster dot timing, character ROM
    generation, and electrical 8257 DMA cycles remain outside this model.
    """

    name = "intel-8275"

    PARAMETER = 0
    COMMAND_STATUS = 1

    CMD_RESET = 0x00
    CMD_START_DISPLAY = 0x40
    CMD_STOP_DISPLAY = 0x60
    CMD_READ_LIGHT_PEN = 0x80
    CMD_LOAD_CURSOR = 0x88
    CMD_ENABLE_INTERRUPT = 0xA0
    CMD_DISABLE_INTERRUPT = 0xC0
    CMD_PRESET_COUNTERS = 0xE0

    STATUS_FIFO_OVERRUN = 0x01
    STATUS_DMA_UNDERRUN = 0x02
    STATUS_VIDEO_ENABLE = 0x04
    STATUS_IMPROPER_COMMAND = 0x08
    STATUS_LIGHT_PEN = 0x10
    STATUS_INTERRUPT_REQUEST = 0x20
    STATUS_INTERRUPT_ENABLE = 0x40

    def __init__(self) -> None:
        self.command = 0
        self.parameters: list[int] = []
        self.expected_parameters = 0
        self.status = 0
        self.display_enabled = False
        self.interrupt_enabled = False
        self.interrupt_request = False
        self.screen_parameters = [0, 0, 0, 0]
        self.burst_space_code = 0
        self.burst_count_code = 0
        self.cursor_x = 0
        self.cursor_y = 0
        self.light_pen_x = 0
        self.light_pen_y = 0
        self.light_pen_detected = False
        self.counters_preset = False
        self.rows = 1
        self.columns = 80
        self.line_count = 1
        self.row_buffers = [bytearray(), bytearray()]
        self.active_row_buffer = 0
        self.frame_row = 0
        self._parameter_read_queue: list[int] = []
        self._interrupt_observers: list[Callable[[], None]] = []

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _raise_interrupt(self) -> None:
        for observer in tuple(self._interrupt_observers):
            observer()

    @staticmethod
    def _command_class(value: int) -> int:
        return value & 0xE0

    def write_command(self, value: int) -> None:
        value &= 0xFF
        if self.expected_parameters and len(self.parameters) < self.expected_parameters:
            self.status |= self.STATUS_IMPROPER_COMMAND
        self.command = value
        self.parameters.clear()
        command_class = self._command_class(value)
        self.expected_parameters = {
            self.CMD_RESET: 4,
            self.CMD_START_DISPLAY: 0,
            self.CMD_STOP_DISPLAY: 0,
            self.CMD_READ_LIGHT_PEN: 0,
            self.CMD_LOAD_CURSOR: 2,
            self.CMD_ENABLE_INTERRUPT: 0,
            self.CMD_DISABLE_INTERRUPT: 0,
            self.CMD_PRESET_COUNTERS: 0,
        }.get(value if value == self.CMD_LOAD_CURSOR else command_class, -1)
        if self.expected_parameters < 0:
            self.status |= self.STATUS_IMPROPER_COMMAND
            self.command = 0
            return
        if self.expected_parameters == 0:
            self._execute_command()

    def write_parameter(self, value: int) -> None:
        if self.expected_parameters == 0:
            self.status |= self.STATUS_IMPROPER_COMMAND
            return
        if not self.command and self.expected_parameters < 1:
            self.status |= self.STATUS_IMPROPER_COMMAND
            return
        self.parameters.append(value & 0xFF)
        if len(self.parameters) == self.expected_parameters:
            self._execute_command()

    def read_parameter(self) -> int:
        if not self._parameter_read_queue:
            return 0x00
        return self._parameter_read_queue.pop(0)

    def read_status(self) -> int:
        value = self.status
        if self.interrupt_request:
            value |= self.STATUS_INTERRUPT_REQUEST
        if self.interrupt_enabled:
            value |= self.STATUS_INTERRUPT_ENABLE
        if self.display_enabled:
            value |= self.STATUS_VIDEO_ENABLE
        self.status &= ~(
            self.STATUS_IMPROPER_COMMAND
            | self.STATUS_LIGHT_PEN
            | self.STATUS_DMA_UNDERRUN
            | self.STATUS_FIFO_OVERRUN
        )
        self.interrupt_request = False
        return value & 0xFF

    def _finish_command(self) -> None:
        self.command = 0
        self.parameters.clear()
        self.expected_parameters = 0

    def _execute_command(self) -> None:
        command = self.command
        command_class = self._command_class(command)
        if command_class == self.CMD_RESET:
            self._execute_reset()
        elif command == self.CMD_LOAD_CURSOR:
            self.cursor_x = self.parameters[0] & 0x7F
            self.cursor_y = self.parameters[1] & 0x7F
        elif command_class == self.CMD_START_DISPLAY:
            self.display_enabled = True
        elif command_class == self.CMD_STOP_DISPLAY:
            self.display_enabled = False
        elif command_class == self.CMD_READ_LIGHT_PEN:
            self._parameter_read_queue = [self.light_pen_x & 0x7F, self.light_pen_y & 0x7F]
        elif command_class == self.CMD_ENABLE_INTERRUPT:
            self.interrupt_enabled = True
        elif command_class == self.CMD_DISABLE_INTERRUPT:
            self.interrupt_enabled = False
            self.interrupt_request = False
        elif command_class == self.CMD_PRESET_COUNTERS:
            self.counters_preset = True
            self.frame_row = 0
        self._finish_command()

    def _execute_reset(self) -> None:
        p = self.parameters
        self.screen_parameters = list(p)
        self.burst_space_code = p[3] & 0x07
        self.burst_count_code = (p[3] >> 4) & 0x03
        self.line_count = (p[2] & 0x0F) or 16
        self.columns = 80
        self.rows = 64
        self.display_enabled = False
        self.interrupt_enabled = False
        self.interrupt_request = False
        self.counters_preset = False
        self.row_buffers = [bytearray(), bytearray()]
        self.active_row_buffer = 0
        self.frame_row = 0

    def signal_light_pen(self, x: int, y: int) -> None:
        self.light_pen_x = x & 0x7F
        self.light_pen_y = y & 0x7F
        self.light_pen_detected = True
        self.status |= self.STATUS_LIGHT_PEN

    def signal_vertical_retrace(self) -> None:
        if self.interrupt_enabled:
            self.interrupt_request = True
            self._raise_interrupt()

    def report_dma_underrun(self) -> None:
        self.status |= self.STATUS_DMA_UNDERRUN
        self.display_enabled = False

    def report_fifo_overrun(self) -> None:
        self.status |= self.STATUS_FIFO_OVERRUN

    def load_row(self, row: int, data: bytes | bytearray) -> None:
        if not 0 <= row < len(self.row_buffers):
            raise ValueError("row buffer must be 0 or 1")
        self.row_buffers[row] = bytearray(data[: self.columns])

    def display_row(self, row: int | None = None) -> bytes:
        if row is None:
            row = self.frame_row
        if row < 0:
            raise ValueError("row must be non-negative")
        return bytes(self.row_buffers[row & 1])

    def write(self, offset: int, value: int) -> None:
        if offset == self.PARAMETER:
            self.write_parameter(value)
        elif offset == self.COMMAND_STATUS:
            self.write_command(value)

    def read(self, offset: int) -> int:
        if offset == self.PARAMETER:
            return self.read_parameter()
        if offset == self.COMMAND_STATUS:
            return self.read_status()
        return 0xFF

    def peek(self, offset: int = 0) -> int:
        if offset == self.PARAMETER:
            return self._parameter_read_queue[0] if self._parameter_read_queue else 0
        if offset == self.COMMAND_STATUS:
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
            "burst_space_code": self.burst_space_code,
            "burst_count_code": self.burst_count_code,
            "cursor_x": self.cursor_x,
            "cursor_y": self.cursor_y,
            "light_pen_x": self.light_pen_x,
            "light_pen_y": self.light_pen_y,
            "light_pen_detected": self.light_pen_detected,
            "counters_preset": self.counters_preset,
            "rows": self.rows,
            "columns": self.columns,
            "line_count": self.line_count,
            "row_buffers": [bytes(row) for row in self.row_buffers],
            "active_row_buffer": self.active_row_buffer,
            "frame_row": self.frame_row,
            "parameter_read_queue": list(self._parameter_read_queue),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.__init__()
        for key, value in state.items():
            if key == "row_buffers":
                self.row_buffers = [bytearray(row) for row in value]
            elif key == "parameter_read_queue":
                self._parameter_read_queue = [int(item) & 0xFF for item in value]
            elif key == "parameters":
                self.parameters = [int(item) & 0xFF for item in value]
            elif key == "screen_parameters":
                self.screen_parameters = [int(item) & 0xFF for item in value]
            elif hasattr(self, key):
                setattr(self, key, value)


class Intel8275IOAdapter(Device):
    """Two-port CPU adapter for the 8275 PREG and CREG/SREG."""

    name = "intel-8275-io"

    def __init__(self, device: Intel8275, base_port: int) -> None:
        super().__init__()
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write(port - self.base_port, value)

    def peek(self, port: int) -> int:
        return self.device.peek(port - self.base_port)
