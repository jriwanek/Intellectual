# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.mcs80_cycle import MCS80TimingTrace
from emulator.bus.memory import MemoryBus
from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8085 import Intel8085
from emulator.devices.mcs80 import MCS80Bus
from emulator.devices.ram import RAM


def make_bus(program):
    memory = MemoryBus(0x10000)
    io = IOBus()
    ram = RAM(0x10000)
    memory.map(0, 0xFFFF, ram)
    for address, value in enumerate(program):
        ram.write(address, value)
    return MCS80Bus(memory=memory, io=io)


def test_8080_timed_step_attaches_common_trace_without_replacing_native_events():
    cpu = Intel8080(bus=make_bus([0x00]))
    trace = MCS80TimingTrace()
    result, native = cpu.timed_step(trace=trace)
    assert result == 1
    assert native
    assert len(trace) == len(native)
    assert trace.events[0].cycle.name == "FETCH"
    assert trace.events[0].state.name == "T1"
    assert native[0].status == 0xA2


def test_8085_timed_session_attaches_projected_events_incrementally():
    cpu = Intel8085(bus=make_bus([0x00]))
    trace = MCS80TimingTrace()
    session = cpu.begin_timed_instruction(trace=trace)
    first = session.step()
    assert len(trace) == 1
    assert trace.events[0].cycle.name == "FETCH"
    assert trace.events[0].state.name == "T1"
    assert first.ale is True
    while not session.complete:
        session.step()
    assert len(trace) > 1


def test_8085_interrupt_and_reset_sessions_accept_trace():
    cpu = Intel8085(bus=make_bus([0x00] * 0x100))
    cpu.sp = 0x0100
    cpu.interrupt_enabled = True
    cpu.request_intr(0xFF)
    trace = MCS80TimingTrace()
    session = cpu.begin_timed_instruction(trace=trace)
    while not session.complete:
        session.step()
    assert trace.events[0].cycle.name == "INTERRUPT_ACKNOWLEDGE"
    cpu.assert_reset()
    reset_trace = MCS80TimingTrace()
    reset = cpu.begin_timed_instruction(trace=reset_trace)
    while not reset.complete:
        reset.step()
    assert len(reset_trace) == 3
    assert all(event.cycle.name == "RESET" for event in reset_trace)


def test_8080_trace_is_bounded():
    cpu = Intel8080(bus=make_bus([0x00]))
    trace = MCS80TimingTrace(max_events=2)
    cpu.timed_step(trace=trace)
    assert len(trace) == 2
    assert trace.truncated


def test_trace_none_preserves_existing_apis():
    cpu80 = Intel8080(bus=make_bus([0x00]))
    result80, events80 = cpu80.timed_step()
    assert result80 == 1
    assert events80
    cpu85 = Intel8085(bus=make_bus([0x00]))
    session85 = cpu85.begin_timed_instruction()
    events85 = []
    while not session85.complete:
        events85.append(session85.step())
    assert events85
