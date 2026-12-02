# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class CPUCapabilities:
    """Architectural capabilities exposed to generic tooling."""

    word_size: int
    address_width: int
    has_memory_bus: bool = True
    has_io_ports: bool = False
    has_interrupts: bool = False
    cycle_accurate: bool = False
    supports_call_stack: bool = False
    supports_step_over: bool = False
    supports_step_out: bool = False


@dataclass(frozen=True, slots=True)
class RegisterInfo:
    """Generic debugger metadata for one register."""

    name: str
    width: int
    value: int
    group: str = "general"


class CPU(ABC):
    """
    Minimal CPU contract.

    Architecture-specific registers, flags, stacks, instruction decoding,
    and bus timing belong to subclasses.
    """

    name: str = "unknown"
    capabilities: CPUCapabilities

    @abstractmethod
    def reset(self) -> None: ...

    @abstractmethod
    def tick(self, cycles: int = 1) -> None: ...

    @abstractmethod
    def registers(self) -> tuple[RegisterInfo, ...]: ...

    @abstractmethod
    def save_state(self) -> dict[str, Any]: ...

    @abstractmethod
    def load_state(self, state: dict[str, Any]) -> None: ...
