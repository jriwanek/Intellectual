# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Intel4004Phase(str, Enum):
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    M1 = "M1"
    M2 = "M2"
    X1 = "X1"
    X2 = "X2"
    X3 = "X3"

    @property
    def clock_period(self) -> int:
        return {
            Intel4004Phase.A1: 1,
            Intel4004Phase.A2: 2,
            Intel4004Phase.A3: 3,
            Intel4004Phase.M1: 4,
            Intel4004Phase.M2: 5,
            Intel4004Phase.X1: 6,
            Intel4004Phase.X2: 7,
            Intel4004Phase.X3: 8,
        }[self]


@dataclass(frozen=True, slots=True)
class Intel4004TimingEvent:
    phase: Intel4004Phase
    instruction_pc: int
    cycle: int
    event_type: str = "instruction"


ONE_CYCLE_PHASES = tuple(Intel4004Phase)


def instruction_clock_periods(length: int) -> int:
    if length not in (1, 2):
        raise ValueError("4004 instruction cycle count must be 1 or 2")
    return 8 * length


def instruction_timing(length: int, pc: int) -> tuple[Intel4004TimingEvent, ...]:
    if length not in (1, 2):
        raise ValueError("4004 instruction cycle count must be 1 or 2")
    events: list[Intel4004TimingEvent] = []
    for cycle in range(1, length + 1):
        events.extend(Intel4004TimingEvent(phase, pc, cycle) for phase in ONE_CYCLE_PHASES)
    return tuple(events)
