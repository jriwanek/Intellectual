# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntFlag
from typing import Iterator

from emulator.bus.mcs80_cycle import (
    MCS80MachineCycleKind,
    MCS80TimingEvent,
    MCS80TimingState,
    machine_cycle_descriptor,
    timing_event,
)


class Intel8080MachineCycle(str, Enum):
    """8080 machine-cycle classes exposed on the status/control interface."""

    FETCH = "FETCH"
    MEMORY_READ = "MEMORY_READ"
    MEMORY_WRITE = "MEMORY_WRITE"
    STACK_READ = "STACK_READ"
    STACK_WRITE = "STACK_WRITE"
    INPUT = "INPUT"
    OUTPUT = "OUTPUT"
    INTERRUPT = "INTERRUPT"
    HALT = "HALT"
    HALT_INTERRUPT = "HALT_INTERRUPT"
    RESET = "RESET"
    HOLD = "HOLD"
    INTERNAL = "INTERNAL"


def to_mcs80_cycle(cycle: Intel8080MachineCycle) -> MCS80MachineCycleKind:
    """Map an 8080 machine-cycle name to its common MCS-80 semantic class."""
    if cycle == Intel8080MachineCycle.INTERRUPT:
        return MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE
    return MCS80MachineCycleKind(cycle.value)


def to_mcs80_state(state: Intel8080State) -> MCS80TimingState:
    """Map an 8080 T-state to its common MCS-80 semantic class."""
    return MCS80TimingState(state.value)


def cycle_descriptor(cycle: Intel8080MachineCycle):
    """Return common semantic metadata while retaining the 8080 cycle type."""
    return machine_cycle_descriptor(to_mcs80_cycle(cycle))


def to_mcs80_timing_event(event: "Intel8080TimingEvent") -> MCS80TimingEvent:
    """Project an 8080 timing event onto the common MCS-80 semantic layer."""
    return timing_event(
        to_mcs80_cycle(event.cycle),
        to_mcs80_state(event.state),
        address=event.address,
        data=event.data,
        read=event.dbin,
        write=event.write,
        wait=event.wait,
        ready=event.ready,
        hold=event.hlda,
        bus_floating=event.bus_floating,
    )


class Intel8080StatusBit(IntFlag):
    """8080 status-word bit definitions, in data-bus bit positions."""

    INTERRUPT_ACKNOWLEDGE = 0x01
    WRITE = 0x02
    STACK = 0x04
    HALT = 0x08
    OUTPUT = 0x10
    MACHINE_CYCLE_1 = 0x20
    INPUT = 0x40
    MEMORY_READ = 0x80


class Intel8080State(str, Enum):
    """8080 machine states."""

    T1 = "T1"
    T2 = "T2"
    WAIT = "TW"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    HOLD = "TWH"


@dataclass(frozen=True, slots=True)
class Intel8080InstructionTiming:
    opcode: int
    cycles: int
    states: int
    machine_cycles: tuple[Intel8080MachineCycle, ...]
    conditional: bool = False

    @property
    def clock_phases(self) -> int:
        """Return the number of phase intervals represented by the states."""
        return self.states


@dataclass(frozen=True, slots=True)
class Intel8080TimingEvent:
    """One externally observable 8080 machine state.

    The event model deliberately describes the CPU-side bus/control interface;
    it does not model the analog clock-generator delays of the original
    two-phase 8080 system.
    """

    cycle: Intel8080MachineCycle
    state: Intel8080State
    address: int | None = None
    data: int | None = None
    status: int = 0
    sync: bool = False
    dbin: bool = False
    write: bool = False
    wait: bool = False
    ready: bool = True
    operation: str | None = None
    hlda: bool = False
    bus_floating: bool = False


_STATUS_BITS = {
    Intel8080MachineCycle.INTERRUPT: 0x23,
    Intel8080MachineCycle.MEMORY_READ: 0x82,
    Intel8080MachineCycle.MEMORY_WRITE: 0x02,
    Intel8080MachineCycle.STACK_READ: 0x86,
    Intel8080MachineCycle.STACK_WRITE: 0x04,
    Intel8080MachineCycle.INPUT: 0x42,
    Intel8080MachineCycle.OUTPUT: 0x10,
    Intel8080MachineCycle.FETCH: 0xA2,
    Intel8080MachineCycle.HALT: 0x8A,
    Intel8080MachineCycle.HALT_INTERRUPT: 0x2B,
    Intel8080MachineCycle.HOLD: 0x00,
    Intel8080MachineCycle.RESET: 0x00,
    Intel8080MachineCycle.INTERNAL: 0x00,
}


def status_word(cycle: Intel8080MachineCycle) -> int:
    """Return the documented 8080 status byte for a machine-cycle class."""
    return _STATUS_BITS[cycle]


def decode_status(status: int) -> Intel8080StatusBit:
    """Decode an 8080 status byte into named status-word bits."""
    return Intel8080StatusBit(status & 0xFF)


def _timing(opcode: int, cycles: int, states: int, *machine_cycles, conditional: bool = False):
    return Intel8080InstructionTiming(
        opcode & 0xFF,
        cycles,
        states,
        tuple(machine_cycles) or (Intel8080MachineCycle.FETCH,),
        conditional,
    )


def instruction_timing(opcode: int, *, taken: bool | None = None) -> Intel8080InstructionTiming:
    """Return documented baseline 8080 instruction timing.

    ``taken`` selects the timing of conditional CALL/RET instructions.  The
    returned machine-cycle taxonomy is a timing foundation; READY/WAIT,
    HOLD, interrupt acknowledge, and per-T-state execution are modeled by the
    timing engine in this module and subsequent Phase 10 work.
    """
    opcode &= 0xFF

    if opcode == 0x76:
        return _timing(opcode, 1, 7, Intel8080MachineCycle.FETCH)
    if opcode == 0x00 or opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
        return _timing(opcode, 1, 4)
    if opcode == 0xCB:
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
        )
    if opcode == 0xD9:
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.STACK_READ,
        )
    if opcode in (0xDD, 0xED, 0xFD):
        return _timing(
            opcode,
            5,
            17,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
        )

    if (opcode & 0xCF) == 0x01:
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
        )
    if (opcode & 0xCF) in (0x03, 0x0B):
        return _timing(opcode, 1, 5)

    if opcode in (0x02, 0x0A, 0x12, 0x1A):
        cycle = (
            Intel8080MachineCycle.MEMORY_WRITE
            if opcode in (0x02, 0x12)
            else Intel8080MachineCycle.MEMORY_READ
        )
        return _timing(opcode, 2, 7, Intel8080MachineCycle.FETCH, cycle)
    if (opcode & 0xC7) in (0x04, 0x05):
        register = (opcode >> 3) & 7
        if register == 6:
            return _timing(
                opcode,
                3,
                10,
                Intel8080MachineCycle.FETCH,
                Intel8080MachineCycle.MEMORY_READ,
                Intel8080MachineCycle.MEMORY_WRITE,
            )
        return _timing(opcode, 1, 5, Intel8080MachineCycle.FETCH)
    if opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
        return _timing(opcode, 1, 4)
    if opcode in (0x09, 0x19, 0x29, 0x39):
        return _timing(opcode, 2, 10, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.INTERNAL)

    if (opcode & 0xC7) == 0x06:
        register = (opcode >> 3) & 7
        if register == 6:
            return _timing(
                opcode,
                3,
                10,
                Intel8080MachineCycle.FETCH,
                Intel8080MachineCycle.MEMORY_READ,
                Intel8080MachineCycle.MEMORY_WRITE,
            )
        return _timing(opcode, 2, 7, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.MEMORY_READ)

    if opcode == 0x22:
        return _timing(
            opcode,
            5,
            16,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_WRITE,
            Intel8080MachineCycle.MEMORY_WRITE,
        )
    if opcode == 0x2A:
        return _timing(
            opcode,
            5,
            16,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
        )
    if opcode in (0x32, 0x3A):
        cycle = (
            Intel8080MachineCycle.MEMORY_WRITE
            if opcode == 0x32
            else Intel8080MachineCycle.MEMORY_READ
        )
        return _timing(
            opcode,
            4,
            13,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            cycle,
        )

    if 0x40 <= opcode <= 0x7F and opcode != 0x76:
        dst = (opcode >> 3) & 7
        src = opcode & 7
        if dst == 6:
            return _timing(
                opcode, 2, 7, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.MEMORY_WRITE
            )
        if src == 6:
            return _timing(
                opcode, 2, 7, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.MEMORY_READ
            )
        return _timing(opcode, 1, 5, Intel8080MachineCycle.FETCH)

    if 0x80 <= opcode <= 0xBF:
        memory = (opcode & 7) == 6
        return _timing(
            opcode,
            2 if memory else 1,
            7 if memory else 4,
            Intel8080MachineCycle.FETCH,
            *((Intel8080MachineCycle.MEMORY_READ,) if memory else ()),
        )

    if opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
        return _timing(opcode, 2, 7, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.MEMORY_READ)

    if opcode == 0xC3 or (opcode & 0xC7) == 0xC2:
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            conditional=(opcode & 0xC7) == 0xC2,
        )

    if opcode == 0xCD:
        return _timing(
            opcode,
            5,
            17,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
        )
    if (opcode & 0xC7) == 0xC4:
        if taken is None:
            taken = True
        return _timing(
            opcode,
            5 if taken else 3,
            17 if taken else 11,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.MEMORY_READ,
            *(
                (Intel8080MachineCycle.STACK_WRITE, Intel8080MachineCycle.STACK_WRITE)
                if taken
                else ()
            ),
            conditional=True,
        )

    if opcode == 0xC9:
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.STACK_READ,
        )
    if (opcode & 0xC7) == 0xC0:
        if taken is None:
            taken = True
        return _timing(
            opcode,
            3 if taken else 1,
            11 if taken else 5,
            Intel8080MachineCycle.FETCH,
            *(
                (Intel8080MachineCycle.STACK_READ, Intel8080MachineCycle.STACK_READ)
                if taken
                else ()
            ),
            conditional=True,
        )

    if (opcode & 0xC7) == 0xC7:
        return _timing(
            opcode,
            3,
            11,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
        )
    if opcode in (0xC5, 0xD5, 0xE5, 0xF5):
        return _timing(
            opcode,
            3,
            11,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
        )
    if opcode in (0xC1, 0xD1, 0xE1, 0xF1):
        return _timing(
            opcode,
            3,
            10,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.STACK_READ,
        )

    if opcode in (0xDB, 0xD3):
        cycle = Intel8080MachineCycle.INPUT if opcode == 0xDB else Intel8080MachineCycle.OUTPUT
        return _timing(
            opcode, 3, 10, Intel8080MachineCycle.FETCH, Intel8080MachineCycle.MEMORY_READ, cycle
        )
    if opcode == 0xE3:
        return _timing(
            opcode,
            5,
            18,
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
        )
    if opcode in (0xE9, 0xF9):
        return _timing(opcode, 1, 5)
    if opcode == 0xEB:
        return _timing(opcode, 1, 4)
    if opcode in (0xF3, 0xFB):
        return _timing(opcode, 1, 4)

    return _timing(opcode, 1, 4)


def _cycle_state_counts(timing: Intel8080InstructionTiming) -> list[int]:
    """Split total instruction states across the documented machine cycles."""
    base = []
    remaining = timing.states
    for cycle in timing.machine_cycles:
        if cycle == Intel8080MachineCycle.FETCH:
            count = 4
        elif cycle == Intel8080MachineCycle.INTERNAL:
            count = min(remaining, 3)
        else:
            count = 3
        base.append(count)
        remaining -= count
    if remaining:
        base[-1] += remaining
    return base


def iter_timing_events(
    timing: Intel8080InstructionTiming,
    *,
    address: int = 0,
    ready: bool | Iterator[bool] = True,
) -> Iterator[Intel8080TimingEvent]:
    """Generate a deterministic T-state bus/control trace for an instruction.

    This is the Phase 10-5 timing foundation. It models T1/T2/T3 and optional
    T4/T5 states, plus READY-driven TW insertion. Architectural execution is
    intentionally outside this generator; later work will bind each event to
    the CPU micro-operations and real bus transactions.
    """
    ready_values = iter(ready) if not isinstance(ready, bool) else None
    current_address = address & 0xFFFF

    for cycle, state_count in zip(timing.machine_cycles, _cycle_state_counts(timing)):
        status = status_word(cycle)
        state = Intel8080State.T1
        yield Intel8080TimingEvent(
            cycle, state, current_address, status=status, sync=True, ready=True
        )

        yield Intel8080TimingEvent(
            cycle, Intel8080State.T2, current_address, status=status, ready=True
        )

        # READY is sampled in T2; a low sample inserts one or more TW states.
        sampled_ready = next(ready_values) if ready_values is not None else ready
        while not sampled_ready:
            yield Intel8080TimingEvent(
                cycle, Intel8080State.WAIT, current_address, status=status, wait=True, ready=False
            )
            sampled_ready = next(ready_values) if ready_values is not None else ready

        dbin = cycle in {
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.INPUT,
            Intel8080MachineCycle.INTERRUPT,
            Intel8080MachineCycle.HALT,
        }
        write = cycle in {
            Intel8080MachineCycle.MEMORY_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.OUTPUT,
        }
        yield Intel8080TimingEvent(
            cycle,
            Intel8080State.T3,
            current_address,
            status=status,
            dbin=dbin,
            write=write,
            ready=True,
        )

        if state_count >= 4:
            yield Intel8080TimingEvent(
                cycle, Intel8080State.T4, current_address, status=status, ready=True
            )
        if state_count >= 5:
            yield Intel8080TimingEvent(
                cycle, Intel8080State.T5, current_address, status=status, ready=True
            )

        current_address = (current_address + 1) & 0xFFFF
