# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8279(Device):
    """Logical Intel 8279 programmable keyboard/display interface.

    Models the CPU-visible command/data interface, keyboard FIFO, display RAM,
    sensor RAM, keyboard/display mode selection, and IRQ behavior.  Scan-line
    electrical timing, debounce waveforms, and display multiplex timing remain
    outside this functional model.
    """

    name = "intel-8279"

    DATA = 0
    COMMAND_STATUS = 1

    CMD_MODE_SET = 0x00
    CMD_CLOCK = 0x20
    CMD_READ_FIFO = 0x40
    CMD_READ_DISPLAY = 0x60
    CMD_WRITE_DISPLAY = 0x80
    CMD_DISPLAY_INHIBIT = 0xA0
    CMD_CLEAR = 0xC0
    CMD_END_INTERRUPT = 0xE0

    STATUS_DISPLAY_UNAVAILABLE = 0x80
    STATUS_SENSOR_ERROR = 0x40
    STATUS_FIFO_OVERRUN = 0x20
    STATUS_FIFO_UNDERRUN = 0x10

    DISPLAY_MODES = ("8-left", "16-left", "8-right", "16-right")
    KEYBOARD_MODES = (
        "encoded-2key",
        "decoded-2key",
        "encoded-nkey",
        "decoded-nkey",
        "encoded-sensor",
        "decoded-sensor",
        "strobed-encoded",
        "strobed-decoded",
    )

    def __init__(self) -> None:
        self.mode_command = 0
        self.display_mode = 0
        self.keyboard_mode = 0
        self.clock_command = 0x00
        self.prescaler = 0
        self.display_ram = bytearray(16)
        self.fifo: deque[int] = deque(maxlen=8)
        self.sensor_ram = bytearray(8)
        self.display_address = 0
        self.sensor_address = 0
        self.auto_increment = False
        self.data_mode = "fifo"
        self.display_inhibit_a = False
        self.display_inhibit_b = False
        self.display_blank_a = False
        self.display_blank_b = False
        self.blank_code = 0x00
        self.display_unavailable = False
        self.fifo_overrun = False
        self.fifo_underrun = False
        self.sensor_error = False
        self.irq = False
        self._irq_observers: list[Callable[[], None]] = []

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._irq_observers:
            self._irq_observers.append(observer)

    def _raise_irq(self) -> None:
        self.irq = True
        for observer in tuple(self._irq_observers):
            observer()

    def write(self, offset: int, value: int) -> None:
        if offset == self.DATA:
            self._write_data(value & 0xFF)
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
        command = value & 0xE0
        if command == self.CMD_MODE_SET:
            self.mode_command = value
            self.display_mode = (value >> 3) & 0x03
            self.keyboard_mode = value & 0x07
        elif command == self.CMD_CLOCK:
            self.clock_command = value
            self.prescaler = value & 0x1F
        elif command == self.CMD_READ_FIFO:
            self.data_mode = "sensor" if self.keyboard_mode in (4, 5) else "fifo"
            self.sensor_address = value & 0x07
            self.auto_increment = bool(value & 0x10)
        elif command == self.CMD_READ_DISPLAY:
            self.data_mode = "display-read"
            self.display_address = value & 0x0F
            self.auto_increment = bool(value & 0x10)
        elif command == self.CMD_WRITE_DISPLAY:
            self.data_mode = "display-write"
            self.display_address = value & 0x0F
            self.auto_increment = bool(value & 0x10)
        elif command == self.CMD_DISPLAY_INHIBIT:
            self.display_inhibit_a = bool(value & 0x08)
            self.display_inhibit_b = bool(value & 0x04)
            self.display_blank_a = bool(value & 0x02)
            self.display_blank_b = bool(value & 0x01)
        elif command == self.CMD_CLEAR:
            self._clear_command(value)
        elif command == self.CMD_END_INTERRUPT:
            self.irq = False
            self.sensor_error = False

    def _clear_command(self, value: int) -> None:
        cd = (value >> 4) & 0x07
        clear_display = bool(cd & 0x04) or bool(value & 0x01)
        clear_fifo = bool(value & 0x02) or bool(value & 0x01)
        if clear_display:
            code = cd & 0x03
            self.blank_code = 0x00 if code in (0, 1) else 0x20 if code == 2 else 0xFF
            self.display_ram[:] = bytes([self.blank_code]) * len(self.display_ram)
        if clear_fifo:
            self.fifo.clear()
            self.fifo_overrun = False
            self.fifo_underrun = False
            self.sensor_error = False
            self.sensor_address = 0
            self.irq = False

    def _write_data(self, value: int) -> None:
        if self.data_mode == "display-write":
            address = self.display_address & 0x0F
            if not (
                (address < 8 and self.display_inhibit_a)
                or (address >= 8 and self.display_inhibit_b)
            ):
                self.display_ram[address] = value
            if self.auto_increment:
                self.display_address = (address + 1) & 0x0F
            return
        if self.keyboard_mode in (6, 7):
            self._push_fifo(value)
            return
        self.fifo_overrun = True

    def _read_data(self) -> int:
        if self.data_mode == "display-read":
            value = self.display_ram[self.display_address & 0x0F]
            if self.auto_increment:
                self.display_address = (self.display_address + 1) & 0x0F
            return value
        if self.data_mode == "sensor":
            value = self.sensor_ram[self.sensor_address & 0x07]
            if self.auto_increment:
                self.sensor_address = (self.sensor_address + 1) & 0x07
            if not self.auto_increment:
                self.irq = False
            return value
        if not self.fifo:
            self.fifo_underrun = True
            return 0x00
        value = self.fifo.popleft()
        if not self.auto_increment:
            self.irq = False
        return value

    def _push_fifo(self, value: int) -> bool:
        if len(self.fifo) >= 8:
            self.fifo_overrun = True
            self._raise_irq()
            return False
        self.fifo.append(value & 0xFF)
        self._raise_irq()
        return True

    def signal_key(
        self, scan: int, return_line: int, *, shift: bool = False, control: bool = False
    ) -> bool:
        """Inject one decoded keyboard event into the logical FIFO."""
        scan &= 0x0F
        return_line &= 0x07
        value = (scan << 4) | return_line
        if shift:
            value |= 0x08
        if control:
            value |= 0x04
        return self._push_fifo(value)

    def signal_strobe(self, value: int) -> bool:
        if self.keyboard_mode not in (6, 7):
            return False
        return self._push_fifo(value)

    def update_sensor(self, row: int, value: int) -> None:
        row &= 0x07
        value &= 0xFF
        if self.sensor_ram[row] != value:
            self.sensor_ram[row] = value
            self.sensor_error = True
            if self.keyboard_mode in (4, 5):
                self._raise_irq()

    def read_status(self) -> int:
        value = len(self.fifo) & 0x0F
        if self.display_unavailable:
            value |= self.STATUS_DISPLAY_UNAVAILABLE
        if self.sensor_error:
            value |= self.STATUS_SENSOR_ERROR
        if self.fifo_overrun:
            value |= self.STATUS_FIFO_OVERRUN
        if self.fifo_underrun:
            value |= self.STATUS_FIFO_UNDERRUN
        return value

    def peek(self, offset: int = 0) -> int:
        if offset == self.DATA:
            if self.data_mode == "display-read":
                return self.display_ram[self.display_address & 0x0F]
            if self.data_mode == "sensor":
                return self.sensor_ram[self.sensor_address & 0x07]
            return self.fifo[0] if self.fifo else 0x00
        if offset == self.COMMAND_STATUS:
            return self.read_status()
        return 0xFF

    def display_data(self) -> bytes:
        length = 8 if self.display_mode in (0, 2) else 16
        return bytes(self.display_ram[:length])

    def reset(self) -> None:
        self.__init__()

    def save_state(self) -> dict[str, Any]:
        return {
            "mode_command": self.mode_command,
            "display_mode": self.display_mode,
            "keyboard_mode": self.keyboard_mode,
            "clock_command": self.clock_command,
            "prescaler": self.prescaler,
            "display_ram": bytes(self.display_ram),
            "fifo": list(self.fifo),
            "sensor_ram": bytes(self.sensor_ram),
            "display_address": self.display_address,
            "sensor_address": self.sensor_address,
            "auto_increment": self.auto_increment,
            "data_mode": self.data_mode,
            "display_inhibit_a": self.display_inhibit_a,
            "display_inhibit_b": self.display_inhibit_b,
            "display_blank_a": self.display_blank_a,
            "display_blank_b": self.display_blank_b,
            "blank_code": self.blank_code,
            "display_unavailable": self.display_unavailable,
            "fifo_overrun": self.fifo_overrun,
            "fifo_underrun": self.fifo_underrun,
            "sensor_error": self.sensor_error,
            "irq": self.irq,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.__init__()
        for key, value in state.items():
            if key == "display_ram":
                self.display_ram = bytearray(value)
            elif key == "sensor_ram":
                self.sensor_ram = bytearray(value)
            elif key == "fifo":
                self.fifo = deque((int(item) & 0xFF for item in value), maxlen=8)
            elif hasattr(self, key):
                setattr(self, key, value)


class Intel8279IOAdapter(Device):
    """Two-port CPU adapter for the 8279 data and command/status registers."""

    name = "intel-8279-io"

    def __init__(self, device: Intel8279, base_port: int) -> None:
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write(port - self.base_port, value)

    def peek(self, port: int) -> int:
        return self.device.peek(port - self.base_port)
