# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.deu8294 import _crypt
from emulator.devices.device import Device


class WesternDigitalWD2001(Device):
    """Logical Western Digital WD2001 DES encryption/decryption device.

    The WD2001 is the single-port 28-pin member of Western Digital's
    WD2001/WD2002 family.  This model deliberately exposes the documented
    block/key operation and transfer timing without pretending that the
    incomplete surviving pin/register documentation defines a universal CPU
    register map.
    """

    name = "wd2001"
    CLOCK_RATES_HZ = (500_000, 2_000_000, 3_000_000)
    LOAD_CLOCKS = 24
    ALGORITHM_CLOCKS = 48
    UNLOAD_CLOCKS = 24
    RESET_CLOCKS = 1
    TOTAL_CLOCKS = 98  # Western Digital validation note reports 98 clock times total.

    def __init__(self, *, clock_hz: float = 500_000.0) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = float(clock_hz)
        self.key = bytes(8)
        self.input_block = bytes(8)
        self.output_block = bytes(8)
        self.decrypt = False
        self.busy_clocks = 0
        self.key_parity_error = False
        self.complete = False

    @property
    def ready(self) -> bool:
        return self.busy_clocks == 0

    @property
    def transfer_time_seconds(self) -> float:
        return self.TOTAL_CLOCKS / self.clock_hz

    @staticmethod
    def _odd_parity_ok(key: bytes) -> bool:
        return all(byte.bit_count() & 1 for byte in key)

    def load_key(self, key: bytes | bytearray) -> None:
        key = bytes(key)
        if len(key) != 8:
            raise ValueError("WD2001 key must contain exactly 8 bytes")
        self.key = key
        self.key_parity_error = not self._odd_parity_ok(key)

    def start(self, block: bytes | bytearray, *, decrypt: bool = False) -> None:
        if not self.ready:
            raise RuntimeError("WD2001 is busy")
        if len(block) != 8:
            raise ValueError("WD2001 data block must contain exactly 8 bytes")
        if self.key_parity_error:
            raise ValueError("WD2001 key parity error")
        self.input_block = bytes(block)
        self.decrypt = bool(decrypt)
        self.output_block = bytes(8)
        self.complete = False
        self.busy_clocks = self.TOTAL_CLOCKS

    def encrypt(self, block: bytes | bytearray) -> None:
        self.start(block, decrypt=False)

    def decrypt_block(self, block: bytes | bytearray) -> None:
        self.start(block, decrypt=True)

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must be non-negative")
        if self.busy_clocks == 0:
            return
        previous = self.busy_clocks
        self.busy_clocks = max(0, self.busy_clocks - cycles)
        if previous > self.ALGORITHM_CLOCKS + self.UNLOAD_CLOCKS >= self.busy_clocks:
            pass
        if self.busy_clocks == 0:
            value = int.from_bytes(self.input_block, "big")
            key = int.from_bytes(self.key, "big")
            value = _crypt(value, key, decrypt=self.decrypt)
            self.output_block = value.to_bytes(8, "big")
            self.complete = True

    def read_output(self) -> bytes:
        if not self.complete:
            raise RuntimeError("WD2001 output is not ready")
        return self.output_block

    def reset(self) -> None:
        self.key = bytes(8)
        self.input_block = bytes(8)
        self.output_block = bytes(8)
        self.decrypt = False
        self.busy_clocks = 0
        self.key_parity_error = False
        self.complete = False

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "key": list(self.key),
            "input_block": list(self.input_block),
            "output_block": list(self.output_block),
            "decrypt": self.decrypt,
            "busy_clocks": self.busy_clocks,
            "key_parity_error": self.key_parity_error,
            "complete": self.complete,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = float(state.get("clock_hz", self.clock_hz))
        self.key = bytes(int(x) & 0xFF for x in state.get("key", []))
        self.input_block = bytes(int(x) & 0xFF for x in state.get("input_block", []))
        self.output_block = bytes(int(x) & 0xFF for x in state.get("output_block", []))
        if len(self.key) != 8 or len(self.input_block) != 8 or len(self.output_block) != 8:
            raise ValueError("invalid WD2001 byte-array state")
        self.decrypt = bool(state.get("decrypt", False))
        self.busy_clocks = max(0, int(state.get("busy_clocks", 0)))
        self.key_parity_error = bool(state.get("key_parity_error", False))
        self.complete = bool(state.get("complete", False))


class WesternDigitalWD2002(WesternDigitalWD2001):
    """Logical WD2002 dual-port variant.

    The encryption engine and documented 64-bit/56-bit operation are shared
    with WD2001; the model records the separate clear/cipher interface as a
    topology distinction for later pin-level integration.
    """

    name = "wd2002"
    dual_port = True
