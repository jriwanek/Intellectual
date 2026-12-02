# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.mcs80_cycle import MCS80MachineCycleKind, MCS80TimingState, timing_event
from emulator.cpu.intel8080.timing import (
    Intel8080MachineCycle,
    Intel8080State,
    Intel8080TimingEvent,
)
from emulator.cpu.intel8080.timing import (
    to_mcs80_timing_event as to_8080_event,
)
from emulator.cpu.intel8085.timing import (
    Intel8085MachineCycle,
    Intel8085State,
    Intel8085TimingEvent,
)
from emulator.cpu.intel8085.timing import (
    to_mcs80_timing_event as to_8085_event,
)


def test_common_timing_event_projects_8080_bus_semantics():
    event = Intel8080TimingEvent(
        Intel8080MachineCycle.MEMORY_READ,
        Intel8080State.T3,
        address=0x1234,
        data=0xA5,
        dbin=True,
        ready=True,
    )
    common = to_8080_event(event)
    assert common.cycle is MCS80MachineCycleKind.MEMORY_READ
    assert common.state is MCS80TimingState.T3
    assert common.address == 0x1234
    assert common.data == 0xA5
    assert common.read is True
    assert common.write is False


def test_common_timing_event_projects_8085_bus_semantics():
    event = Intel8085TimingEvent(
        Intel8085MachineCycle.MEMORY_WRITE,
        Intel8085State.T3,
        address=0x4321,
        data=0x5A,
        wr=True,
        ready=True,
    )
    common = to_8085_event(event)
    assert common.cycle is MCS80MachineCycleKind.MEMORY_WRITE
    assert common.state is MCS80TimingState.T3
    assert common.address == 0x4321
    assert common.data == 0x5A
    assert common.read is False
    assert common.write is True


def test_common_interrupt_projection_is_shared():
    event = Intel8080TimingEvent(
        Intel8080MachineCycle.INTERRUPT,
        Intel8080State.T1,
        address=0x1000,
    )
    common = to_8080_event(event)
    assert common.cycle is MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE
    assert common.interrupt_acknowledge is True


def test_common_timing_event_rejects_invalid_direction():
    try:
        timing_event(MCS80MachineCycleKind.MEMORY_READ, MCS80TimingState.T3, write=True)
    except ValueError:
        pass
    else:
        raise AssertionError("read cycle accepted an invalid write projection")
