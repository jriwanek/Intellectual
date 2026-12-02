# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TimingResult:
    """Timing consumed by one machine-level CPU operation."""

    cpu_cycles: int
    wait_states: int = 0

    @property
    def total_cycles(self) -> int:
        return self.cpu_cycles + self.wait_states


class TimingAccumulator:
    """Collect bus wait states generated while a CPU operation executes."""

    def __init__(self) -> None:
        self.wait_states = 0

    def observe(self, transaction) -> None:
        self.wait_states += max(0, int(getattr(transaction, "wait_states", 0)))

    def result(self, cpu_cycles: int) -> TimingResult:
        cpu_cycles = int(cpu_cycles)
        if cpu_cycles < 0:
            raise ValueError("cpu_cycles must not be negative")
        return TimingResult(cpu_cycles, self.wait_states)
