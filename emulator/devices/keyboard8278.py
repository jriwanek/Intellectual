# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8278(Device):
    """Logical Intel 8278 programmable keyboard/display interface.

    Models the CPU-visible command/data interface, 16x4 display RAM,
    eight-entry keyboard FIFO, keyboard modes, display entry direction,
    status flags, and interrupt behavior. Keyboard matrix debounce, scan
    waveforms, capacitive-keyboard analog timing, and display multiplex
    timing remain outside this functional model.
    """

    name = "intel-8278"

    DATA = 0
    COMMAND_STATUS = 1

    CMD_MODE_SET = 0x00
    CMD_WRITE_DISPLAY = 0x20
    CMD_READ_FIFO = 0x40
    CMD_READ_DISPLAY = 0x60
    CMD_CLEAR_BLANK = 0xB0

    STATUS_FIFO_MASK = 0x0F
    STATUS_BUSY = 0x10
    STATUS_KEYBOARD_ERROR = 0x20
    STATUS_INPUT_BUFFER_FULL = 0x40
    STATUS_OUTPUT_BUFFER_FULL = 0x80

    def __init__(self) -> None:
        self.mode_command = 0
        self.keyboard_special_function = False
        self.right_entry = False
        self.irq_disabled = False
        self.multiple_key_error_enabled = True
        self.display_digits = 16
        self.display_ram = bytearray(16)
        self.display_address = 0
        self.display_auto_increment = False
        self.display_write_mode = False
        self.display_read_mode = False
        self.fifo: deque[int] = deque(maxlen=8)
        self.keyboard_error = False
        self.input_buffer_full = False
        self.output_buffer_full = False
        self.busy = False
        self.blank = True
        self._last_fifo_value = 0
        self._last_display_value = 0
        self._keyboard_state = bytearray(16)
        self._keyboard_candidate = bytearray(16)
        self._keyboard_candidate_valid = False
        self.scan_cycles = 0
        self.tone_active = False
        self.tone_remaining_ms = 0
        self.display_scan_index = 0
        self.display_scan_output = 0
        self.display_scan_output_enabled = False
        self.display_scan_elapsed_ms = 0.0
        self.display_scan_period_ms = 0.75
        self.hys_output = True
        self.kcl_pulse = False
        self.sync_output = False
        self.capacitive_key_recorded = False
        self._irq_observers: list[Callable[[], None]] = []

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._irq_observers:
            self._irq_observers.append(observer)

    def _raise_irq(self) -> None:
        if self.irq_disabled:
            return
        for observer in tuple(self._irq_observers):
            observer()

    def write(self, offset: int, value: int) -> None:
        value &= 0xFF
        if offset == self.DATA:
            self._write_data(value)
        elif offset == self.COMMAND_STATUS:
            self.write_command(value)

    def read(self, offset: int) -> int:
        if offset == self.DATA:
            return self._read_data()
        if offset == self.COMMAND_STATUS:
            return self.read_status()
        return 0xFF

    def write_command(self, value: int) -> None:
        value &= 0xFF
        self.busy = True
        self.input_buffer_full = True
        if (value & 0xE0) == self.CMD_MODE_SET:
            self.mode_command = value
            self.keyboard_special_function = bool(value & 0x01)
            self.right_entry = bool(value & 0x02)
            self.irq_disabled = bool(value & 0x04)
            self.multiple_key_error_enabled = not bool(value & 0x08)
            self.display_digits = 8 if value & 0x10 else 16
            self.display_write_mode = False
            self.display_read_mode = False
        elif (value & 0xE0) == self.CMD_WRITE_DISPLAY:
            self.display_address = value & 0x0F
            self.display_auto_increment = bool(value & 0x10)
            self.display_write_mode = True
            self.display_read_mode = False
        elif (value & 0xE0) == self.CMD_READ_FIFO:
            self.display_write_mode = False
            self.display_read_mode = False
        elif (value & 0xE0) == self.CMD_READ_DISPLAY:
            self.display_address = value & 0x0F
            self.display_auto_increment = bool(value & 0x10)
            self.display_read_mode = True
            self.display_write_mode = False
        elif (value & 0xF0) == self.CMD_CLEAR_BLANK:
            self._clear_blank_command(value)
        else:
            self.keyboard_error = True
        self.busy = False
        self.input_buffer_full = False
        self.output_buffer_full = bool(self.fifo) or self.display_read_mode

    def _clear_blank_command(self, value: int) -> None:
        unblank = bool(value & 0x10)
        blank_display = bool(value & 0x08)
        clear_display = bool(value & 0x04)
        clear_fifo = bool(value & 0x02)
        clear_error = bool(value & 0x01)
        if clear_error:
            self.keyboard_error = False
        if clear_fifo:
            self.fifo.clear()
            self.output_buffer_full = False
        if clear_display:
            self.display_ram[:] = b"\xff" * len(self.display_ram)
        if blank_display:
            self.blank = True
        elif unblank:
            self.blank = False

    def _write_data(self, value: int) -> None:
        self.busy = True
        self.input_buffer_full = True
        if self.display_write_mode:
            self._write_display(value)
        else:
            self.keyboard_error = True
        self.busy = False
        self.input_buffer_full = False

    def _write_display(self, value: int) -> None:
        address = self.display_address & 0x0F
        if self.right_entry:
            if self.display_auto_increment:
                self.display_ram[address] = value
            else:
                self._shift_right_entry(value)
        else:
            self.display_ram[address] = value
        self._last_display_value = value
        if self.display_auto_increment:
            self.display_address = (address + 1) & 0x0F

    def _shift_right_entry(self, value: int) -> None:
        start = min(self.display_digits, 16)
        if start > 1:
            self.display_ram[1:start] = self.display_ram[0 : start - 1]
        self.display_ram[0] = value

    def _read_data(self) -> int:
        if self.display_read_mode:
            value = self.display_ram[self.display_address & 0x0F]
            self._last_display_value = value
            if self.display_auto_increment:
                self.display_address = (self.display_address + 1) & 0x0F
            self.output_buffer_full = True
            return value
        if self.fifo:
            value = self.fifo.popleft()
            self._last_fifo_value = value
            self.output_buffer_full = bool(self.fifo)
            return value
        self.output_buffer_full = False
        return self._last_fifo_value

    def read_status(self) -> int:
        value = len(self.fifo) & self.STATUS_FIFO_MASK
        if self.busy:
            value |= self.STATUS_BUSY
        if self.keyboard_error:
            value |= self.STATUS_KEYBOARD_ERROR
        if self.input_buffer_full:
            value |= self.STATUS_INPUT_BUFFER_FULL
        if self.output_buffer_full:
            value |= self.STATUS_OUTPUT_BUFFER_FULL
        return value

    def peek(self, offset: int = 0) -> int:
        if offset == self.DATA:
            if self.display_read_mode:
                return self.display_ram[self.display_address & 0x0F]
            return self.fifo[0] if self.fifo else self._last_fifo_value
        if offset == self.COMMAND_STATUS:
            return self.read_status()
        return 0xFF

    def signal_key(self, row: int, column: int, *, released: bool = False) -> bool:
        """Inject a debounced key event from a logical matrix position.

        The 8278 encodes the keyboard position as one MSB special-function/
        release bit, four column bits, and three row bits.
        """
        row &= 0x07
        column &= 0x0F
        value = (0x80 if self.keyboard_special_function and released else 0) | (column << 3) | row
        return self.push_key_code(value)

    def push_key_code(self, value: int) -> bool:
        value &= 0xFF
        if len(self.fifo) >= 8:
            self.keyboard_error = True
            self.output_buffer_full = True
            return False
        self.fifo.append(value)
        self.output_buffer_full = True
        self._raise_irq()
        return True

    def signal_key_closure(self, row: int, column: int) -> bool:
        return self.signal_key(row, column, released=False)

    def scan_matrix(self, matrix: list[list[bool]]) -> bool:
        """Process one complete 8-row by 16-column keyboard scan.

        The 8278 waits for a full 128-key scan before accepting a changed
        closure.  This method models that logical debounce boundary without
        attempting to reproduce the analog HYS/KCL waveform.  A changed
        matrix must be observed identically on two consecutive complete
        scans before the changed keys are committed.
        """
        if len(matrix) != 8 or any(len(row) != 16 for row in matrix):
            raise ValueError("8278 keyboard matrix must be 8 rows by 16 columns")
        packed = bytearray(16)
        for row, values in enumerate(matrix):
            for column, pressed in enumerate(values):
                if pressed:
                    packed[column] |= 1 << row
        self.scan_cycles += 1
        if not self._keyboard_candidate_valid or packed != self._keyboard_candidate:
            self._keyboard_candidate = packed
            self._keyboard_candidate_valid = True
            return False
        changed = packed != self._keyboard_state
        if not changed:
            return False
        pressed = []
        released = []
        for column in range(16):
            before = self._keyboard_state[column]
            after = packed[column]
            for row in range(8):
                old = bool(before & (1 << row))
                new = bool(after & (1 << row))
                if old != new:
                    (pressed if new else released).append((row, column))
        if len(pressed) > 1 and self.multiple_key_error_enabled:
            self.keyboard_error = True
            self.tone_active = True
            self.tone_remaining_ms = 10
            self._raise_irq()
            return False
        self._keyboard_state = packed
        for row, column in pressed:
            if not self.signal_key_closure(row, column):
                return False
        if self.keyboard_special_function:
            for row, column in released:
                if not self.signal_key_release(row, column):
                    return False
        return bool(pressed or released)

    def capacitive_scan_step(self, key_detected: bool) -> bool:
        """Advance one logical capacitive-keyboard detector step.

        Intel documents KCL as the detector reset/key-clock output, HYS as
        the hysteresis state for the currently scanned key, and SYNC as a
        400 kHz detector signal. This models their logical sequencing only;
        detector charge/discharge behavior remains outside this model.
        """
        self.kcl_pulse = True
        self.capacitive_key_recorded = bool(key_detected) and self.hys_output is False
        self.hys_output = not bool(key_detected)
        self.kcl_pulse = False
        self.sync_output = True
        return self.capacitive_key_recorded

    def display_scan_step(self) -> int:
        """Advance one documented display multiplex character boundary.

        Intel documents a new B0-B3 display value at each M6-M3 scan change
        and blanking while the column-select lines change. This models those
        logical boundaries without attempting to reproduce analog waveform
        rise/fall times.
        """
        self.display_scan_output_enabled = False
        limit = min(self.display_digits, 16)
        if limit <= 0:
            self.display_scan_index = 0
            self.display_scan_output = 0
            return 0
        self.display_scan_index %= limit
        self.display_scan_output = self.display_ram[self.display_scan_index] & 0x0F
        self.display_scan_index = (self.display_scan_index + 1) % limit
        self.display_scan_output_enabled = not self.blank
        return self.display_scan_output

    def tick(self, cycles: int | float) -> None:
        """Advance the logical keyboard/display time base in milliseconds."""
        cycles = float(cycles)
        if cycles < 0:
            raise ValueError("8278 tick cycles must be non-negative")
        if self.tone_remaining_ms:
            self.tone_remaining_ms = max(0, self.tone_remaining_ms - int(cycles))
            self.tone_active = self.tone_remaining_ms != 0
        self.display_scan_elapsed_ms += cycles
        while self.display_scan_elapsed_ms >= self.display_scan_period_ms:
            self.display_scan_elapsed_ms -= self.display_scan_period_ms
            self.display_scan_step()

    def signal_key_release(self, row: int, column: int) -> bool:
        return self.signal_key(row, column, released=True)

    def display_data(self) -> bytes:
        return bytes(self.display_ram[: self.display_digits])

    def reset(self) -> None:
        self.__init__()

    def save_state(self) -> dict[str, Any]:
        return {
            "mode_command": self.mode_command,
            "keyboard_special_function": self.keyboard_special_function,
            "right_entry": self.right_entry,
            "irq_disabled": self.irq_disabled,
            "multiple_key_error_enabled": self.multiple_key_error_enabled,
            "display_digits": self.display_digits,
            "display_ram": bytes(self.display_ram),
            "display_address": self.display_address,
            "display_auto_increment": self.display_auto_increment,
            "display_write_mode": self.display_write_mode,
            "display_read_mode": self.display_read_mode,
            "fifo": list(self.fifo),
            "keyboard_error": self.keyboard_error,
            "input_buffer_full": self.input_buffer_full,
            "output_buffer_full": self.output_buffer_full,
            "busy": self.busy,
            "blank": self.blank,
            "last_fifo_value": self._last_fifo_value,
            "last_display_value": self._last_display_value,
            "keyboard_state": bytes(self._keyboard_state),
            "keyboard_candidate": bytes(self._keyboard_candidate),
            "_keyboard_candidate_valid": self._keyboard_candidate_valid,
            "scan_cycles": self.scan_cycles,
            "tone_active": self.tone_active,
            "tone_remaining_ms": self.tone_remaining_ms,
            "display_scan_index": self.display_scan_index,
            "display_scan_output": self.display_scan_output,
            "display_scan_output_enabled": self.display_scan_output_enabled,
            "display_scan_elapsed_ms": self.display_scan_elapsed_ms,
            "display_scan_period_ms": self.display_scan_period_ms,
            "hys_output": self.hys_output,
            "kcl_pulse": self.kcl_pulse,
            "sync_output": self.sync_output,
            "capacitive_key_recorded": self.capacitive_key_recorded,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.__init__()
        for key, value in state.items():
            if key == "display_ram":
                self.display_ram = bytearray(value)
            elif key == "keyboard_state":
                self._keyboard_state = bytearray(value)
            elif key == "keyboard_candidate":
                self._keyboard_candidate = bytearray(value)
            elif key == "fifo":
                self.fifo = deque((int(item) & 0xFF for item in value), maxlen=8)
            elif hasattr(self, key):
                setattr(self, key, value)


class Intel8278IOAdapter(Device):
    """Two-port CPU adapter for the 8278 data and command/status registers."""

    name = "intel-8278-io"

    def __init__(self, device: Intel8278, base_port: int) -> None:
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write(port - self.base_port, value)

    def peek(self, port: int) -> int:
        return self.device.peek(port - self.base_port)
