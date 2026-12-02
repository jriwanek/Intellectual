# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.cpu.intel4004.timing import (
    Intel4004Phase as Intel4040Phase,
)
from emulator.cpu.intel4004.timing import (
    Intel4004TimingEvent as Intel4040TimingEvent,
)
from emulator.cpu.intel4004.timing import (
    instruction_clock_periods,
    instruction_timing,
)

__all__ = [
    "Intel4040Phase",
    "Intel4040TimingEvent",
    "instruction_clock_periods",
    "instruction_timing",
    "interrupt_timing",
]


def interrupt_timing(pc: int) -> tuple[Intel4040TimingEvent, ...]:
    """Return the 4040 interrupt-acknowledge timing sequence.

    Intel's MCS-40 timing documentation shows interrupt recognition followed
    by the forced JMS to page 0, location 3 over the interrupt-entry timing
    sequence.  At instruction-boundary granularity this is represented as
    three complete MCS-40 machine cycles; the forced transfer is identified
    by ``event_type`` rather than pretending it was fetched from program ROM.
    """
    events: list[Intel4040TimingEvent] = []
    for cycle in range(1, 4):
        events.extend(
            Intel4040TimingEvent(phase, pc, cycle, "interrupt") for phase in Intel4040Phase
        )
    return tuple(events)
