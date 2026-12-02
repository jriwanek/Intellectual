# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import math
import struct
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8232(Device):
    """Intel 8232 floating-point processing unit.

    The 8232 is the Intel implementation of the Am9512-class FPU.  It has an
    eight-byte-wide internal stack capable of holding four 32-bit operands or
    two 64-bit operands, an 8-bit command/status interface, and READY/END/
    SVREQ/ERROR handshake outputs.  The arithmetic formats are the early
    Intel/IEEE-compatible binary32 and binary64 formats, not the proprietary
    8231A floating-point format.
    """

    name = "intel-8232"

    STATUS_BUSY = 0x80
    STATUS_SIGN = 0x40
    STATUS_ZERO = 0x20
    STATUS_DIVIDE = 0x08
    STATUS_UNDERFLOW = 0x04
    STATUS_OVERFLOW = 0x02

    ERROR_MASK = STATUS_DIVIDE | STATUS_UNDERFLOW | STATUS_OVERFLOW

    COMMANDS = {
        0x00: "CLR",
        0x01: "SADD",
        0x02: "SSUB",
        0x03: "SMUL",
        0x04: "SDIV",
        0x05: "CHSS",
        0x06: "PTOS",
        0x07: "POPS",
        0x08: "XCHS",
        0x29: "DADD",
        0x2A: "DSUB",
        0x2B: "DMUL",
        0x2C: "DDIV",
        0x2D: "CHSD",
        0x2E: "PTOD",
        0x2F: "POPD",
    }

    # Representative clock periods published by Intel.  The arithmetic
    # instructions are data dependent; these are the documented examples,
    # while the device permits an explicit timing override for tests that
    # need a particular operand-dependent duration.
    EXECUTION_CYCLES = {
        "CLR": 4,
        "SADD": 58,
        "SSUB": 56,
        "SMUL": 198,
        "SDIV": 228,
        "CHSS": 10,
        "PTOS": 16,
        "POPS": 14,
        "XCHS": 26,
        "CHSD": 24,
        "PTOD": 40,
        "POPD": 26,
        "DADD": 578,
        "DSUB": 578,
        "DMUL": 1748,
        "DDIV": 4560,
    }

    def __init__(self, *, clock_hz: float = 4_000_000.0) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = float(clock_hz)
        self.stack: list[int] = []
        self.command = 0
        self.status = 0
        self._busy_cycles = 0
        self._busy = False
        self._end = False
        self._svreq = False
        self._error = False
        self._pending_command: str | None = None
        self._pending_sre = False
        self._data_observers: list[Callable[[int], None]] = []
        self._end_observers: list[Callable[[bool], None]] = []
        self._svreq_observers: list[Callable[[bool], None]] = []
        self._error_observers: list[Callable[[bool], None]] = []

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def ready(self) -> bool:
        return not self._busy

    @property
    def end(self) -> bool:
        return self._end

    @property
    def service_request(self) -> bool:
        return self._svreq

    @property
    def error(self) -> bool:
        return self._error

    @property
    def status_byte(self) -> int:
        return self.status | (self.STATUS_BUSY if self._busy else 0)

    def add_data_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._data_observers:
            self._data_observers.append(observer)

    def add_end_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._end_observers:
            self._end_observers.append(observer)

    def add_service_request_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._svreq_observers:
            self._svreq_observers.append(observer)

    def add_error_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._error_observers:
            self._error_observers.append(observer)

    @staticmethod
    def encode_single(value: float) -> int:
        return struct.unpack("<I", struct.pack("<f", float(value)))[0]

    @staticmethod
    def decode_single(value: int) -> float:
        return struct.unpack("<f", int(value & 0xFFFFFFFF).to_bytes(4, "little"))[0]

    @staticmethod
    def encode_double(value: float) -> int:
        return struct.unpack("<Q", struct.pack("<d", float(value)))[0]

    @staticmethod
    def decode_double(value: int) -> float:
        return struct.unpack("<d", int(value & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little"))[0]

    def _notify(self, observers, value: bool) -> None:
        for observer in tuple(observers):
            observer(value)

    def _set_end(self, value: bool) -> None:
        value = bool(value)
        if value != self._end:
            self._end = value
            self._notify(self._end_observers, value)

    def _set_svreq(self, value: bool) -> None:
        value = bool(value)
        if value != self._svreq:
            self._svreq = value
            self._notify(self._svreq_observers, value)

    def _set_error(self, value: bool) -> None:
        value = bool(value)
        if value != self._error:
            self._error = value
            self._notify(self._error_observers, value)

    def _check_byte_capacity(self) -> None:
        if len(self.stack) >= 32:
            raise OverflowError("8232 operand stack is full")

    def write_data(self, value: int) -> None:
        """Push one operand byte; operands are entered LSB first."""
        self._check_byte_capacity()
        value &= 0xFF
        self.stack.append(value)
        self._set_end(False)
        for observer in tuple(self._data_observers):
            observer(value)

    def read_data(self) -> int:
        """Read one result byte; results are removed MSB first."""
        self._set_end(False)
        if not self.stack:
            return 0
        value = self.stack.pop()
        return value

    def read_status(self) -> int:
        # A status read clears the external ERROR indication, as documented;
        # the status bits themselves remain until the next command/CLR.
        self._set_error(False)
        return self.status_byte

    def write_command(self, command: int) -> None:
        command &= 0xFF
        if self._busy:
            # The real device accepts the bus transaction but READY remains
            # low until the current operation completes.  For a standalone
            # synchronous API, reject the command instead of silently queuing
            # an unbounded command pipeline.
            raise RuntimeError("8232 is busy; READY is low")
        operation = self.COMMANDS.get(command & 0x7F)
        if operation is None:
            raise ValueError(f"unsupported 8232 command: 0x{command:02X}")
        self.command = command
        self._pending_command = operation
        self._pending_sre = bool(command & 0x80)
        self._set_end(False)
        self._set_error(False)
        if operation == "CLR":
            self.status = 0
        else:
            self.status = 0
        self._busy = True
        self._busy_cycles = self.EXECUTION_CYCLES[operation]

    def service_acknowledge(self) -> None:
        self._set_svreq(False)

    def end_acknowledge(self) -> None:
        self._set_end(False)

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        while cycles and self._busy:
            step = min(cycles, self._busy_cycles)
            self._busy_cycles -= step
            cycles -= step
            if self._busy_cycles == 0:
                self._complete_command()

    def execute_now(self, command: int) -> None:
        self.write_command(command)
        self._busy_cycles = 0
        self._complete_command()

    def _take_operand(self, width: int) -> int:
        if len(self.stack) < width:
            raise ValueError("8232 stack does not contain a complete operand")
        data = bytes(self.stack[-width:][::-1])
        del self.stack[-width:]
        return int.from_bytes(data, "big")

    def _push_operand(self, value: int, width: int) -> None:
        if len(self.stack) + width > 32:
            raise OverflowError("8232 operand stack is full")
        self.stack.extend(int(value).to_bytes(width, "little", signed=False))

    def _peek_operand(self, width: int) -> int:
        if len(self.stack) < width:
            raise ValueError("8232 stack does not contain a complete operand")
        return int.from_bytes(bytes(self.stack[-width:][::-1]), "big")

    def _replace_top(self, value: int, width: int) -> None:
        self._take_operand(width)
        self._push_operand(value, width)

    def _set_result(self, value: float, *, error: int = 0) -> None:
        self.status = error & self.ERROR_MASK
        if math.copysign(1.0, value) < 0:
            self.status |= self.STATUS_SIGN
        if value == 0.0:
            self.status |= self.STATUS_ZERO
        self._set_error(bool(error & self.ERROR_MASK))

    def _complete_command(self) -> None:
        operation = self._pending_command
        if operation is None:
            return
        try:
            self._execute(operation)
        except (ValueError, OverflowError, ZeroDivisionError):
            self.status = self.STATUS_OVERFLOW
            self._set_error(True)
        self._busy = False
        self._busy_cycles = 0
        self._pending_command = None
        self._set_end(True)
        self._set_svreq(self._pending_sre)
        self._pending_sre = False

    def _execute(self, operation: str) -> None:
        if operation == "CLR":
            self.status = 0
            self._set_error(False)
            return
        if operation in {"SADD", "SSUB", "SMUL", "SDIV"}:
            self._execute_single_binary(operation)
            return
        if operation in {"DADD", "DSUB", "DMUL", "DDIV"}:
            self._execute_double_binary(operation)
            return
        if operation == "CHSS":
            value = self._take_operand(4)
            result = value ^ 0x80000000
            self._push_operand(result, 4)
            self._set_result(self.decode_single(result))
            return
        if operation == "CHSD":
            value = self._take_operand(8)
            result = value ^ 0x8000000000000000
            self._push_operand(result, 8)
            self._set_result(self.decode_double(result))
            return
        if operation == "PTOS":
            value = self._peek_operand(4)
            self._push_operand(value, 4)
            self._set_result(self.decode_single(value))
            return
        if operation == "PTOD":
            value = self._peek_operand(8)
            self._push_operand(value, 8)
            self._set_result(self.decode_double(value))
            return
        if operation == "POPS":
            value = self._take_operand(4)
            self.stack[0:0] = value.to_bytes(4, "little")
            self._set_result(self.decode_single(self._peek_operand(4)))
            return
        if operation == "POPD":
            value = self._take_operand(8)
            self.stack[0:0] = value.to_bytes(8, "little")
            self._set_result(self.decode_double(self._peek_operand(8)))
            return
        if operation == "XCHS":
            a = self._take_operand(4)
            b = self._take_operand(4)
            self._push_operand(a, 4)
            self._push_operand(b, 4)
            self._set_result(self.decode_single(b))
            return
        if operation == "XCHD":
            a = self._take_operand(8)
            b = self._take_operand(8)
            self._push_operand(a, 8)
            self._push_operand(b, 8)
            self._set_result(self.decode_double(b))
            return
        raise ValueError(f"unimplemented 8232 operation: {operation}")

    def _execute_single_binary(self, operation: str) -> None:
        a = self.decode_single(self._take_operand(4))
        b = self.decode_single(self._take_operand(4))
        if operation == "SADD":
            result = b + a
        elif operation == "SSUB":
            result = b - a
        elif operation == "SMUL":
            result = b * a
        else:
            if a == 0.0:
                result = b
                error = self.STATUS_DIVIDE
            else:
                result = b / a
                error = 0
            self._push_operand(self.encode_single(result), 4)
            self._set_result(result, error=error)
            return
        error = self._range_error(result, 32)
        self._push_operand(self.encode_single(result), 4)
        self._set_result(result, error=error)

    def _execute_double_binary(self, operation: str) -> None:
        a = self.decode_double(self._take_operand(8))
        b = self.decode_double(self._take_operand(8))
        if operation == "DADD":
            result = b + a
        elif operation == "DSUB":
            result = b - a
        elif operation == "DMUL":
            result = b * a
        else:
            if a == 0.0:
                result = b
                error = self.STATUS_DIVIDE
            else:
                result = b / a
                error = 0
            self._push_operand(self.encode_double(result), 8)
            self._set_result(result, error=error)
            return
        error = self._range_error(result, 64)
        self._push_operand(self.encode_double(result), 8)
        self._set_result(result, error=error)

    @staticmethod
    def _range_error(value: float, width: int) -> int:
        if not math.isfinite(value):
            return Intel8232.STATUS_OVERFLOW
        if value != 0.0 and abs(value) < (2.0 ** (-126 if width == 32 else -1022)):
            return Intel8232.STATUS_UNDERFLOW
        return 0

    def reset(self) -> None:
        self.stack.clear()
        self.command = 0
        self.status = 0
        self._busy_cycles = 0
        self._busy = False
        self._pending_command = None
        self._pending_sre = False
        self._set_end(False)
        self._set_svreq(False)
        self._set_error(False)

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "stack": list(self.stack),
            "command": self.command,
            "status": self.status,
            "busy_cycles": self._busy_cycles,
            "busy": self._busy,
            "end": self._end,
            "svreq": self._svreq,
            "error": self._error,
            "pending_command": self._pending_command,
            "pending_sre": self._pending_sre,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = float(state.get("clock_hz", self.clock_hz))
        values = list(state.get("stack", []))
        if len(values) > 32:
            raise ValueError("invalid 8232 stack state")
        self.stack = [int(value) & 0xFF for value in values]
        self.command = int(state.get("command", 0)) & 0xFF
        self.status = int(state.get("status", 0)) & 0x7F
        self._busy_cycles = max(0, int(state.get("busy_cycles", 0)))
        self._busy = bool(state.get("busy", False))
        self._end = bool(state.get("end", False))
        self._svreq = bool(state.get("svreq", False))
        self._error = bool(state.get("error", False))
        self._pending_command = state.get("pending_command")
        self._pending_sre = bool(state.get("pending_sre", False))


class Intel8232_8(Intel8232):
    """2 MHz Intel 8232-8 speed grade."""

    name = "intel-8232-8"

    def __init__(self, *, clock_hz: float = 2_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)


class Am9512(Intel8232):
    """AMD Am9512 reference model for the Intel 8232 class.

    The Am9512 is the AMD reference implementation of this FPU class.
    Its documented single/double formats, command set, status register,
    stack interface, and host handshaking match the Intel 8232 behavior.
    The base AM9512DC ordering is the 2 MHz speed grade.
    """

    name = "amd-am9512"

    def __init__(self, *, clock_hz: float = 2_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)


class Am9512_1(Am9512):
    """3 MHz AMD Am9512-1 speed grade."""

    name = "amd-am9512-1"

    def __init__(self, *, clock_hz: float = 3_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)
