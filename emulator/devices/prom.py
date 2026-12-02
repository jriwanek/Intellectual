# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class _IntelPROM(Device):
    """Common logical model for Intel one-time/UV-programmable 8-bit PROMs."""

    ROM_SIZE = 0
    ERASED_VALUE = 0x00
    PROGRAM_DIRECTION = "or"
    ACCESS_TIME_NS = None

    def __init__(self, contents: bytes | bytearray = b"", *, selected: bool = True) -> None:
        if len(contents) > self.ROM_SIZE:
            raise ValueError(f"{self.name} image must not exceed {self.ROM_SIZE} bytes")
        self.memory = bytearray([self.ERASED_VALUE] * self.ROM_SIZE)
        self.memory[: len(contents)] = contents
        self.selected = bool(selected)
        self.programming_enabled = False
        self.last_program_address = 0
        self.last_program_data = self.ERASED_VALUE

    @property
    def size(self) -> int:
        return self.ROM_SIZE

    def set_selected(self, selected: bool) -> None:
        self.selected = bool(selected)

    def read_program(self, address: int) -> int:
        address = int(address)
        if not 0 <= address < self.ROM_SIZE:
            raise IndexError(address)
        return self.memory[address]

    def read_data(self, address: int) -> int | None:
        return self.read_program(address) if self.selected else None

    def bus_drive(self, address: int) -> int | None:
        return self.read_data(address)

    def read(self, offset: int) -> int:
        value = self.read_data(offset)
        if value is None:
            raise PermissionError(f"{self.name} is not selected")
        return value

    def peek(self, offset: int = 0) -> int:
        return self.read_program(offset)

    def write(self, offset: int, value: int) -> None:
        raise PermissionError(f"{self.name} cannot be programmed through the CPU memory interface")

    def set_programming_enabled(self, enabled: bool) -> None:
        self.programming_enabled = bool(enabled)

    def program_byte(self, address: int, value: int) -> None:
        if not self.programming_enabled:
            raise RuntimeError(f"{self.name} programming is not enabled")
        address = int(address)
        value = int(value)
        if not 0 <= address < self.ROM_SIZE:
            raise IndexError(address)
        if not 0 <= value <= 0xFF:
            raise ValueError("PROM byte value must be 0..255")
        current = self.memory[address]
        if current | value != value and self.PROGRAM_DIRECTION == "or":
            raise ValueError(f"{self.name} programming cannot clear an already programmed bit")
        if self.PROGRAM_DIRECTION == "or":
            self.memory[address] = current | value
        else:
            self.memory[address] = current & value
        self.last_program_address = address
        self.last_program_data = value

    def program(self, image: bytes | bytearray, *, offset: int = 0) -> None:
        offset = int(offset)
        if not 0 <= offset <= self.ROM_SIZE or len(image) > self.ROM_SIZE - offset:
            raise ValueError(f"{self.name} image does not fit in device")
        for index, value in enumerate(image):
            self.program_byte(offset + index, value)

    def erase(self) -> None:
        raise PermissionError(f"{self.name} is not erasable")

    def reset(self) -> None:
        self.programming_enabled = False
        self.last_program_address = 0
        self.last_program_data = self.ERASED_VALUE

    def save_state(self) -> dict[str, Any]:
        return {
            "memory": bytes(self.memory),
            "selected": self.selected,
            "programming_enabled": self.programming_enabled,
            "last_program_address": self.last_program_address,
            "last_program_data": self.last_program_data,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        memory = bytes(state["memory"])
        if len(memory) != self.ROM_SIZE:
            raise ValueError(f"{self.name} ROM size differs from saved state")
        self.memory[:] = memory
        self.selected = bool(state.get("selected", True))
        self.programming_enabled = bool(state.get("programming_enabled", False))
        self.last_program_address = int(state.get("last_program_address", 0))
        self.last_program_data = int(state.get("last_program_data", self.ERASED_VALUE)) & 0xFF


class Intel8604(_IntelPROM):
    """Intel 8604 512 x 8 electrically programmable, non-erasable PROM.

    The logical programming model represents the permanent PROM operation:
    an initially clear bit can be programmed to one, but cannot subsequently
    be cleared. Programming-voltage pulse shape and package-level electrical
    timing are intentionally outside this functional model.
    """

    name = "8604"
    ROM_SIZE = 512
    ACCESS_TIME_NS = 100


class Intel8702A(_IntelPROM):
    """Intel 8702A 256 x 8 UV-erasable PROM.

    The cleared state is zero. Programming changes selected zero bits to one;
    UV erasure restores the complete device to zero. UV exposure and the
    programming-voltage pulse sequence are intentionally abstracted.
    """

    name = "8702A"
    ROM_SIZE = 256
    ACCESS_TIME_NS = 100

    def erase(self) -> None:
        self.memory[:] = bytes([self.ERASED_VALUE]) * self.ROM_SIZE
