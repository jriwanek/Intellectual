# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import math
from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8231A(Device):
    """Intel 8231/8231A arithmetic processing unit.

    This is a standalone peripheral model.  It exposes the 8-bit command/data
    interface and the externally visible READY, END and SVREQ behavior without
    inventing an 8080/8085 port mapping.

    The 8231A has an eight-level, 16-bit-wide stack.  Data are written least
    significant byte first and read most significant byte first.  Commands
    select floating-point, 32-bit fixed-point, or 16-bit fixed-point operands
    through bits 5 and 6 of the command byte.
    """

    name = "intel-8231a"

    # Command format bits.
    FORMAT_FLOAT = 0x00
    FORMAT_DOUBLE = 0x20
    FORMAT_SINGLE = 0x60

    # Status bits.
    STATUS_BUSY = 0x80
    STATUS_SIGN = 0x20
    STATUS_ZERO = 0x10
    STATUS_CARRY = 0x01

    ERROR_NONE = 0x00
    ERROR_OVERFLOW = 0x01
    ERROR_UNDERFLOW = 0x02
    ERROR_ARGUMENT = 0x0C
    ERROR_DIVIDE_ZERO = 0x08

    # Lower-five-bit operation codes.
    COMMANDS = {
        0x00: "NOP",
        0x01: "SQRT",
        0x02: "SIN",
        0x03: "COS",
        0x04: "TAN",
        0x05: "ASIN",
        0x06: "ACOS",
        0x07: "ATAN",
        0x08: "FADD",
        0x09: "LN",
        0x0A: "EXP",
        0x0B: "LOG",
        0x0C: "FLTD",
        0x0D: "FLTS",
        0x0E: "FMUL",
        0x0F: "FSUB",
        0x10: "FADD",
        0x11: "FSUB",
        0x12: "FMUL",
        0x13: "FDIV",
        0x14: "PTOF",
        0x15: "CHSF",
        0x16: "XCHF",
        0x17: "PTDF",
        0x18: "POPF",
        0x19: "XCHF",
        0x1A: "PUPI",
        0x1B: "POPF",
        0x1C: "FLTD",
        0x1D: "FLTS",
        0x1E: "FIXD",
        0x1F: "FIXS",
        0x20: "DSUB",
        0x2C: "DADD",
        0x2D: "DSUB",
        0x2E: "DMUL",
        0x2F: "DDIV",
        0x34: "CHSD",
        0x36: "DMUU",
        0x37: "PTOD",
        0x38: "POPD",
        0x39: "XCHD",
        0x60: "SSUB",
        0x6C: "SADD",
        0x6D: "SSUB",
        0x6E: "SMUL",
        0x6F: "SDIV",
        0x74: "CHSS",
        0x76: "SMUU",
        0x77: "PTOS",
        0x78: "POPS",
        0x79: "XCHS",
    }

    # Published command execution times, in APU clock cycles.  Ranges use the
    # documented minimum as the deterministic scheduling value; arithmetic
    # results themselves are still calculated by the reference model.
    EXECUTION_CYCLES = {
        "NOP": 4,
        "CHSS": 23,
        "CHSD": 27,
        "CHSF": 18,
        "PTOS": 16,
        "PTOD": 20,
        "PTOF": 20,
        "POPS": 10,
        "POPD": 12,
        "POPF": 12,
        "SADD": 17,
        "SSUB": 30,
        "SMUL": 84,
        "SMUU": 80,
        "SDIV": 84,
        "DADD": 21,
        "DSUB": 38,
        "DMUL": 194,
        "DMUU": 182,
        "DDIV": 208,
        "FIXS": 92,
        "FIXD": 100,
        "FLTS": 98,
        "FLTD": 98,
        "FADD": 54,
        "FSUB": 70,
        "FMUL": 146,
        "FDIV": 154,
        "SQRT": 800,
        "SIN": 4464,
        "COS": 4118,
        "TAN": 5754,
        "ASIN": 7668,
        "ACOS": 7734,
        "ATAN": 6006,
        "LOG": 4474,
        "LN": 4298,
        "EXP": 3794,
        "PWR": 8290,
        "PUPI": 16,
        "XCHS": 18,
        "XCHD": 26,
        "XCHF": 26,
    }

    def __init__(self, *, clock_hz: float = 4_000_000.0) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = float(clock_hz)
        self.stack = deque(maxlen=16)
        self.command = 0
        self.status_error = self.ERROR_NONE
        self.carry = False
        self._status_value: int | float | None = None
        self._busy_cycles = 0
        self._busy = False
        self._end = False
        self._svreq = False
        self._service_request = False
        self._last_command_svreq = False
        self._pending_result: tuple[str, int | float | None] | None = None
        self._data_observers: list[Callable[[int], None]] = []
        self._end_observers: list[Callable[[bool], None]] = []
        self._svreq_observers: list[Callable[[bool], None]] = []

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
    def status(self) -> int:
        if self._busy:
            return self.STATUS_BUSY
        top = self._status_value
        status = self.status_error & 0x0F
        if self.carry:
            status |= self.STATUS_CARRY
        if top is not None:
            if top < 0:
                status |= self.STATUS_SIGN
            if top == 0:
                status |= self.STATUS_ZERO
        return status

    @property
    def status_byte(self) -> int:
        return self.status

    def add_data_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._data_observers:
            self._data_observers.append(observer)

    def add_end_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._end_observers:
            self._end_observers.append(observer)

    def add_service_request_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._svreq_observers:
            self._svreq_observers.append(observer)

    def _notify_level(self, observers, value: bool) -> None:
        for observer in tuple(observers):
            observer(value)

    def _set_end(self, value: bool) -> None:
        value = bool(value)
        if value == self._end:
            return
        self._end = value
        self._notify_level(self._end_observers, value)

    def _set_svreq(self, value: bool) -> None:
        value = bool(value)
        if value == self._svreq:
            return
        self._svreq = value
        self._notify_level(self._svreq_observers, value)

    def _check_ready(self) -> None:
        if self._busy:
            raise RuntimeError("8231A is busy; READY is low")

    def write_data(self, value: int) -> None:
        """Write one operand byte to the stack (A0 low, WR active)."""
        self._check_ready()
        value &= 0xFF
        self.stack.appendleft(value)
        self._set_end(False)
        for observer in tuple(self._data_observers):
            observer(value)

    def read_data(self) -> int:
        """Read one result byte, rotating it to the bottom of the stack."""
        self._check_ready()
        self._set_end(False)
        if not self.stack:
            return 0
        value = self.stack.popleft()
        self.stack.append(value)
        return value

    def read_status(self) -> int:
        self._set_end(False)
        return self.status

    def write_command(self, command: int) -> None:
        """Enter an 8231A command (A0 high, WR active)."""
        self._check_ready()
        command &= 0xFF
        self.command = command
        self._last_command_svreq = bool(command & 0x80)
        self._set_end(False)
        # A command with SVREQ=0 clears an outstanding service request when
        # the command is accepted; completion of the command also leaves it low.
        if not self._last_command_svreq:
            self._set_svreq(False)
        operation = self._decode_operation(command)
        self._pending_result = (operation, command)
        self._busy = True
        self._busy_cycles = self._execution_cycles(operation)
        if self._busy_cycles <= 0:
            self._complete_command()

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
        """Convenience for tests: issue a command and complete it immediately."""
        self.write_command(command)
        self._busy_cycles = 0
        self.tick(0)
        if self._busy:
            self._complete_command()

    def _execution_cycles(self, operation: str) -> int:
        return int(self.EXECUTION_CYCLES.get(operation, 4))

    def _decode_operation(self, command: int) -> str:
        code = command & 0x1F
        # The command table uses the lower five bits; the format bits select
        # which operation family an otherwise overlapping opcode belongs to.
        if command & 0x60 == self.FORMAT_SINGLE:
            return self._single_name(code)
        if command & 0x60 == self.FORMAT_DOUBLE:
            return self._double_name(code)
        return self._float_name(code)

    @staticmethod
    def _float_name(code: int) -> str:
        return {
            0x00: "NOP",
            0x01: "SQRT",
            0x02: "SIN",
            0x03: "COS",
            0x04: "TAN",
            0x05: "ASIN",
            0x06: "ACOS",
            0x07: "ATAN",
            0x08: "LOG",
            0x09: "LN",
            0x0A: "EXP",
            0x0B: "PWR",
            0x10: "FADD",
            0x11: "FSUB",
            0x12: "FMUL",
            0x13: "FDIV",
            0x15: "CHSF",
            0x17: "PTOF",
            0x18: "POPF",
            0x19: "XCHF",
            0x1A: "PUPI",
            0x1C: "FLTD",
            0x1D: "FLTS",
        }.get(code, "NOP")

    @staticmethod
    def _double_name(code: int) -> str:
        return {
            0x00: "NOP",
            0x0C: "DADD",
            0x0D: "DSUB",
            0x0E: "DMUL",
            0x0F: "DDIV",
            0x14: "CHSD",
            0x16: "DMUU",
            0x17: "PTOD",
            0x18: "POPD",
            0x19: "XCHD",
            0x1E: "FIXD",
        }.get(code, "NOP")

    @staticmethod
    def _single_name(code: int) -> str:
        return {
            0x00: "NOP",
            0x0C: "SADD",
            0x0D: "SSUB",
            0x0E: "SMUL",
            0x0F: "SDIV",
            0x14: "CHSS",
            0x16: "SMUU",
            0x17: "PTOS",
            0x18: "POPS",
            0x19: "XCHS",
            0x1F: "FIXS",
        }.get(code, "NOP")

    def _word_count(self, operation: str) -> int:
        if operation in {
            "PUPI",
            "PTOS",
            "POPS",
            "SADD",
            "SSUB",
            "SMUL",
            "SMUU",
            "SDIV",
            "CHSS",
            "FIXS",
            "FLTS",
            "XCHS",
        }:
            return 1
        return (
            2
            if operation
            in {
                "FADD",
                "FSUB",
                "FMUL",
                "FDIV",
                "DADD",
                "DSUB",
                "DMUL",
                "DMUU",
                "DDIV",
                "XCHD",
                "XCHF",
            }
            else 1
        )

    def _peek_word(self, width: int) -> int:
        if len(self.stack) < width:
            raise ValueError("8231A stack does not contain a complete operand")
        data = list(self.stack)[:width]
        return int.from_bytes(bytes(data), "big", signed=False)

    def _pop_word(self, width: int) -> int:
        if len(self.stack) < width:
            raise ValueError("8231A stack does not contain a complete operand")
        data = [self.stack.popleft() for _ in range(width)]
        return int.from_bytes(bytes(data), "big", signed=False)

    def _push_word(self, value: int, width: int) -> None:
        value &= (1 << (width * 8)) - 1
        data = value.to_bytes(width, "little")
        for byte in data:
            self.stack.appendleft(byte)

    def _replace_top(self, value: int, width: int, operands: int = 1) -> None:
        for _ in range(min(len(self.stack), width * operands)):
            self.stack.popleft()
        self._push_word(value, width)

    def peek_value(self) -> int | float | None:
        if not self.stack:
            return None
        # Interpret the top four bytes as a signed 32-bit value.  This is only
        # used for status sign/zero and is overridden by command-family helpers.
        if len(self.stack) >= 4:
            return int.from_bytes(bytes(list(self.stack)[:4]), "big", signed=True)
        if len(self.stack) >= 2:
            return int.from_bytes(bytes(list(self.stack)[:2]), "big", signed=True)
        return int(self.stack[0])

    @staticmethod
    def encode_float(value: float) -> int:
        """Encode the Am9511A/8231A 32-bit floating-point format.

        The format is a sign bit, a 7-bit unbiased two's-complement exponent,
        and a 24-bit fractional mantissa.  The binary point is immediately
        before bit 23, so normalized non-zero mantissas are in [0.5, 1).
        Negative values are represented by the two's complement of the
        complete 32-bit positive representation.
        """
        if value == 0.0:
            return 0
        if not math.isfinite(value):
            raise OverflowError("Am9511A floating-point format has no NaN/Inf encoding")
        negative = value < 0
        magnitude = abs(value)
        exponent = math.floor(math.log2(magnitude)) + 1
        mantissa = magnitude / (2.0**exponent)
        mantissa_field = int(round(mantissa * (1 << 24)))
        if mantissa_field >= (1 << 24):
            mantissa_field >>= 1
            exponent += 1
        if not -64 <= exponent <= 63:
            raise OverflowError("Am9511A floating-point exponent overflow")
        encoded = ((exponent & 0x7F) << 24) | (mantissa_field & 0xFFFFFF)
        if negative:
            encoded = (-encoded) & 0xFFFFFFFF
        return encoded

    @staticmethod
    def decode_float(value: int) -> float:
        value &= 0xFFFFFFFF
        if value == 0:
            return 0.0
        negative = bool(value & 0x80000000)
        if negative:
            value = (-value) & 0xFFFFFFFF
        exponent = (value >> 24) & 0x7F
        if exponent & 0x40:
            exponent -= 0x80
        mantissa = (value & 0xFFFFFF) / float(1 << 24)
        result = mantissa * (2.0**exponent)
        return -result if negative else result

    def _set_result_flags(
        self, value: int | float, *, carry: bool = False, error: int = ERROR_NONE
    ) -> None:
        self.carry = bool(carry)
        self.status_error = error & 0x0F
        self._status_value = value

    def _complete_command(self) -> None:
        if not self._busy:
            return
        operation, command = self._pending_result or ("NOP", self.command)
        self._busy = False
        self._busy_cycles = 0
        try:
            self._execute_operation(str(operation), int(command or 0))
        except (ArithmeticError, ValueError, OverflowError):
            self.status_error = self.ERROR_OVERFLOW
        self._set_end(True)
        if self._last_command_svreq:
            self._set_svreq(True)
        self._pending_result = None

    def _execute_operation(self, operation: str, command: int) -> None:
        width = (
            2
            if operation
            in {
                "SADD",
                "SSUB",
                "SMUL",
                "SMUU",
                "SDIV",
                "CHSS",
                "FIXS",
                "FLTS",
                "XCHS",
                "POPS",
                "PTOS",
            }
            else 4
        )
        if operation == "NOP":
            return
        if operation in {"PTOS", "PTOD", "PTOF"}:
            width = 2 if operation == "PTOS" else 4
            value = self._peek_word(width) if len(self.stack) >= width else 0
            self._push_word(value, width)
            self._set_result_flags(self._signed(value, width))
            return
        if operation in {"POPS", "POPD", "POPF"}:
            width = 2 if operation == "POPS" else 4
            if len(self.stack) < width:
                raise ValueError("8231A stack does not contain a complete operand")
            data = [self.stack.popleft() for _ in range(width)]
            for byte in data:
                self.stack.append(byte)
            self._set_result_flags(self._signed(int.from_bytes(bytes(data), "big"), width))
            return
        if operation in {"XCHS", "XCHD", "XCHF"}:
            width = 2 if operation == "XCHS" else 4
            if len(self.stack) < width * 2:
                raise ValueError("8231A exchange requires two operands")
            a = self._pop_word(width)
            b = self._pop_word(width)
            self._push_word(a, width)
            self._push_word(b, width)
            self._set_result_flags(b)
            return
        if operation == "PUPI":
            self._push_word(self.encode_float(math.pi), 4)
            self._set_result_flags(math.pi)
            return
        if operation in {"CHSS", "CHSD"}:
            width = 2 if operation == "CHSS" else 4
            value = self._pop_word(width)
            signed = self._signed(value, width)
            result = (-signed) & ((1 << (width * 8)) - 1)
            self._push_word(result, width)
            self._set_result_flags(self._signed(result, width))
            return
        if operation == "CHSF":
            value = self.decode_float(self._pop_word(4))
            self._push_word(self.encode_float(-value), 4)
            self._set_result_flags(-value)
            return
        if operation in {"SADD", "SSUB", "SMUL", "SMUU", "SDIV"}:
            self._execute_fixed16(operation)
            return
        if operation in {"DADD", "DSUB", "DMUL", "DMUU", "DDIV"}:
            self._execute_fixed32(operation)
            return
        if operation in {"FADD", "FSUB", "FMUL", "FDIV"}:
            self._execute_float_binary(operation)
            return
        if operation in {"FLTS", "FLTD"}:
            width = 2 if operation == "FLTS" else 4
            value = self._signed(self._pop_word(width), width)
            self._push_word(self.encode_float(float(value)), 4)
            self._set_result_flags(float(value))
            return
        if operation in {"FIXS", "FIXD"}:
            value = self.decode_float(self._pop_word(4))
            width = 2 if operation == "FIXS" else 4
            integer = int(value)
            if not -(1 << (width * 8 - 1)) <= integer <= (1 << (width * 8 - 1)) - 1:
                self.status_error = self.ERROR_OVERFLOW
                integer = 0
            self._push_word(integer, width)
            self._set_result_flags(integer, error=self.status_error)
            return
        if operation in {"SQRT", "SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN", "LN", "EXP", "LOG"}:
            self._execute_float_unary(operation)
            return
        if operation == "PWR":
            self._execute_float_binary("PWR")
            return

    @staticmethod
    def _signed(value: int, width: int) -> int:
        bits = width * 8
        value &= (1 << bits) - 1
        return value - (1 << bits) if value & (1 << (bits - 1)) else value

    def _execute_fixed16(self, operation: str) -> None:
        a = self._signed(self._pop_word(2), 2)
        b = self._signed(self._pop_word(2), 2)
        if operation == "SADD":
            result = a + b
            carry = not -32768 <= result <= 32767
        elif operation == "SSUB":
            result = b - a
            carry = not -32768 <= result <= 32767
        elif operation == "SMUL":
            result = a * b
            carry = False
        elif operation == "SMUU":
            result = (a * b) >> 16
            carry = False
        else:
            if a == 0:
                self._push_word(0, 2)
                self._set_result_flags(0, error=self.ERROR_DIVIDE_ZERO)
                return
            result = int(b / a)
            carry = False
        self._push_word(result, 2)
        self._set_result_flags(self._signed(result, 2), carry=carry)

    def _execute_fixed32(self, operation: str) -> None:
        a = self._signed(self._pop_word(4), 4)
        b = self._signed(self._pop_word(4), 4)
        if operation == "DADD":
            result, carry = a + b, not -(1 << 31) <= a + b <= (1 << 31) - 1
        elif operation == "DSUB":
            result, carry = b - a, not -(1 << 31) <= b - a <= (1 << 31) - 1
        elif operation == "DMUL":
            result, carry = (a * b) & 0xFFFFFFFF, False
        elif operation == "DMUU":
            result, carry = (a * b) >> 32, False
        else:
            if a == 0:
                self._push_word(0, 4)
                self._set_result_flags(0, error=self.ERROR_DIVIDE_ZERO)
                return
            result, carry = int(b / a), False
        self._push_word(result, 4)
        self._set_result_flags(self._signed(result, 4), carry=carry)

    def _execute_float_binary(self, operation: str) -> None:
        a = self.decode_float(self._pop_word(4))
        b = self.decode_float(self._pop_word(4))
        try:
            if operation == "FADD":
                result = b + a
            elif operation == "FSUB":
                result = b - a
            elif operation == "FMUL":
                result = b * a
            elif operation == "FDIV":
                if a == 0:
                    raise ZeroDivisionError
                result = b / a
            else:
                result = b**a
            encoded = self.encode_float(result)
            self._push_word(encoded, 4)
            self._set_result_flags(result)
        except ZeroDivisionError:
            self._push_word(0, 4)
            self._set_result_flags(0, error=self.ERROR_DIVIDE_ZERO)
        except (ValueError, OverflowError):
            self._push_word(0, 4)
            self._set_result_flags(0, error=self.ERROR_OVERFLOW)

    def _execute_float_unary(self, operation: str) -> None:
        value = self.decode_float(self._pop_word(4))
        try:
            fn = {
                "SQRT": math.sqrt,
                "SIN": math.sin,
                "COS": math.cos,
                "TAN": math.tan,
                "ASIN": math.asin,
                "ACOS": math.acos,
                "ATAN": math.atan,
                "LN": math.log,
                "LOG": math.log10,
                "EXP": math.exp,
            }[operation]
            result = fn(value)
            self._push_word(self.encode_float(result), 4)
            self._set_result_flags(result)
        except ValueError:
            self._push_word(0, 4)
            error = self.ERROR_ARGUMENT if operation in {"ASIN", "ACOS", "EXP"} else 0x04
            self._set_result_flags(0, error=error)
        except OverflowError:
            self._push_word(0, 4)
            self._set_result_flags(0, error=self.ERROR_OVERFLOW)

    def reset(self) -> None:
        # RESET terminates execution and clears status, but the 8231A
        # documentation explicitly leaves stack contents and the command
        # register unaffected.
        self.status_error = self.ERROR_NONE
        self.carry = False
        self._status_value = None
        self._busy_cycles = 0
        self._busy = False
        self._pending_result = None
        self._set_end(False)
        self._set_svreq(False)

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "stack": list(self.stack),
            "command": self.command,
            "status_error": self.status_error,
            "carry": self.carry,
            "status_value": self._status_value,
            "busy_cycles": self._busy_cycles,
            "busy": self._busy,
            "end": self._end,
            "svreq": self._svreq,
            "last_command_svreq": self._last_command_svreq,
            "pending_result": self._pending_result,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = float(state.get("clock_hz", self.clock_hz))
        values = list(state.get("stack", []))
        if len(values) > 16:
            raise ValueError("invalid 8231A stack state")
        self.stack.clear()
        self.stack.extend(int(value) & 0xFF for value in values)
        self.command = int(state.get("command", 0)) & 0xFF
        self.status_error = int(state.get("status_error", 0)) & 0x0F
        self.carry = bool(state.get("carry", False))
        self._status_value = state.get("status_value")
        self._busy_cycles = max(0, int(state.get("busy_cycles", 0)))
        self._busy = bool(state.get("busy", False))
        self._end = bool(state.get("end", False))
        self._svreq = bool(state.get("svreq", False))
        self._last_command_svreq = bool(state.get("last_command_svreq", False))
        pending = state.get("pending_result")
        self._pending_result = tuple(pending) if pending is not None else None


class Intel8231(Intel8231A):
    """Intel 8231-compatible APU interface.

    The 8231 and 8231A share the command/data stack architecture.  The A
    revision adds synchronous/asynchronous interface improvements and raises
    the supported clock rate; this standalone functional model therefore
    shares the arithmetic core while retaining the original 3 MHz default.
    """

    name = "intel-8231"

    def __init__(self, *, clock_hz: float = 3_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)


class Am9511A(Intel8231A):
    """AMD Am9511A reference name for the 8231A arithmetic processor.

    AMD's later documentation identifies the 8231A as the AMD-invented
    device commonly referred to as the Am9511A.  The command encoding, stack
    organization, floating-point format, status bits, and handshake behavior
    therefore share the same core model.  This class supplies the historical
    AMD part name without creating a divergent arithmetic implementation.
    """

    name = "amd-am9511a"

    def __init__(self, *, clock_hz: float = 3_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)
