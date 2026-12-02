# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def make_cpu(program, *, pc=0, sp=0x9000):
    bus = MCS80Bus()
    for offset, value in enumerate(program):
        bus.program[(pc + offset) & 0xFFFF] = value
    cpu = Intel8080(bus)
    cpu.pc = pc
    cpu.sp = sp
    return cpu, bus


def drain(session, *, ready=True):
    events = []
    while not session.complete:
        events.append(session.step(ready=ready))
    return events


def test_ready_wait_halt_sequence_has_no_wait_after_ready_returns():
    cpu, bus = make_cpu((0x76,))
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    bus.ready = False
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.WAIT
    bus.ready = True
    events = drain(session)
    assert events[0].state == Intel8080State.WAIT
    assert events[1].state == Intel8080State.T3
    assert cpu.halted


def test_hold_during_memory_read_with_ready_waits_then_acknowledges_at_read_t3():
    cpu, bus = make_cpu((0x3E, 0xA5))
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.T3
    bus.hold = True
    bus.ready = False
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.WAIT
    bus.ready = True
    assert session.step().state == Intel8080State.WAIT
    t3 = session.step()
    assert t3.state == Intel8080State.T3
    assert t3.dbin
    t4 = session.step()
    assert t4.state == Intel8080State.T4
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert cpu.hlda
    bus.hold = False
    release = session.step()
    assert release.operation == "hlda_release"
    assert not cpu.hlda
    events = drain(session)
    assert cpu.accumulator == 0xA5
    assert not any(
        event.operation == "read" and event.state == Intel8080State.T3 for event in events
    )


def test_hold_on_output_does_not_duplicate_completed_output_transaction():
    cpu, bus = make_cpu((0xD3, 0x20))
    cpu.accumulator = 0x5A
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        event = session.step()
        events.append(event)
        if event.cycle == Intel8080MachineCycle.OUTPUT and event.state == Intel8080State.T1:
            bus.hold = True
        if event.cycle == Intel8080MachineCycle.HOLD:
            bus.hold = False
    writes = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.OUTPUT and event.state == Intel8080State.T3
    ]
    assert len(writes) == 1
    hold = next(event for event in events if event.cycle == Intel8080MachineCycle.HOLD)
    assert hold.hlda and hold.bus_floating
    bus.hold = False
    while not session.complete:
        events.append(session.step())
    assert bus.ports[0x20] == 0x5A
    assert sum(event.operation == "hlda_release" for event in events) == 1


def test_reset_has_priority_over_hold_and_pending_interrupt_at_next_state_boundary():
    cpu, bus = make_cpu((0x3E, 0xA5), pc=0x100)
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCF)
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    bus.hold = True
    bus.reset = True
    events = drain(session)
    assert [event.cycle for event in events] == [Intel8080MachineCycle.RESET] * 3
    assert cpu.pc == 0
    assert not cpu.hlda
    assert not cpu.halted
    assert not cpu.interrupt_enabled
    assert not cpu.interrupt_pending
    assert cpu.accumulator == 0


def test_hold_release_then_interrupt_is_accepted_without_replaying_fetch():
    cpu, bus = make_cpu((0x3E, 0xA5), pc=0x100, sp=0x9000)
    cpu.interrupt_enabled = True
    bus.hold = True
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    t3 = session.step()
    assert t3.state == Intel8080State.T3
    assert session.step().cycle == Intel8080MachineCycle.HOLD
    cpu.request_interrupt(0xCF)
    bus.hold = False
    assert session.step().operation == "hlda_release"
    drain(session)
    assert cpu.accumulator == 0xA5
    assert cpu.pc == 0x102
    interrupt = cpu.begin_timed_instruction()
    events = drain(interrupt)
    assert events[0].cycle == Intel8080MachineCycle.INTERRUPT
    assert cpu.pc == 0x0008
    assert not cpu.interrupt_pending


def test_hold_on_halt_releases_bus_without_leaving_halt_state():
    cpu, bus = make_cpu((0x76,))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    events = []
    while True:
        event = session.step()
        events.append(event)
        if event.cycle == Intel8080MachineCycle.HOLD:
            break
    assert not cpu.halted
    assert cpu.hlda
    bus.hold = False
    release = session.step()
    assert release.operation == "hlda_release"
    assert not cpu.hlda
    while not session.complete:
        session.step()
    assert cpu.halted
    assert cpu.pc == 1


def test_control_trace_never_asserts_dbin_and_write_and_wait_simultaneously():
    for opcode, operand in ((0x3E, 0xA5), (0xD3, 0x20), (0xC3, 0x34), (0xC5, None)):
        cpu, bus = make_cpu((opcode, operand or 0x00, 0x12))
        if opcode == 0xC5:
            cpu.b, cpu.c = 0x12, 0x34
        session = cpu.begin_timed_instruction()
        events = []
        while not session.complete:
            event = session.step(ready=False if session.index == 1 else True)
            events.append(event)
        for event in events:
            assert not (event.dbin and event.write), event
            assert not (event.wait and (event.dbin or event.write)), event
            if event.hlda:
                assert event.bus_floating
