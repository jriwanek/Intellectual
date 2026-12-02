# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class ClockMode(Enum):
    """How the machine clock is advanced."""

    REAL_TIME = "real_time"
    UNLIMITED = "unlimited"
    SINGLE_STEP = "single_step"


class Clocked(Protocol):
    def tick(self, cycles: int) -> None: ...


@dataclass(slots=True)
class Clock:
    """
    Machine clock.

    The clock itself does not sleep and does not know about Qt. A frontend or
    scheduler decides when to advance it.
    """

    frequency_hz: int
    mode: ClockMode = ClockMode.UNLIMITED
    total_cycles: int = 0

    def __post_init__(self) -> None:
        if self.frequency_hz <= 0:
            raise ValueError("frequency_hz must be positive")

    def advance(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        self.total_cycles += cycles

    def reset(self) -> None:
        self.total_cycles = 0
