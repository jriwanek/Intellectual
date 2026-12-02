# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.deu8294 import _crypt
from emulator.devices.device import Device


class Am9518(Device):
    """Logical AMD Am9518 / AmZ8068 Data Ciphering Processor.

    The model exposes the documented DES engine and its three-port security
    boundary (master, slave and key) without pretending to reproduce every
    undocumented pin-level bus state.  DES uses 64-bit blocks with 56 key
    bits carried in an eight-byte DES key including parity bits.
    """

    name = "am9518"
    CLOCK_HZ = 2_000_000.0
    MODES = ("ECB", "CBC", "CFB")

    def __init__(self, *, clock_hz: float = CLOCK_HZ) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = float(clock_hz)
        self.mode = "ECB"
        self.decrypt = False
        self.encrypt_key = bytes(8)
        self.decrypt_key = bytes(8)
        self.master_key = bytes(8)
        self.initialization_vector = bytes(8)
        self.input_block = bytes(8)
        self.output_block = bytes(8)
        self.busy_clocks = 0
        self.complete = False
        self.key_parity_error = False
        self.master_port = bytearray()
        self.slave_port = bytearray()
        self.key_port = bytearray()

    @staticmethod
    def _odd_parity_ok(key: bytes) -> bool:
        return all(byte.bit_count() & 1 for byte in key)

    @property
    def ready(self) -> bool:
        return self.busy_clocks == 0

    @property
    def throughput_bytes_per_second(self) -> float:
        return self.clock_hz / 8.0

    def set_mode(self, mode: str) -> None:
        mode = mode.upper()
        if mode not in self.MODES:
            raise ValueError(f"unsupported Am9518 mode: {mode}")
        self.mode = mode

    def load_key(self, key: bytes | bytearray, *, register: str = "encrypt") -> None:
        key = bytes(key)
        if len(key) != 8:
            raise ValueError("Am9518 key must contain exactly 8 bytes")
        if not self._odd_parity_ok(key):
            self.key_parity_error = True
            raise ValueError("Am9518 key parity error")
        register = register.lower()
        if register == "encrypt":
            self.encrypt_key = key
        elif register == "decrypt":
            self.decrypt_key = key
        elif register == "master":
            self.master_key = key
        else:
            raise ValueError("register must be encrypt, decrypt, or master")
        self.key_port.extend(key)
        self.key_parity_error = False

    def set_initialization_vector(self, iv: bytes | bytearray) -> None:
        iv = bytes(iv)
        if len(iv) != 8:
            raise ValueError("Am9518 initialization vector must contain exactly 8 bytes")
        self.initialization_vector = iv

    def start(self, block: bytes | bytearray, *, decrypt: bool = False) -> None:
        if not self.ready:
            raise RuntimeError("Am9518 is busy")
        block = bytes(block)
        if len(block) != 8:
            raise ValueError("Am9518 data block must contain exactly 8 bytes")
        key = self.decrypt_key if decrypt else self.encrypt_key
        if not self._odd_parity_ok(key):
            raise ValueError("Am9518 key parity error")
        self.input_block = block
        self.decrypt = bool(decrypt)
        self.output_block = bytes(8)
        self.complete = False
        self.busy_clocks = 8
        self.master_port.extend(block)

    def encrypt(self, block: bytes | bytearray) -> None:
        self.start(block, decrypt=False)

    def decrypt_block(self, block: bytes | bytearray) -> None:
        self.start(block, decrypt=True)

    def _process(self) -> None:
        key = self.decrypt_key if self.decrypt else self.encrypt_key
        if self.mode == "ECB":
            value = _crypt(
                int.from_bytes(self.input_block, "big"),
                int.from_bytes(key, "big"),
                decrypt=self.decrypt,
            )
        elif self.mode == "CBC":
            if self.decrypt:
                value = _crypt(
                    int.from_bytes(self.input_block, "big"),
                    int.from_bytes(key, "big"),
                    decrypt=True,
                )
                value ^= int.from_bytes(self.initialization_vector, "big")
            else:
                value = int.from_bytes(self.input_block, "big") ^ int.from_bytes(
                    self.initialization_vector, "big"
                )
                value = _crypt(value, int.from_bytes(key, "big"), decrypt=False)
            self.initialization_vector = (
                self.input_block if self.decrypt else value.to_bytes(8, "big")
            )
        else:  # CFB uses an 8-bit feedback unit on the documented DCP.
            register = self.initialization_vector
            result = bytearray()
            for byte in self.input_block:
                stream = _crypt(
                    int.from_bytes(register, "big"), int.from_bytes(key, "big"), decrypt=False
                ).to_bytes(8, "big")
                output = byte ^ stream[0]
                result.append(output)
                feedback = byte if self.decrypt else output
                register = register[1:] + bytes((feedback,))
            value = bytes(result)
            self.initialization_vector = register
            self.output_block = value
            self.slave_port.extend(value)
            return
        self.output_block = value.to_bytes(8, "big")
        self.slave_port.extend(self.output_block)

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must be non-negative")
        if self.busy_clocks == 0:
            return
        self.busy_clocks = max(0, self.busy_clocks - cycles)
        if self.busy_clocks == 0:
            self._process()
            self.complete = True

    def read_output(self) -> bytes:
        if not self.complete:
            raise RuntimeError("Am9518 output is not ready")
        return self.output_block

    def reset(self) -> None:
        self.__init__(clock_hz=self.clock_hz)

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "mode": self.mode,
            "decrypt": self.decrypt,
            "encrypt_key": list(self.encrypt_key),
            "decrypt_key": list(self.decrypt_key),
            "master_key": list(self.master_key),
            "initialization_vector": list(self.initialization_vector),
            "input_block": list(self.input_block),
            "output_block": list(self.output_block),
            "busy_clocks": self.busy_clocks,
            "complete": self.complete,
            "key_parity_error": self.key_parity_error,
            "master_port": list(self.master_port),
            "slave_port": list(self.slave_port),
            "key_port": list(self.key_port),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = float(state.get("clock_hz", self.clock_hz))
        self.set_mode(str(state.get("mode", "ECB")))
        self.decrypt = bool(state.get("decrypt", False))
        for name in (
            "encrypt_key",
            "decrypt_key",
            "master_key",
            "initialization_vector",
            "input_block",
            "output_block",
        ):
            value = bytes(int(x) & 0xFF for x in state.get(name, []))
            if len(value) != 8:
                raise ValueError(f"invalid Am9518 {name} state")
            setattr(self, name, value)
        self.busy_clocks = max(0, int(state.get("busy_clocks", 0)))
        self.complete = bool(state.get("complete", False))
        self.key_parity_error = bool(state.get("key_parity_error", False))
        self.master_port = bytearray(int(x) & 0xFF for x in state.get("master_port", []))
        self.slave_port = bytearray(int(x) & 0xFF for x in state.get("slave_port", []))
        self.key_port = bytearray(int(x) & 0xFF for x in state.get("key_port", []))


class AmZ8068(Am9518):
    """Zilog second-source identity for the Am9518 DCP boundary."""

    name = "amz8068"
    CLOCK_HZ = 4_000_000.0
