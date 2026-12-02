# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Intel8008State(str, Enum):
    T1 = "T1"
    T1I = "T1I"
    T2 = "T2"
    WAIT = "WAIT"
    T3 = "T3"
    STOPPED = "STOPPED"
    T4 = "T4"
    T5 = "T5"

    @property
    def code(self) -> tuple[int, int, int]:
        return {
            Intel8008State.T1: (0, 1, 0),
            Intel8008State.T1I: (0, 1, 1),
            Intel8008State.T2: (0, 0, 1),
            Intel8008State.WAIT: (0, 0, 0),
            Intel8008State.T3: (1, 0, 0),
            Intel8008State.STOPPED: (1, 1, 0),
            Intel8008State.T4: (1, 1, 1),
            Intel8008State.T5: (1, 0, 1),
        }[self]


class Intel8008CycleType(str, Enum):
    PCI = "PCI"  # instruction fetch
    PCR = "PCR"  # memory read
    PCC = "PCC"  # command I/O
    PCW = "PCW"  # memory write


@dataclass(frozen=True, slots=True)
class Intel8008BusEvent:
    state: Intel8008State
    cycle_type: Intel8008CycleType | None
    address: int | None = None
    data: int | None = None
    direction: str | None = None
    interrupt: bool = False
    sync: bool = False
    cycle: int = 1


@dataclass(frozen=True, slots=True)
class Intel8008StateEvent:
    state: Intel8008State
    cycle_type: Intel8008CycleType | None
    pc: int
    interrupt: bool = False
    wait: bool = False


def clock_periods_for_states(states: int) -> int:
    """Convert architectural 8008 states to two-phase clock periods."""
    if states < 0:
        raise ValueError("states must not be negative")
    return states * 2
