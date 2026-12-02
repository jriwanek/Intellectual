# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8295(Device):
    """Logical Intel 8295 dot-matrix printer controller.

    The model covers the documented host command/data boundary, 40-character
    input buffer, print-control commands, tabulation, DMA transfer request,
    serial configuration boundary, general-purpose outputs, and logical
    printer output records. Pin-level printer motor/solenoid timing and the
    exact fixed 7x7 character ROM contents remain outside this functional
    model.
    """

    name = "intel-8295"
    BUFFER_SIZE = 40
    VALID_BAUD_RATES = (110, 150, 300, 600, 1200, 2400, 4800)
    STROBE_WIDTH_US = (200, 240, 280, 320, 360, 400, 440, 480)
    CLOCK_HZ = 6_000_000
    # Intel 8295 parallel host-bus AC characteristics. These describe the
    # DBB interface at the documented 150 pF test load; they are metadata,
    # not an analog bus waveform.
    HOST_AC_TIMING_NS = {
        "read_address_setup": 0,
        "read_address_hold": 0,
        "read_pulse_width": 250,
        "read_address_to_data": 225,
        "read_control_to_data": 225,
        "read_to_data_float": 100,
        "write_address_setup": 0,
        "write_address_hold": 0,
        "write_pulse_width": 250,
        "write_data_setup": 150,
        "write_data_hold": 0,
        "dma_ack_setup": 0,
        "dma_ack_hold": 0,
        "write_to_drq_clear": 200,
        "dma_ack_to_data_valid": 225,
        "cycle_time_min_us": 2.5,
        "cycle_time_max_us": 15.0,
    }
    PRINT_DELAY_US = 1_800
    SOLENOID_DATA_SETUP_US = 25
    SOLENOID_DATA_HOLD_US = 1_000
    MOTOR_HOLD_US = 3_200
    PFEED_SETUP_US = 58_000
    PFM_HOLD_US = 9_750

    CMD_SET_GP1 = 0x00
    CMD_SET_GP2 = 0x01
    CMD_CLEAR_GP1 = 0x02
    CMD_CLEAR_GP2 = 0x03
    CMD_RESET = 0x04
    CMD_DENSITY_10 = 0x05
    CMD_DENSITY_12 = 0x06
    CMD_DOUBLE_WIDTH = 0x07
    CMD_ENABLE_DMA = 0x08
    CMD_TAB = 0x09
    CMD_LINE_FEED = 0x0A
    CMD_MULTI_LINE_FEED = 0x0B
    CMD_TOP_OF_FORM = 0x0C
    CMD_CARRIAGE_RETURN = 0x0D
    CMD_SET_TAB1 = 0x0E
    CMD_SET_TAB2 = 0x0F
    CMD_SET_TAB3 = 0x10
    CMD_HOME_RIGHT = 0x11
    CMD_SET_STROBE_WIDTH = 0x12

    STATUS_READY = 0x01
    STATUS_BUFFER_FULL = 0x02
    STATUS_DMA_REQUEST = 0x04
    STATUS_IRQ = 0x08
    STATUS_TOP_OF_FORM = 0x10
    STATUS_BUSY = 0x20
    STATUS_ERROR = 0x40

    # Documented parallel-host status register bits.
    HOST_STATUS_PA = 0x20
    HOST_STATUS_DE = 0x10
    HOST_STATUS_IBF = 0x02

    # Functional replacement for the undocumented/unrecovered fixed 8295
    # character ROM. These are generic 5x7 glyphs centered in seven 7-bit
    # rows; they are deliberately NOT represented as the original Intel ROM.
    # Replace this table if an actual 8295 ROM dump or authoritative bitmap
    # transcription becomes available.
    GENERIC_CHARACTER_ROM = {
        0x20: (0, 0, 0, 0, 0, 0, 0),  # ' '
        0x21: (8, 8, 8, 8, 8, 0, 8),  # '!'
        0x22: (20, 20, 0, 0, 0, 0, 0),  # '"'
        0x23: (20, 62, 20, 20, 62, 20, 0),  # '#'
        0x24: (8, 30, 40, 28, 10, 60, 8),  # '$'
        0x25: (50, 52, 8, 22, 38, 0, 0),  # '%'
        0x26: (24, 36, 40, 16, 42, 36, 26),  # '&'
        0x27: (8, 8, 0, 0, 0, 0, 0),  # "'"
        0x28: (4, 8, 16, 16, 16, 8, 4),  # '('
        0x29: (16, 8, 4, 4, 4, 8, 16),  # ')'
        0x2A: (0, 8, 42, 28, 42, 8, 0),  # '*'
        0x2B: (0, 8, 8, 62, 8, 8, 0),  # '+'
        0x2C: (0, 0, 0, 0, 8, 8, 16),  # ','
        0x2D: (0, 0, 0, 62, 0, 0, 0),  # '-'
        0x2E: (0, 0, 0, 0, 0, 12, 12),  # '.'
        0x2F: (2, 4, 8, 16, 32, 0, 0),  # '/'
        0x30: (28, 34, 38, 42, 50, 34, 28),  # '0'
        0x31: (8, 24, 8, 8, 8, 8, 28),  # '1'
        0x32: (28, 34, 2, 4, 8, 16, 62),  # '2'
        0x33: (60, 2, 2, 28, 2, 2, 60),  # '3'
        0x34: (4, 12, 20, 36, 62, 4, 4),  # '4'
        0x35: (62, 32, 32, 60, 2, 2, 60),  # '5'
        0x36: (28, 32, 32, 60, 34, 34, 28),  # '6'
        0x37: (62, 2, 4, 8, 16, 16, 16),  # '7'
        0x38: (28, 34, 34, 28, 34, 34, 28),  # '8'
        0x39: (28, 34, 34, 30, 2, 2, 28),  # '9'
        0x3A: (0, 12, 12, 0, 12, 12, 0),  # ':'
        0x3B: (0, 12, 12, 0, 12, 8, 16),  # ';'
        0x3C: (4, 8, 16, 32, 16, 8, 4),  # '<'
        0x3D: (0, 62, 0, 62, 0, 0, 0),  # '='
        0x3E: (16, 8, 4, 2, 4, 8, 16),  # '>'
        0x3F: (28, 34, 2, 4, 8, 0, 8),  # '?'
        0x40: (28, 34, 46, 42, 46, 32, 28),  # '@'
        0x41: (28, 34, 34, 34, 62, 34, 34),  # 'A'
        0x42: (60, 34, 34, 60, 34, 34, 60),  # 'B'
        0x43: (28, 34, 32, 32, 32, 34, 28),  # 'C'
        0x44: (60, 34, 34, 34, 34, 34, 60),  # 'D'
        0x45: (62, 32, 32, 60, 32, 32, 62),  # 'E'
        0x46: (62, 32, 32, 60, 32, 32, 32),  # 'F'
        0x47: (28, 34, 32, 46, 34, 34, 28),  # 'G'
        0x48: (34, 34, 34, 62, 34, 34, 34),  # 'H'
        0x49: (28, 8, 8, 8, 8, 8, 28),  # 'I'
        0x4A: (14, 4, 4, 4, 36, 36, 24),  # 'J'
        0x4B: (34, 36, 40, 48, 40, 36, 34),  # 'K'
        0x4C: (32, 32, 32, 32, 32, 32, 62),  # 'L'
        0x4D: (34, 54, 42, 42, 34, 34, 34),  # 'M'
        0x4E: (34, 50, 42, 38, 34, 34, 34),  # 'N'
        0x4F: (28, 34, 34, 34, 34, 34, 28),  # 'O'
        0x50: (60, 34, 34, 60, 32, 32, 32),  # 'P'
        0x51: (28, 34, 34, 34, 42, 36, 26),  # 'Q'
        0x52: (60, 34, 34, 60, 40, 36, 34),  # 'R'
        0x53: (30, 32, 32, 28, 2, 2, 60),  # 'S'
        0x54: (62, 8, 8, 8, 8, 8, 8),  # 'T'
        0x55: (34, 34, 34, 34, 34, 34, 28),  # 'U'
        0x56: (34, 34, 34, 34, 34, 20, 8),  # 'V'
        0x57: (34, 34, 34, 42, 42, 42, 20),  # 'W'
        0x58: (34, 34, 20, 8, 20, 34, 34),  # 'X'
        0x59: (34, 34, 20, 8, 8, 8, 8),  # 'Y'
        0x5A: (62, 2, 4, 8, 16, 32, 62),  # 'Z'
        0x5B: (28, 16, 16, 16, 16, 16, 28),  # '['
        0x5C: (32, 16, 8, 4, 2, 0, 0),  # '\\'
        0x5D: (28, 4, 4, 4, 4, 4, 28),  # ']'
        0x5E: (8, 20, 34, 0, 0, 0, 0),  # '^'
        0x5F: (0, 0, 0, 0, 0, 0, 62),  # '_'
    }

    def __init__(
        self,
        *,
        serial: bool = False,
        baud_rate: int = 1200,
        printer_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if baud_rate not in self.VALID_BAUD_RATES:
            raise ValueError("unsupported 8295 baud rate")
        self.serial = bool(serial)
        self.baud_rate = baud_rate
        self.printer_callback = printer_callback
        self.buffer = deque()
        self.printed: list[dict[str, Any]] = []
        self.current_line = bytearray()
        self.line_feed_count = 0
        self.line_number = 0
        self.column = 0
        self.tabs = [8, 16, 24]
        self.density_cpi = 12
        self.double_width = False
        self.strobe_width_us = 200
        self.gp1 = True
        self.gp2 = True
        self.home_right = False
        self.top_of_form_active = False
        self.dma_remaining = 0
        self.dma_request = False
        self.interrupt = False
        self.busy = False
        self.error = False
        self.timing_phase = "idle"
        self.timing_remaining_us = 0.0
        self.timing_events: list[dict[str, Any]] = []
        self._timing_accumulator_us = 0.0
        self._pending_parameter: str | None = None
        self._pending_parameter_bytes = 0
        self._pending_parameter_value = 0
        self._host_input_value: int | None = None
        self.reset()

    @property
    def host_timing_ns(self) -> dict[str, int | float]:
        """Return documented parallel-host AC timing boundaries."""
        return dict(self.HOST_AC_TIMING_NS)

    @property
    def buffer_count(self) -> int:
        return len(self.buffer)

    @property
    def ready(self) -> bool:
        return not self.busy and len(self.buffer) < self.BUFFER_SIZE

    @property
    def irq(self) -> bool:
        """Return the documented parallel-mode host IRQ state."""
        return not self.serial and self.ready and not self.input_buffer_full

    @property
    def input_buffer_full(self) -> bool:
        """Return the documented host input-buffer-full state."""
        return self._host_input_value is not None

    def _set_parameter(self, name: str, count: int = 1) -> None:
        self._pending_parameter = name
        self._pending_parameter_bytes = count
        self._pending_parameter_value = 0

    def _accept_parameter(self, value: int) -> bool:
        if self._pending_parameter is None:
            return False
        value &= 0xFF
        name = self._pending_parameter
        if name == "dma_count":
            shift = 8 * (2 - self._pending_parameter_bytes)
            self._pending_parameter_value |= value << shift
        else:
            self._pending_parameter_value = value
        self._pending_parameter_bytes -= 1
        if self._pending_parameter_bytes:
            return True
        value = self._pending_parameter_value
        self._pending_parameter = None
        self._pending_parameter_value = 0
        if name.startswith("tab"):
            index = int(name[-1])
            self.tabs[index] = min(255, value)
        elif name == "line_feeds":
            self._line_feed(value)
        elif name == "strobe":
            self.strobe_width_us = self.STROBE_WIDTH_US[value & 7]
        elif name == "dma_count":
            self.dma_remaining = value
            self.dma_request = value > 0
        return True

    def write_command(self, command: int) -> None:
        command &= 0xFF
        if self._pending_parameter is not None:
            self.error = True
            return
        if command == self.CMD_SET_GP1:
            self.gp1 = True
        elif command == self.CMD_SET_GP2:
            self.gp2 = True
        elif command == self.CMD_CLEAR_GP1:
            self.gp1 = False
        elif command == self.CMD_CLEAR_GP2:
            self.gp2 = False
        elif command == self.CMD_RESET:
            self.reset()
        elif command == self.CMD_DENSITY_10:
            self.density_cpi = 10
            self.double_width = False
        elif command == self.CMD_DENSITY_12:
            self.density_cpi = 12
            self.double_width = False
        elif command == self.CMD_DOUBLE_WIDTH:
            self.double_width = True
        elif command == self.CMD_ENABLE_DMA:
            self._set_parameter("dma_count", 2)
        elif command == self.CMD_TAB:
            self._tab()
        elif command == self.CMD_LINE_FEED:
            self._line_feed(1)
        elif command == self.CMD_MULTI_LINE_FEED:
            self._set_parameter("line_feeds")
        elif command == self.CMD_TOP_OF_FORM:
            self.top_of_form_active = True
        elif command == self.CMD_CARRIAGE_RETURN:
            self._print_line()
        elif command in (self.CMD_SET_TAB1, self.CMD_SET_TAB2, self.CMD_SET_TAB3):
            self._set_parameter(f"tab{command - self.CMD_SET_TAB1}")
        elif command == self.CMD_HOME_RIGHT:
            self.home_right = True
        elif command == self.CMD_SET_STROBE_WIDTH:
            self._set_parameter("strobe")
        else:
            self.error = True

    def write_data(self, value: int) -> None:
        value &= 0xFF
        if self._pending_parameter is not None:
            self._accept_parameter(value)
            return
        if value < 0x20:
            self.write_command(value)
            return
        if len(self.buffer) >= self.BUFFER_SIZE:
            self.error = True
            self.interrupt = True
            return
        self.buffer.append(value)
        self.current_line.append(value)
        self.column += 1
        if len(self.buffer) >= self.BUFFER_SIZE:
            self._print_line()

    def host_write(self, value: int, *, a0: int = 0, cs: bool = True) -> None:
        """Latch one byte through the documented parallel host input register.

        ``cs`` is expressed as asserted/deasserted rather than the active-low
        electrical level. A0=0 selects the input data register. The byte is
        consumed by :meth:`service_host_input`, allowing the documented IBF
        status bit to remain observable between host write and device consume.
        """
        if not cs:
            return
        if a0 & 1:
            raise ValueError("8295 parallel host writes require A0=0")
        if self.input_buffer_full:
            self.error = True
            return
        self._host_input_value = value & 0xFF

    def service_host_input(self) -> bool:
        """Consume a byte previously latched by :meth:`host_write`."""
        if self._host_input_value is None:
            return False
        value = self._host_input_value
        self._host_input_value = None
        self.write_data(value)
        return True

    def host_read_status(self, *, a0: int = 1, cs: bool = True) -> int:
        """Read the documented parallel output-status register."""
        if not cs:
            return 0xFF
        if not (a0 & 1):
            raise ValueError("8295 parallel status reads require A0=1")
        value = 0
        if self._pending_parameter is not None:
            value |= self.HOST_STATUS_PA
        if self.dma_remaining > 0:
            value |= self.HOST_STATUS_DE
        if self.input_buffer_full:
            value |= self.HOST_STATUS_IBF
        return value

    def receive_serial_byte(self, value: int) -> None:
        if not self.serial:
            raise RuntimeError("8295 is configured for parallel host input")
        self.write_data(value)

    def feed_dma(self, data: bytes | bytearray) -> int:
        """Accept one logical DMA burst from the host DMA controller.

        Intel documents that DE remains set for the programmed transfer and
        that completion clears DE, returns the 8295 to non-DMA operation, and
        asserts IRQ. The model treats one call as the bytes acknowledged by
        the DMA controller; no electrical DACK waveform is synthesized here.
        """
        if not self.dma_request:
            return 0
        count = min(len(data), self.dma_remaining)
        for value in data[:count]:
            self.write_data(value)
        self.dma_remaining -= count
        if self.dma_remaining == 0:
            self.dma_request = False
            self.interrupt = True
        else:
            self.dma_request = True
        return count

    def _tab(self) -> None:
        next_stops = [stop for stop in self.tabs if stop > self.column]
        target = next_stops[0] if next_stops else self.column + 1
        spaces = max(1, target - self.column)
        for _ in range(spaces):
            if len(self.buffer) >= self.BUFFER_SIZE:
                self._print_line()
            self.buffer.append(0x20)
            self.current_line.append(0x20)
            self.column += 1

    def _line_feed(self, count: int) -> None:
        self.line_feed_count += max(0, count)
        self.line_number += max(0, count)
        self.column = 0

    def _record_timing_event(self, signal: str, active: bool) -> None:
        self.timing_events.append({"signal": signal, "active": bool(active)})

    def _start_printer_timing(self) -> None:
        self.busy = True
        self.timing_phase = "print_delay"
        self.timing_remaining_us = float(self.PRINT_DELAY_US)
        self._record_timing_event("motor_drive", True)

    def _advance_printer_timing(self, elapsed_us: float) -> None:
        while elapsed_us > 0 and self.timing_phase != "idle":
            step = min(elapsed_us, self.timing_remaining_us)
            self.timing_remaining_us -= step
            elapsed_us -= step
            if self.timing_remaining_us > 0:
                continue
            if self.timing_phase == "print_delay":
                self.timing_phase = "solenoid_setup"
                self.timing_remaining_us = float(self.SOLENOID_DATA_SETUP_US)
                self._record_timing_event("solenoid_data", True)
            elif self.timing_phase == "solenoid_setup":
                self.timing_phase = "solenoid_strobe"
                self.timing_remaining_us = float(self.strobe_width_us)
                self._record_timing_event("solenoid_strobe", True)
            elif self.timing_phase == "solenoid_strobe":
                self.timing_phase = "solenoid_hold"
                self.timing_remaining_us = float(self.SOLENOID_DATA_HOLD_US)
                self._record_timing_event("solenoid_strobe", False)
            elif self.timing_phase == "solenoid_hold":
                self.timing_phase = "motor_hold"
                self.timing_remaining_us = float(self.MOTOR_HOLD_US)
                self._record_timing_event("solenoid_data", False)
            elif self.timing_phase == "motor_hold":
                self.timing_phase = "pfeed_setup"
                self.timing_remaining_us = float(self.PFEED_SETUP_US)
                self._record_timing_event("home", True)
            elif self.timing_phase == "pfeed_setup":
                self.timing_phase = "pfm_hold"
                self.timing_remaining_us = float(self.PFM_HOLD_US)
                self._record_timing_event("pfeed", True)
            elif self.timing_phase == "pfm_hold":
                self.timing_phase = "idle"
                self.timing_remaining_us = 0.0
                self.busy = False
                self._record_timing_event("pfeed", False)
                self._record_timing_event("home", False)
                self._record_timing_event("motor_drive", False)

    def _print_line(self) -> None:
        if not self.current_line:
            self._line_feed(1)
            return
        record = {
            "data": bytes(self.current_line),
            "density_cpi": self.density_cpi,
            "double_width": self.double_width,
            "strobe_width_us": self.strobe_width_us,
            "home_right": self.home_right,
            "line": self.line_number,
        }
        self.printed.append(record)
        self._start_printer_timing()
        if self.printer_callback is not None:
            self.printer_callback(dict(record))
        self.buffer.clear()
        self.current_line.clear()
        self.column = 0
        self.line_number += 1
        self.interrupt = True

    def set_top_of_form(self, active: bool) -> None:
        self.top_of_form_active = bool(active)
        if self.top_of_form_active:
            self._line_feed(1)

    def set_serial_mode(self, enabled: bool, *, baud_rate: int | None = None) -> None:
        if baud_rate is not None:
            if baud_rate not in self.VALID_BAUD_RATES:
                raise ValueError("unsupported 8295 baud rate")
            self.baud_rate = baud_rate
        self.serial = bool(enabled)

    def read_status(self) -> int:
        value = 0
        if self.ready:
            value |= self.STATUS_READY
        if len(self.buffer) >= self.BUFFER_SIZE:
            value |= self.STATUS_BUFFER_FULL
        if self.dma_request:
            value |= self.STATUS_DMA_REQUEST
        if self.interrupt:
            value |= self.STATUS_IRQ
        if self.top_of_form_active:
            value |= self.STATUS_TOP_OF_FORM
        if self.busy:
            value |= self.STATUS_BUSY
        if self.error:
            value |= self.STATUS_ERROR
        return value

    def peek(self, port: int = 0) -> int:
        return self.read_status() if (port & 1) else (self.buffer[0] if self.buffer else 0)

    def read_data(self) -> int:
        if not self.buffer:
            return 0
        return self.buffer.popleft()

    def character_glyph(self, value: int) -> tuple[int, ...]:
        """Return the functional replacement 7-row glyph for an ASCII character.

        The returned table is a generic 5x7 font centered in a 7-bit row. It
        is intentionally not claimed to reproduce the Intel 8295 mask ROM.
        Replace ``GENERIC_CHARACTER_ROM`` when an authoritative ROM dump or
        bitmap transcription becomes available.
        """
        value &= 0x7F
        if not 0x20 <= value <= 0x5F:
            raise ValueError("8295 character generator accepts ASCII 20h-5Fh")
        return self.GENERIC_CHARACTER_ROM[value]

    def acknowledge_interrupt(self) -> None:
        self.interrupt = False

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must be non-negative")
        self._timing_accumulator_us += cycles * 1_000_000 / self.CLOCK_HZ
        elapsed_us = self._timing_accumulator_us
        self._timing_accumulator_us = 0.0
        self._advance_printer_timing(elapsed_us)

    def reset(self) -> None:
        self.buffer.clear()
        self.printed = []
        self.current_line = bytearray()
        self.line_feed_count = 0
        self.line_number = 0
        self.column = 0
        self.tabs = [8, 16, 24]
        self.density_cpi = 12
        self.double_width = False
        self.strobe_width_us = 200
        self.gp1 = True
        self.gp2 = True
        self.home_right = False
        self.top_of_form_active = False
        self.dma_remaining = 0
        self.dma_request = False
        self.interrupt = False
        self.busy = False
        self.error = False
        self.timing_phase = "idle"
        self.timing_remaining_us = 0.0
        self.timing_events = []
        self._timing_accumulator_us = 0.0
        self._pending_parameter = None
        self._pending_parameter_bytes = 0
        self._pending_parameter_value = 0
        self._host_input_value = None

    def save_state(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "baud_rate": self.baud_rate,
            "buffer": list(self.buffer),
            "printed": list(self.printed),
            "current_line": list(self.current_line),
            "line_feed_count": self.line_feed_count,
            "line_number": self.line_number,
            "column": self.column,
            "tabs": list(self.tabs),
            "density_cpi": self.density_cpi,
            "double_width": self.double_width,
            "strobe_width_us": self.strobe_width_us,
            "gp1": self.gp1,
            "gp2": self.gp2,
            "home_right": self.home_right,
            "top_of_form_active": self.top_of_form_active,
            "dma_remaining": self.dma_remaining,
            "dma_request": self.dma_request,
            "interrupt": self.interrupt,
            "busy": self.busy,
            "error": self.error,
            "timing_phase": self.timing_phase,
            "timing_remaining_us": self.timing_remaining_us,
            "timing_events": list(self.timing_events),
            "timing_accumulator_us": self._timing_accumulator_us,
            "pending_parameter": self._pending_parameter,
            "pending_parameter_bytes": self._pending_parameter_bytes,
            "pending_parameter_value": self._pending_parameter_value,
            "host_input_value": self._host_input_value,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.serial = bool(state.get("serial", self.serial))
        self.baud_rate = int(state.get("baud_rate", self.baud_rate))
        if self.baud_rate not in self.VALID_BAUD_RATES:
            raise ValueError("invalid 8295 baud rate state")
        self.buffer = deque(int(x) & 0xFF for x in state.get("buffer", []))
        self.printed = list(state.get("printed", []))
        self.current_line = bytearray(int(x) & 0xFF for x in state.get("current_line", []))
        self.line_feed_count = int(state.get("line_feed_count", 0))
        self.line_number = int(state.get("line_number", 0))
        self.column = int(state.get("column", 0))
        self.tabs = [int(x) & 0xFF for x in state.get("tabs", [8, 16, 24])]
        self.density_cpi = int(state.get("density_cpi", 12))
        self.double_width = bool(state.get("double_width", False))
        self.strobe_width_us = int(state.get("strobe_width_us", 200))
        self.gp1 = bool(state.get("gp1", True))
        self.gp2 = bool(state.get("gp2", True))
        self.home_right = bool(state.get("home_right", False))
        self.top_of_form_active = bool(state.get("top_of_form_active", False))
        self.dma_remaining = max(0, int(state.get("dma_remaining", 0)))
        self.dma_request = bool(state.get("dma_request", False))
        self.interrupt = bool(state.get("interrupt", False))
        self.busy = bool(state.get("busy", False))
        self.error = bool(state.get("error", False))
        self.timing_phase = str(state.get("timing_phase", "idle"))
        self.timing_remaining_us = float(state.get("timing_remaining_us", 0.0))
        self.timing_events = list(state.get("timing_events", []))
        self._timing_accumulator_us = float(state.get("timing_accumulator_us", 0.0))
        self._pending_parameter = state.get("pending_parameter")
        self._pending_parameter_bytes = int(state.get("pending_parameter_bytes", 0))
        self._pending_parameter_value = int(state.get("pending_parameter_value", 0))
        host_input = state.get("host_input_value")
        self._host_input_value = None if host_input is None else int(host_input) & 0xFF
