# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.device import Device

# FIPS 46-3 DES tables.  The 8294 contains the DES algorithm in ROM; these
# tables are the reference implementation used by the emulated device.
_IP = [
    58,
    50,
    42,
    34,
    26,
    18,
    10,
    2,
    60,
    52,
    44,
    36,
    28,
    20,
    12,
    4,
    62,
    54,
    46,
    38,
    30,
    22,
    14,
    6,
    64,
    56,
    48,
    40,
    32,
    24,
    16,
    8,
    57,
    49,
    41,
    33,
    25,
    17,
    9,
    1,
    59,
    51,
    43,
    35,
    27,
    19,
    11,
    3,
    61,
    53,
    45,
    37,
    29,
    21,
    13,
    5,
    63,
    55,
    47,
    39,
    31,
    23,
    15,
    7,
]
_FP = [
    40,
    8,
    48,
    16,
    56,
    24,
    64,
    32,
    39,
    7,
    47,
    15,
    55,
    23,
    63,
    31,
    38,
    6,
    46,
    14,
    54,
    22,
    62,
    30,
    37,
    5,
    45,
    13,
    53,
    21,
    61,
    29,
    36,
    4,
    44,
    12,
    52,
    20,
    60,
    28,
    35,
    3,
    43,
    11,
    51,
    19,
    59,
    27,
    34,
    2,
    42,
    10,
    50,
    18,
    58,
    26,
    33,
    1,
    41,
    9,
    49,
    17,
    57,
    25,
]
_E = [
    32,
    1,
    2,
    3,
    4,
    5,
    4,
    5,
    6,
    7,
    8,
    9,
    8,
    9,
    10,
    11,
    12,
    13,
    12,
    13,
    14,
    15,
    16,
    17,
    16,
    17,
    18,
    19,
    20,
    21,
    20,
    21,
    22,
    23,
    24,
    25,
    24,
    25,
    26,
    27,
    28,
    29,
    28,
    29,
    30,
    31,
    32,
    1,
]
_P = [
    16,
    7,
    20,
    21,
    29,
    12,
    28,
    17,
    1,
    15,
    23,
    26,
    5,
    18,
    31,
    10,
    2,
    8,
    24,
    14,
    32,
    27,
    3,
    9,
    19,
    13,
    30,
    6,
    22,
    11,
    4,
    25,
]
_PC1 = [
    57,
    49,
    41,
    33,
    25,
    17,
    9,
    1,
    58,
    50,
    42,
    34,
    26,
    18,
    10,
    2,
    59,
    51,
    43,
    35,
    27,
    19,
    11,
    3,
    60,
    52,
    44,
    36,
    63,
    55,
    47,
    39,
    31,
    23,
    15,
    7,
    62,
    54,
    46,
    38,
    30,
    22,
    14,
    6,
    61,
    53,
    45,
    37,
    29,
    21,
    13,
    5,
    28,
    20,
    12,
    4,
]
_PC2 = [
    14,
    17,
    11,
    24,
    1,
    5,
    3,
    28,
    15,
    6,
    21,
    10,
    23,
    19,
    12,
    4,
    26,
    8,
    16,
    7,
    27,
    20,
    13,
    2,
    41,
    52,
    31,
    37,
    47,
    55,
    30,
    40,
    51,
    45,
    33,
    48,
    44,
    49,
    39,
    56,
    34,
    53,
    46,
    42,
    50,
    36,
    29,
    32,
]
_SHIFTS = [1, 1, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 2, 1]
_SBOX = [
    [
        14,
        4,
        13,
        1,
        2,
        15,
        11,
        8,
        3,
        10,
        6,
        12,
        5,
        9,
        0,
        7,
        0,
        15,
        7,
        4,
        14,
        2,
        13,
        1,
        10,
        6,
        12,
        11,
        9,
        5,
        3,
        8,
        4,
        1,
        14,
        8,
        13,
        6,
        2,
        11,
        15,
        12,
        9,
        7,
        3,
        10,
        5,
        0,
        15,
        12,
        8,
        2,
        4,
        9,
        1,
        7,
        5,
        11,
        3,
        14,
        10,
        0,
        6,
        13,
    ],
    [
        15,
        1,
        8,
        14,
        6,
        11,
        3,
        4,
        9,
        7,
        2,
        13,
        12,
        0,
        5,
        10,
        3,
        13,
        4,
        7,
        15,
        2,
        8,
        14,
        12,
        0,
        1,
        10,
        6,
        9,
        11,
        5,
        0,
        14,
        7,
        11,
        10,
        4,
        13,
        1,
        5,
        8,
        12,
        6,
        9,
        3,
        2,
        15,
        13,
        8,
        10,
        1,
        3,
        15,
        4,
        2,
        11,
        6,
        7,
        12,
        0,
        5,
        14,
        9,
    ],
    [
        10,
        0,
        9,
        14,
        6,
        3,
        15,
        5,
        1,
        13,
        12,
        7,
        11,
        4,
        2,
        8,
        13,
        7,
        0,
        9,
        3,
        4,
        6,
        10,
        2,
        8,
        5,
        14,
        12,
        11,
        15,
        1,
        13,
        6,
        4,
        9,
        8,
        15,
        3,
        0,
        11,
        1,
        2,
        12,
        5,
        10,
        14,
        7,
        1,
        10,
        13,
        0,
        6,
        9,
        8,
        7,
        4,
        15,
        14,
        3,
        11,
        5,
        2,
        12,
    ],
    [
        7,
        13,
        14,
        3,
        0,
        6,
        9,
        10,
        1,
        2,
        8,
        5,
        11,
        12,
        4,
        15,
        13,
        8,
        11,
        5,
        6,
        15,
        0,
        3,
        4,
        7,
        2,
        12,
        1,
        10,
        14,
        9,
        10,
        6,
        9,
        0,
        12,
        11,
        7,
        13,
        15,
        1,
        3,
        14,
        5,
        2,
        8,
        4,
        3,
        15,
        0,
        6,
        10,
        1,
        13,
        8,
        9,
        4,
        5,
        11,
        12,
        7,
        2,
        14,
    ],
    [
        2,
        12,
        4,
        1,
        7,
        10,
        11,
        6,
        8,
        5,
        3,
        15,
        13,
        0,
        14,
        9,
        14,
        11,
        2,
        12,
        4,
        7,
        13,
        1,
        5,
        0,
        15,
        10,
        3,
        9,
        8,
        6,
        4,
        2,
        1,
        11,
        10,
        13,
        7,
        8,
        15,
        9,
        12,
        5,
        6,
        3,
        0,
        14,
        11,
        8,
        12,
        7,
        1,
        14,
        2,
        13,
        6,
        15,
        0,
        9,
        10,
        4,
        5,
        3,
    ],
    [
        12,
        1,
        10,
        15,
        9,
        2,
        6,
        8,
        0,
        13,
        3,
        4,
        14,
        7,
        5,
        11,
        10,
        15,
        4,
        2,
        7,
        12,
        9,
        5,
        6,
        1,
        13,
        14,
        0,
        11,
        3,
        8,
        9,
        14,
        15,
        5,
        2,
        8,
        12,
        3,
        7,
        0,
        4,
        10,
        1,
        13,
        11,
        6,
        4,
        3,
        2,
        12,
        9,
        5,
        15,
        10,
        11,
        14,
        1,
        7,
        6,
        0,
        8,
        13,
    ],
    [
        4,
        11,
        2,
        14,
        15,
        0,
        8,
        13,
        3,
        12,
        9,
        7,
        5,
        10,
        6,
        1,
        13,
        0,
        11,
        7,
        4,
        9,
        1,
        10,
        14,
        3,
        5,
        12,
        2,
        15,
        8,
        6,
        1,
        4,
        11,
        13,
        12,
        3,
        7,
        14,
        10,
        15,
        6,
        8,
        0,
        5,
        9,
        2,
        6,
        11,
        13,
        8,
        1,
        4,
        10,
        7,
        9,
        5,
        0,
        15,
        14,
        2,
        3,
        12,
    ],
    [
        13,
        2,
        8,
        4,
        6,
        15,
        11,
        1,
        10,
        9,
        3,
        14,
        5,
        0,
        12,
        7,
        1,
        15,
        13,
        8,
        10,
        3,
        7,
        4,
        12,
        5,
        6,
        11,
        0,
        14,
        9,
        2,
        7,
        11,
        4,
        1,
        9,
        12,
        14,
        2,
        0,
        6,
        10,
        13,
        15,
        3,
        5,
        8,
        2,
        1,
        14,
        7,
        4,
        10,
        8,
        13,
        15,
        12,
        9,
        0,
        3,
        5,
        6,
        11,
    ],
]


def _perm(value: int, table: list[int], width: int) -> int:
    result = 0
    for bit in table:
        result = (result << 1) | ((value >> (width - bit)) & 1)
    return result


def _subkeys(key: int) -> list[int]:
    key56 = _perm(key, _PC1, 64)
    c, d = key56 >> 28, key56 & ((1 << 28) - 1)
    keys = []
    for shift in _SHIFTS:
        c = ((c << shift) | (c >> (28 - shift))) & ((1 << 28) - 1)
        d = ((d << shift) | (d >> (28 - shift))) & ((1 << 28) - 1)
        keys.append(_perm((c << 28) | d, _PC2, 56))
    return keys


def _f(right: int, key: int) -> int:
    expanded = _perm(right, _E, 32) ^ key
    s = 0
    for box in range(8):
        six = (expanded >> (42 - 6 * box)) & 0x3F
        row = ((six & 0x20) >> 4) | (six & 1)
        col = (six >> 1) & 0xF
        s = (s << 4) | _SBOX[box][row * 16 + col]
    return _perm(s, _P, 32)


def _crypt(block: int, key: int, decrypt: bool = False) -> int:
    value = _perm(block, _IP, 64)
    left, right = value >> 32, value & 0xFFFFFFFF
    keys = _subkeys(key)
    if decrypt:
        keys.reverse()
    for round_key in keys:
        left, right = right, left ^ _f(right, round_key)
    return _perm((right << 32) | left, _FP, 64)


class Intel8294(Device):
    """Intel 8294 Data Encryption/Decryption Unit (DEU).

    The device implements the 64-bit DES block operation with a 56-bit user
    key, an eight-byte key/data interface, status polling, three interrupt
    enables, and the seven-bit user output port described by Intel.
    """

    name = "intel-8294"
    COMMAND_ENTER_KEY = 0x40
    COMMAND_ENCRYPT = 0x30
    COMMAND_DECRYPT = 0x20
    COMMAND_SET_MODE = 0x00

    STATUS_KPE = 0x10
    STATUS_CF = 0x08
    STATUS_DEC = 0x04
    STATUS_IBF = 0x02
    STATUS_OBF = 0x01  # OBF is represented by bit 0 in the hardware status family.

    CONVERSION_CYCLES = 80

    def __init__(self, *, clock_hz: float = 1_000_000.0) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = float(clock_hz)
        self.key = bytearray(8)
        self.input_buffer = bytearray()
        self.output_buffer = bytearray()
        self.command = 0
        self.status = 0
        self.user_port = 0
        self.mode = 0
        self._key_input = False
        self._busy_cycles = 0

    @property
    def busy(self) -> bool:
        return self._busy_cycles > 0

    @property
    def ready(self) -> bool:
        return not self.busy and not (self.status & self.STATUS_IBF)

    @property
    def encrypting(self) -> bool:
        return not bool(self.status & self.STATUS_DEC)

    def read_status(self) -> int:
        value = self.status
        if self.output_buffer:
            value |= self.STATUS_OBF
        return value & 0xFF

    def write_command(self, command: int) -> None:
        command &= 0xFF
        self.command = command
        self.status &= ~self.STATUS_CF
        if command == self.COMMAND_ENTER_KEY:
            self._key_input = True
            self.input_buffer.clear()
        elif command == self.COMMAND_ENCRYPT:
            self.status &= ~self.STATUS_DEC
            self._key_input = False
        elif command == self.COMMAND_DECRYPT:
            self.status |= self.STATUS_DEC
            self._key_input = False
        elif command & 0xF0 == self.COMMAND_SET_MODE:
            self.mode = command & 0x0F

    def write_data(self, value: int) -> None:
        if self.status & self.STATUS_IBF:
            raise RuntimeError("8294 input buffer is full")
        self.input_buffer.append(value & 0xFF)
        self.status |= self.STATUS_IBF
        self._accept_input()

    def _accept_input(self) -> None:
        self.status &= ~self.STATUS_IBF
        if self._key_input:
            self.key[len(self.input_buffer) - 1] = self.input_buffer[-1]
            if len(self.input_buffer) == 8:
                self.status &= ~self.STATUS_KPE
                if any(byte.bit_count() % 2 == 0 for byte in self.key):
                    self.status |= self.STATUS_KPE
                self.status |= self.STATUS_CF
                self.input_buffer.clear()
                self._key_input = False
            return
        if len(self.input_buffer) == 8:
            block = int.from_bytes(self.input_buffer, "big")
            key = int.from_bytes(self.key, "big")
            result = _crypt(block, key, decrypt=not self.encrypting)
            self.output_buffer = bytearray(result.to_bytes(8, "big"))
            self.status |= self.STATUS_CF
            self._busy_cycles = self.CONVERSION_CYCLES
            self.input_buffer.clear()

    def read_data(self) -> int:
        if not self.output_buffer:
            return 0
        value = self.output_buffer.pop(0)
        if not self.output_buffer:
            self.status &= ~self.STATUS_CF
        return value

    def set_user_port(self, value: int) -> None:
        self.user_port = value & 0x7F

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must be non-negative")
        self._busy_cycles = max(0, self._busy_cycles - cycles)

    def reset(self) -> None:
        self.key[:] = b"\x00" * 8
        self.input_buffer.clear()
        self.output_buffer.clear()
        self.command = 0
        self.status = 0
        self.user_port = 0
        self.mode = 0
        self._key_input = False
        self._busy_cycles = 0

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "key": list(self.key),
            "input_buffer": list(self.input_buffer),
            "output_buffer": list(self.output_buffer),
            "command": self.command,
            "status": self.status,
            "user_port": self.user_port,
            "mode": self.mode,
            "key_input": self._key_input,
            "busy_cycles": self._busy_cycles,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = float(state.get("clock_hz", self.clock_hz))
        self.key = bytearray(int(x) & 0xFF for x in state.get("key", []))
        if len(self.key) != 8:
            raise ValueError("invalid 8294 key state")
        self.input_buffer = bytearray(int(x) & 0xFF for x in state.get("input_buffer", []))
        self.output_buffer = bytearray(int(x) & 0xFF for x in state.get("output_buffer", []))
        self.command = int(state.get("command", 0)) & 0xFF
        self.status = int(state.get("status", 0)) & 0xFF
        self.user_port = int(state.get("user_port", 0)) & 0x7F
        self.mode = int(state.get("mode", 0)) & 0x0F
        self._key_input = bool(state.get("key_input", False))
        self._busy_cycles = max(0, int(state.get("busy_cycles", 0)))


class Intel8294A(Intel8294):
    """Intel 8294A DEU, the higher-throughput 400-byte/sec grade."""

    name = "intel-8294a"
    CONVERSION_CYCLES = 16

    def __init__(self, *, clock_hz: float = 1_000_000.0) -> None:
        super().__init__(clock_hz=clock_hz)
