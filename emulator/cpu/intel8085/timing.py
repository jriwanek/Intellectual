# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import cast

from emulator.bus.mcs80_cycle import (
    MCS80MachineCycleKind,
    MCS80TimingEvent,
    MCS80TimingState,
    machine_cycle_descriptor,
    timing_event,
)
from emulator.cpu.intel8080.timing import (
    Intel8080MachineCycle,
    Intel8080State,
    Intel8080TimingEvent,
)


class Intel8085State(str, Enum):
    T1 = "T1"
    T2 = "T2"
    WAIT = "TW"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    T6 = "T6"
    HOLD = "TWH"


class Intel8085MachineCycle(str, Enum):
    FETCH = "FETCH"
    MEMORY_READ = "MEMORY_READ"
    MEMORY_WRITE = "MEMORY_WRITE"
    STACK_READ = "STACK_READ"
    STACK_WRITE = "STACK_WRITE"
    INPUT = "INPUT"
    OUTPUT = "OUTPUT"
    INTERRUPT_ACKNOWLEDGE = "INTERRUPT_ACKNOWLEDGE"
    HALT = "HALT"
    HOLD = "HOLD"
    RESET = "RESET"
    INTERNAL = "INTERNAL"


@dataclass(frozen=True, slots=True)
class Intel8085TimingEvent:
    cycle: Intel8085MachineCycle
    state: Intel8085State
    address: int | None = None
    data: int | None = None
    io_m: int = 0
    s1: int = 0
    s0: int = 0
    ale: bool = False
    rd: bool = False
    wr: bool = False
    inta: bool = False
    wait: bool = False
    ready: bool = True
    hlda: bool = False
    bus_floating: bool = False
    operation: str | None = None
    address_bus: int | None = None
    ad_bus: int | None = None
    ad_is_address: bool = False
    ad_is_data: bool = False

    @property
    def status(self) -> int:
        """Return the 8085 S1/S0/IO/M status encoding."""
        return (self.io_m << 2) | (self.s1 << 1) | self.s0


def to_mcs80_cycle(cycle: Intel8085MachineCycle) -> MCS80MachineCycleKind:
    """Map an 8085 machine-cycle name to its common MCS-80 semantic class."""
    if cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE:
        return MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE
    return MCS80MachineCycleKind(cycle.value)


def to_mcs80_state(state: Intel8085State) -> MCS80TimingState:
    """Map an 8085 T-state to its common MCS-80 semantic class."""
    return MCS80TimingState(state.value)


def cycle_descriptor(cycle: Intel8085MachineCycle):
    """Return common semantic metadata while retaining the 8085 cycle type."""
    return machine_cycle_descriptor(to_mcs80_cycle(cycle))


def to_mcs80_timing_event(event: "Intel8085TimingEvent") -> MCS80TimingEvent:
    """Project an 8085 timing event onto the common MCS-80 semantic layer."""
    return timing_event(
        to_mcs80_cycle(event.cycle),
        to_mcs80_state(event.state),
        address=event.address,
        data=event.data,
        read=event.rd,
        write=event.wr,
        wait=event.wait,
        ready=event.ready,
        hold=event.hlda,
        bus_floating=event.bus_floating,
    )


# 8085 status outputs: IO/M, S1, S0.
_STATUS = {
    Intel8085MachineCycle.FETCH: (0, 1, 1),
    Intel8085MachineCycle.MEMORY_READ: (0, 1, 0),
    Intel8085MachineCycle.MEMORY_WRITE: (0, 0, 1),
    Intel8085MachineCycle.STACK_READ: (0, 1, 0),
    Intel8085MachineCycle.STACK_WRITE: (0, 0, 1),
    Intel8085MachineCycle.INPUT: (1, 1, 0),
    Intel8085MachineCycle.OUTPUT: (1, 0, 1),
    Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE: (1, 1, 1),
    Intel8085MachineCycle.HALT: (1, 0, 0),
    Intel8085MachineCycle.HOLD: (0, 0, 0),
    Intel8085MachineCycle.RESET: (0, 0, 0),
    Intel8085MachineCycle.INTERNAL: (0, 0, 0),
}


def translate_event(event: Intel8080TimingEvent) -> Intel8085TimingEvent:
    cycle_map = {
        Intel8080MachineCycle.FETCH: Intel8085MachineCycle.FETCH,
        Intel8080MachineCycle.MEMORY_READ: Intel8085MachineCycle.MEMORY_READ,
        Intel8080MachineCycle.MEMORY_WRITE: Intel8085MachineCycle.MEMORY_WRITE,
        Intel8080MachineCycle.STACK_READ: Intel8085MachineCycle.STACK_READ,
        Intel8080MachineCycle.STACK_WRITE: Intel8085MachineCycle.STACK_WRITE,
        Intel8080MachineCycle.INPUT: Intel8085MachineCycle.INPUT,
        Intel8080MachineCycle.OUTPUT: Intel8085MachineCycle.OUTPUT,
        Intel8080MachineCycle.INTERRUPT: Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE,
        Intel8080MachineCycle.HALT: Intel8085MachineCycle.HALT,
        Intel8080MachineCycle.HOLD: Intel8085MachineCycle.HOLD,
        Intel8080MachineCycle.RESET: Intel8085MachineCycle.RESET,
        Intel8080MachineCycle.INTERNAL: Intel8085MachineCycle.INTERNAL,
    }
    cycle = cycle_map[event.cycle]
    io_m, s1, s0 = _STATUS[cycle]
    state_map = {
        Intel8080State.T1: Intel8085State.T1,
        Intel8080State.T2: Intel8085State.T2,
        Intel8080State.WAIT: Intel8085State.WAIT,
        Intel8080State.T3: Intel8085State.T3,
        Intel8080State.T4: Intel8085State.T4,
        Intel8080State.T5: Intel8085State.T5,
        Intel8080State.HOLD: Intel8085State.HOLD,
    }
    state = state_map.get(event.state, event.state)
    # The synthetic HLDA release event uses the HOLD cycle identifier to
    # describe the transition, but the bus is no longer floating once HLDA
    # has been withdrawn.  Preserve that distinction for 8085 clients.
    if event.operation == "hlda_release":
        bus_floating = False
    else:
        bus_floating = event.bus_floating or cycle in (
            Intel8085MachineCycle.HALT,
            Intel8085MachineCycle.HOLD,
            Intel8085MachineCycle.RESET,
        )
    external_cycle = cycle in (
        Intel8085MachineCycle.FETCH,
        Intel8085MachineCycle.MEMORY_READ,
        Intel8085MachineCycle.MEMORY_WRITE,
        Intel8085MachineCycle.STACK_READ,
        Intel8085MachineCycle.STACK_WRITE,
        Intel8085MachineCycle.INPUT,
        Intel8085MachineCycle.OUTPUT,
        Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE,
    )
    ale = state == Intel8085State.T1 and external_cycle
    ad_is_address = ale
    ad_is_data = (
        state in (Intel8085State.T2, Intel8085State.T3)
        and external_cycle
        and event.data is not None
    )
    ad_bus = (
        (event.address & 0xFF if event.address is not None else None)
        if ad_is_address
        else (event.data & 0xFF if ad_is_data and event.data is not None else None)
    )
    read_cycle = cycle in (
        Intel8085MachineCycle.FETCH,
        Intel8085MachineCycle.MEMORY_READ,
        Intel8085MachineCycle.STACK_READ,
        Intel8085MachineCycle.INPUT,
    )
    write_cycle = cycle in (
        Intel8085MachineCycle.MEMORY_WRITE,
        Intel8085MachineCycle.STACK_WRITE,
        Intel8085MachineCycle.OUTPUT,
    )
    active_data_phase = state in (Intel8085State.T2, Intel8085State.T3)
    return Intel8085TimingEvent(
        cycle=cycle,
        state=cast(Intel8085State, state),
        address=event.address,
        data=event.data,
        io_m=io_m,
        s1=s1,
        s0=s0,
        ale=ale,
        rd=read_cycle and active_data_phase,
        wr=write_cycle and active_data_phase,
        inta=cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE,
        wait=event.wait,
        ready=event.ready,
        hlda=event.hlda,
        bus_floating=bus_floating,
        operation=event.operation,
        address_bus=event.address if external_cycle else None,
        ad_bus=ad_bus,
        ad_is_address=ad_is_address,
        ad_is_data=ad_is_data,
    )
