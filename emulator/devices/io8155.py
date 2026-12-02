# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8155(Device):
    """Intel 8155/8155H-compatible 256-byte RAM, PPI and 14-bit timer.

    This is a functional device model.  The RAM and programmed I/O behavior
    are exposed directly; Port A/B/C handshake pins are represented through
    their visible data/status latches rather than transistor-level signaling.
    """

    RAM_SIZE = 0x100
    COMMAND = 0
    PORT_A = 1
    PORT_B = 2
    PORT_C = 3
    TIMER_LSB = 4
    TIMER_MSB = 5

    def __init__(self) -> None:
        self.ram = bytearray(self.RAM_SIZE)
        self.control = 0x00
        self.port_a = 0
        self.port_b = 0
        self.port_c = 0
        self.input_a = 0
        self.input_b = 0
        self.input_c = 0
        self.a_bf = False
        self.b_bf = False
        self.a_intr = False
        self.b_intr = False
        self.a_stb = True
        self.b_stb = True
        self.timer_count = 0
        self.timer_reload = 0
        self.timer_mode = 0
        self.timer_running = False
        self.timer_stop_after_tc = False
        self.timer_output = False
        self.timer_status = False
        self.a_bf = self.b_bf = False
        self.a_intr = self.b_intr = False
        self.a_stb = self.b_stb = True
        self._timer_pending_count: int | None = None
        self._timer_pending_mode: int | None = None
        self._timer_write_low = True
        self._timer_phase_remaining = 0
        self._timer_pulse_remaining = 0
        self._observers: list[Callable[[str, int], None]] = []
        self._timer_observers: list[Callable[[bool], None]] = []

    @property
    def port_a_output(self) -> bool:
        return bool(self.control & 0x01)

    @property
    def port_b_output(self) -> bool:
        return bool(self.control & 0x02)

    @property
    def port_c_mode(self) -> int:
        return (self.control >> 2) & 0x03

    @property
    def port_c_output(self) -> bool:
        return self.port_c_mode == 0x01

    @property
    def port_a_interrupt_enabled(self) -> bool:
        return bool(self.control & 0x10)

    @property
    def port_b_interrupt_enabled(self) -> bool:
        return bool(self.control & 0x20)

    def add_output_observer(self, observer: Callable[[str, int], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def add_timer_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._timer_observers:
            self._timer_observers.append(observer)

    def _notify_output(self, port: str, value: int) -> None:
        for observer in tuple(self._observers):
            observer(port, value & 0xFF)

    def _notify_timer(self) -> None:
        for observer in tuple(self._timer_observers):
            observer(self.timer_output)

    def read_memory(self, offset: int) -> int:
        if not 0 <= offset < self.RAM_SIZE:
            raise IndexError(offset)
        return self.ram[offset]

    def peek_memory(self, offset: int) -> int:
        return self.read_memory(offset)

    def write_memory(self, offset: int, value: int) -> None:
        if not 0 <= offset < self.RAM_SIZE:
            raise IndexError(offset)
        if not 0 <= value <= 0xFF:
            raise ValueError("8155 RAM value must be an 8-bit integer")
        self.ram[offset] = value

    def _status(self) -> int:
        value = 0x40 if self.timer_status else 0
        if self.port_c_mode in (2, 3):
            value |= (0x01 if self.a_intr else 0) | (0x02 if self.a_bf else 0)
        if self.port_c_mode == 3:
            value |= (0x08 if self.b_intr else 0) | (0x10 if self.b_bf else 0)
        return value

    def read_io(self, offset: int) -> int:
        offset &= 0x07
        if offset == self.COMMAND:
            value = self._status()
            self.timer_status = False
            return value
        if offset == self.PORT_A:
            value = self.input_a if not self.port_a_output else self.port_a
            if not self.port_a_output and self.port_c_mode in (2, 3):
                self.a_bf = False
                self.a_intr = False
            return value
        if offset == self.PORT_B:
            value = self.input_b if not self.port_b_output else self.port_b
            if not self.port_b_output and self.port_c_mode == 3:
                self.b_bf = False
                self.b_intr = False
            return value
        if offset == self.PORT_C:
            if self.port_c_mode == 0:
                return self.input_c & 0x3F
            if self.port_c_mode == 1:
                return self.port_c & 0x3F
            return self._control_port_c_value()
        if offset == self.TIMER_LSB:
            return self.timer_count & 0xFF
        if offset == self.TIMER_MSB:
            return ((self.timer_mode & 0x03) << 6) | ((self.timer_count >> 8) & 0x3F)
        raise AssertionError(offset)

    def peek_io(self, offset: int) -> int:
        offset &= 0x07
        if offset == self.COMMAND:
            return self._status()
        if offset == self.PORT_A:
            return self.input_a if not self.port_a_output else self.port_a
        if offset == self.PORT_B:
            return self.input_b if not self.port_b_output else self.port_b
        if offset == self.PORT_C:
            if self.port_c_mode in (0, 1):
                return (self.input_c if self.port_c_mode == 0 else self.port_c) & 0x3F
            return self._control_port_c_value()
        if offset == self.TIMER_LSB:
            return self.timer_count & 0xFF
        if offset == self.TIMER_MSB:
            return ((self.timer_mode & 0x03) << 6) | ((self.timer_count >> 8) & 0x3F)
        raise AssertionError(offset)

    def write_io(self, offset: int, value: int) -> None:
        offset &= 0x07
        value &= 0xFF
        if offset == self.COMMAND:
            self._write_command(value)
        elif offset == self.PORT_A:
            self.port_a = value
            if self.port_a_output:
                self._notify_output("A", value)
                if self.port_c_mode in (2, 3):
                    self.a_bf = True
                    self.a_intr = self.port_a_interrupt_enabled
        elif offset == self.PORT_B:
            self.port_b = value
            if self.port_b_output:
                self._notify_output("B", value)
                if self.port_c_mode == 3:
                    self.b_bf = True
                    self.b_intr = self.port_b_interrupt_enabled
        elif offset == self.PORT_C:
            self.port_c = value & 0x3F
            if self.port_c_output:
                self._notify_output("C", self.port_c)
        elif offset == self.TIMER_LSB:
            if self._timer_write_low:
                self._timer_pending_count = value
                self._timer_write_low = False
            else:
                self._timer_pending_count = (self._timer_pending_count or 0) | (value << 8)
                self._timer_write_low = True
        elif offset == self.TIMER_MSB:
            self._timer_pending_count = (self._timer_pending_count or self.timer_count) & 0xFF
            self._timer_pending_count |= (value & 0x3F) << 8
            self._timer_pending_mode = (value >> 6) & 0x03
            self._timer_write_low = True

    def _write_command(self, value: int) -> None:
        self.control = value & 0x3F
        timer_command = (value >> 6) & 0x03
        if timer_command == 0:
            return
        if timer_command == 1:
            self.timer_running = False
            self.timer_stop_after_tc = False
        elif timer_command == 2:
            if self.timer_running:
                self.timer_stop_after_tc = True
        else:
            if self._timer_pending_count is not None:
                self.timer_reload = self._timer_pending_count & 0x3FFF
                self.timer_count = self.timer_reload or 0x4000
            if self._timer_pending_mode is not None:
                self.timer_mode = self._timer_pending_mode
            self.timer_status = False
            self.timer_running = True
            self.timer_stop_after_tc = False
            self._timer_pending_count = None
            self._timer_pending_mode = None
            self._set_timer_output(self._initial_timer_output())
            self._timer_phase_remaining = self._half_count()
            self._timer_pulse_remaining = 0

    def _initial_timer_output(self) -> bool:
        return self.timer_mode in (0, 1, 3)

    def _half_count(self) -> int:
        count = self.timer_reload or 0x4000
        return (count + 1) // 2

    def _set_timer_output(self, value: bool) -> None:
        value = bool(value)
        if value == self.timer_output:
            return
        self.timer_output = value
        self._notify_timer()

    def _terminal_count(self) -> None:
        self.timer_status = True
        if self.timer_mode == 0:
            self._set_timer_output(False)
            self.timer_running = False
        elif self.timer_mode == 1:
            self._set_timer_output(True)
            self.timer_count = self.timer_reload or 0x4000
            self._timer_phase_remaining = self._half_count()
        elif self.timer_mode == 2:
            self._set_timer_output(False)
            self._timer_pulse_remaining = 1
            self.timer_count = self.timer_reload or 0x4000
            self.timer_running = False
        else:
            self._set_timer_output(False)
            self._timer_pulse_remaining = 1
            self.timer_count = self.timer_reload or 0x4000

        if self.timer_running and self._timer_pending_count is not None:
            self.timer_reload = self._timer_pending_count & 0x3FFF
            self.timer_count = self.timer_reload or 0x4000
            if self._timer_pending_mode is not None:
                self.timer_mode = self._timer_pending_mode
            self._timer_pending_count = None
            self._timer_pending_mode = None
            self._set_timer_output(self._initial_timer_output())
            self._timer_phase_remaining = self._half_count()

    def _control_port_c_value(self) -> int:
        if self.port_c_mode == 2:
            return (
                (self.port_c & 0x38)
                | (0x01 if self.a_intr else 0)
                | (0x02 if self.a_bf else 0)
                | (0x04 if self.a_stb else 0)
            ) & 0x3F
        if self.port_c_mode == 3:
            return (
                (0x01 if self.a_intr else 0)
                | (0x02 if self.a_bf else 0)
                | (0x04 if self.a_stb else 0)
                | (0x08 if self.b_intr else 0)
                | (0x10 if self.b_bf else 0)
                | (0x20 if self.b_stb else 0)
            ) & 0x3F
        return self.port_c & 0x3F

    def strobe_input(self, port: str, value: int) -> None:
        port = port.upper()
        if port == "A":
            if not self.port_a_output and self.port_c_mode in (2, 3):
                self.input_a = value & 0xFF
                self.a_bf = True
                self.a_intr = self.port_a_interrupt_enabled
            return
        if port == "B":
            if not self.port_b_output and self.port_c_mode == 3:
                self.input_b = value & 0xFF
                self.b_bf = True
                self.b_intr = self.port_b_interrupt_enabled
            return
        raise ValueError("8155 handshake port must be A or B")

    def acknowledge_output(self, port: str) -> None:
        port = port.upper()
        if port == "A":
            if self.port_a_output and self.port_c_mode in (2, 3):
                self.a_bf = False
                self.a_intr = False
            return
        if port == "B":
            if self.port_b_output and self.port_c_mode == 3:
                self.b_bf = False
                self.b_intr = False
            return
        raise ValueError("8155 handshake port must be A or B")

    def set_strobe(self, port: str, active: bool) -> None:
        port = port.upper()
        if port == "A":
            self.a_stb = not bool(active)
            return
        if port == "B":
            self.b_stb = not bool(active)
            return
        raise ValueError("8155 handshake port must be A or B")

    def set_inputs(
        self, *, a: int | None = None, b: int | None = None, c: int | None = None
    ) -> None:
        if a is not None:
            self.input_a = a & 0xFF
        if b is not None:
            self.input_b = b & 0xFF
        if c is not None:
            self.input_c = c & 0x3F

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for _ in range(cycles):
            if self._timer_pulse_remaining:
                self._timer_pulse_remaining -= 1
                if not self._timer_pulse_remaining:
                    self._set_timer_output(True)
                continue
            if not self.timer_running:
                continue
            if self.timer_mode in (0, 1) and self._timer_phase_remaining > 0:
                self._timer_phase_remaining -= 1
                if self._timer_phase_remaining == 0:
                    self._set_timer_output(not self.timer_output)
                    if self.timer_output:
                        self._timer_phase_remaining = self._half_count()
                if self.timer_count > 1:
                    self.timer_count -= 1
                else:
                    self._terminal_count()
                continue
            if self.timer_count <= 1:
                self._terminal_count()
            else:
                self.timer_count -= 1

    def read(self, port: int) -> int:
        return self.read_io(port)

    def peek(self, port: int = 0) -> int:
        return self.peek_io(port)

    def write(self, port: int, value: int) -> None:
        self.write_io(port, value)

    def reset(self) -> None:
        self.ram[:] = b"\x00" * self.RAM_SIZE
        self.control = 0
        self.port_a = self.port_b = self.port_c = 0
        self.input_a = self.input_b = self.input_c = 0
        self.timer_count = self.timer_reload = 0
        self.timer_mode = 0
        self.timer_running = False
        self.timer_stop_after_tc = False
        self.timer_output = False
        self.timer_status = False
        self._timer_pending_count = None
        self._timer_pending_mode = None
        self._timer_write_low = True
        self._timer_phase_remaining = 0
        self._timer_pulse_remaining = 0

    def save_state(self) -> dict[str, Any]:
        return {
            "ram": bytes(self.ram),
            "control": self.control,
            "port_a": self.port_a,
            "port_b": self.port_b,
            "port_c": self.port_c,
            "input_a": self.input_a,
            "input_b": self.input_b,
            "input_c": self.input_c,
            "timer_count": self.timer_count,
            "timer_reload": self.timer_reload,
            "timer_mode": self.timer_mode,
            "timer_running": self.timer_running,
            "timer_stop_after_tc": self.timer_stop_after_tc,
            "timer_output": self.timer_output,
            "timer_status": self.timer_status,
            "a_bf": self.a_bf,
            "b_bf": self.b_bf,
            "a_intr": self.a_intr,
            "b_intr": self.b_intr,
            "a_stb": self.a_stb,
            "b_stb": self.b_stb,
            "timer_pending_count": self._timer_pending_count,
            "timer_pending_mode": self._timer_pending_mode,
            "timer_write_low": self._timer_write_low,
            "timer_phase_remaining": self._timer_phase_remaining,
            "timer_pulse_remaining": self._timer_pulse_remaining,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        ram = bytes(state["ram"])
        if len(ram) != self.RAM_SIZE:
            raise ValueError("8155 RAM size differs from saved state")
        self.ram[:] = ram
        for key in ("control", "port_a", "port_b", "port_c", "input_a", "input_b", "input_c"):
            setattr(self, key, int(state[key]) & 0xFF)
        self.input_c &= 0x3F
        self.port_c &= 0x3F
        self.timer_count = int(state["timer_count"]) & 0x3FFF
        self.timer_reload = int(state["timer_reload"]) & 0x3FFF
        self.timer_mode = int(state["timer_mode"]) & 3
        self.timer_running = bool(state["timer_running"])
        self.timer_stop_after_tc = bool(state["timer_stop_after_tc"])
        self.timer_output = bool(state["timer_output"])
        self.timer_status = bool(state["timer_status"])
        self.a_bf = bool(state.get("a_bf", False))
        self.b_bf = bool(state.get("b_bf", False))
        self.a_intr = bool(state.get("a_intr", False))
        self.b_intr = bool(state.get("b_intr", False))
        self.a_stb = bool(state.get("a_stb", True))
        self.b_stb = bool(state.get("b_stb", True))
        pending = state.get("timer_pending_count")
        self._timer_pending_count = None if pending is None else int(pending) & 0x3FFF
        pending_mode = state.get("timer_pending_mode")
        self._timer_pending_mode = None if pending_mode is None else int(pending_mode) & 3
        self._timer_write_low = bool(state.get("timer_write_low", True))
        self._timer_phase_remaining = int(state.get("timer_phase_remaining", 0))
        self._timer_pulse_remaining = int(state.get("timer_pulse_remaining", 0))


class Intel8155H(Intel8155):
    """Intel 8155H-compatible variant.

    The logical RAM/PPI/timer behavior is shared with the 8155.  The 8155H
    retains the 8155 active-low chip-enable polarity.
    """


class Intel8156(Intel8155):
    """Intel 8156-compatible 256-byte RAM, PPI and 14-bit timer.

    The 8156 is functionally the 8155 family device with an active-high CE
    input.  The emulator keeps the same logical RAM/PPI/timer behavior while
    explicitly modeling CE at the device boundary so accesses can be disabled
    without consuming state.
    """

    CHIP_ENABLE_ACTIVE_HIGH = True

    def __init__(self) -> None:
        super().__init__()
        self._ce_input = True

    @property
    def chip_enabled(self) -> bool:
        return bool(self._ce_input)

    def set_chip_enable(self, level: bool) -> None:
        self._ce_input = bool(level)

    def read_memory(self, offset: int) -> int:
        if not 0 <= offset < self.RAM_SIZE:
            raise IndexError(offset)
        if not self.chip_enabled:
            return 0xFF
        return super().read_memory(offset)

    def peek_memory(self, offset: int) -> int:
        if not 0 <= offset < self.RAM_SIZE:
            raise IndexError(offset)
        if not self.chip_enabled:
            return 0xFF
        return super().peek_memory(offset)

    def write_memory(self, offset: int, value: int) -> None:
        if not 0 <= offset < self.RAM_SIZE:
            raise IndexError(offset)
        if not 0 <= value <= 0xFF:
            raise ValueError("8156 RAM value must be an 8-bit integer")
        if not self.chip_enabled:
            return
        super().write_memory(offset, value)

    def read_io(self, offset: int) -> int:
        if not self.chip_enabled:
            return 0xFF
        return super().read_io(offset)

    def peek_io(self, offset: int) -> int:
        if not self.chip_enabled:
            return 0xFF
        return super().peek_io(offset)

    def write_io(self, offset: int, value: int) -> None:
        if not self.chip_enabled:
            return
        super().write_io(offset, value)

    def reset(self) -> None:
        super().reset()
        self._ce_input = True

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state["ce_input"] = self._ce_input
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self._ce_input = bool(state.get("ce_input", True))


class Intel8156H(Intel8156):
    """Intel 8156H-compatible HMOS variant with active-high CE."""


class Intel8155IOAdapter(Device):
    """Expose the six 8155 I/O registers through an I/O-bus window."""

    def __init__(self, device: Intel8155, base_port: int) -> None:
        if not 0 <= base_port <= 0xFA:
            raise ValueError("8155 I/O base must leave room for six ports")
        self.device = device
        self.base_port = base_port

    def _offset(self, port: int) -> int:
        offset = port - self.base_port
        if not 0 <= offset < 6:
            raise ValueError("8155 I/O access outside six-port window")
        return offset

    def read(self, port: int) -> int:
        return self.device.read_io(self._offset(port))

    def peek(self, port: int) -> int:
        return self.device.peek_io(self._offset(port))

    def write(self, port: int, value: int) -> None:
        self.device.write_io(self._offset(port), value)

    def reset(self) -> None:
        self.device.reset()

    def tick(self, cycles: int) -> None:
        self.device.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8155 I/O base differs from saved state")
        self.device.load_state(state["device"])


class Intel8155MemoryAdapter(Device):
    """Expose the 8155's internal 256-byte RAM as a memory-bus device."""

    def __init__(self, device: Intel8155) -> None:
        self.device = device

    def read(self, offset: int) -> int:
        return self.device.read_memory(offset)

    def peek(self, offset: int) -> int:
        return self.device.peek_memory(offset)

    def write(self, offset: int, value: int) -> None:
        self.device.write_memory(offset, value)

    def reset(self) -> None:
        self.device.reset()

    def tick(self, cycles: int) -> None:
        self.device.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return self.device.save_state()

    def load_state(self, state: dict[str, Any]) -> None:
        self.device.load_state(state)


class Intel8156IOAdapter(Intel8155IOAdapter):
    """Expose an Intel 8156 I/O window through the common I/O bus."""


class Intel8156MemoryAdapter(Intel8155MemoryAdapter):
    """Expose an Intel 8156's internal 256-byte RAM through the memory bus."""
