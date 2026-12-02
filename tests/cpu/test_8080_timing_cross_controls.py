# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later


from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def make_cpu(program=(), *, pc=0x1000, sp=0x8000):
    bus = MCS80Bus()
    for offset, value in enumerate(program):
        bus.program[(pc + offset) & 0xFFFF] = value
    cpu = Intel8080(bus)
    cpu.pc = pc
    cpu.sp = sp
    return cpu, bus


def test_ready_wait_then_hold_on_memory_read():
    cpu, bus = make_cpu((0x3E, 0xA5))
    bus.ready = False
    bus.hold = True
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.WAIT
    assert not cpu.hlda
    bus.ready = True
    assert session.step().state == Intel8080State.WAIT
    event = session.step()
    assert event.state == Intel8080State.T3
    assert cpu.hlda
    assert event.dbin
    assert bus.program[0x1001] == 0xA5
    assert session.step().cycle == Intel8080MachineCycle.HOLD
    bus.hold = False
    while not session.complete:
        session.step()
    assert cpu.a == 0xA5
    assert cpu.pc == 0x1002


def test_ready_wait_then_hold_on_memory_write():
    cpu, bus = make_cpu((0x36, 0xA5))
    cpu.h, cpu.l = 0x20, 0x00
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    bus.ready = False
    bus.hold = True
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.WAIT
    assert not cpu.hlda
    bus.ready = True
    assert session.step().state == Intel8080State.WAIT
    event = session.step()
    assert event.state == Intel8080State.T3
    assert event.write
    assert cpu.hlda
    assert bus.program[0x2000] == 0xA5
    assert session.step().cycle == Intel8080MachineCycle.HOLD
    bus.hold = False
    while not session.complete:
        session.step()
    assert cpu.pc == 0x1002


def test_hold_and_interrupt_during_active_instruction_defer_interrupt():
    cpu, bus = make_cpu((0x00,))
    cpu.interrupt_enabled = True
    bus.hold = True
    session = cpu.begin_timed_instruction()
    cpu.request_interrupt(0xCF)
    while not cpu.hlda:
        session.step()
    assert cpu.interrupt_pending
    bus.hold = False
    while not session.complete:
        session.step()
    assert cpu.pc == 0x1001
    assert cpu.interrupt_pending
    next_session = cpu.begin_timed_instruction()
    assert next_session.interrupt
    while not next_session.complete:
        next_session.step()
    assert cpu.pc == 0x0008
    assert not cpu.interrupt_pending
    assert not cpu.interrupt_enabled


def test_reset_has_priority_over_hold_and_interrupt_mid_instruction():
    cpu, bus = make_cpu((0x3E, 0xA5))
    cpu.interrupt_enabled = True
    bus.hold = True
    session = cpu.begin_timed_instruction()
    session.step()
    cpu.request_interrupt(0xCF)
    bus.reset = True
    events = [session.step(), session.step(), session.step()]
    assert [event.cycle for event in events] == [Intel8080MachineCycle.RESET] * 3
    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
    ]
    assert session.complete
    assert cpu.pc == 0
    assert cpu.a == 0
    assert not cpu.hlda
    assert not cpu.halted
    assert not cpu.interrupt_enabled
    assert not cpu.interrupt_pending
    assert cpu.interrupt_opcode is None


def test_reset_while_halted_and_hold_requested_leaves_cpu_ready_for_fetch():
    cpu, bus = make_cpu((0x76,))
    session = cpu.begin_timed_instruction()
    while not session.complete:
        session.step()
    assert cpu.halted
    bus.hold = True
    bus.reset = True
    reset_session = cpu.begin_timed_instruction()
    while not reset_session.complete:
        reset_session.step()
    assert cpu.pc == 0
    assert not cpu.halted
    assert not cpu.hlda
    bus.reset = False
    bus.hold = False
    bus.program[0] = 0x00
    fetch = cpu.begin_timed_instruction()
    while not fetch.complete:
        fetch.step()
    assert cpu.pc == 1


def test_halt_hold_release_preserves_halt_and_reset_can_then_exit_halt():
    cpu, bus = make_cpu((0x76,))
    session = cpu.begin_timed_instruction()
    for _ in range(4):
        session.step()
    bus.hold = True
    while not cpu.hlda:
        session.step()
    assert cpu.halted
    bus.hold = False
    assert session.step().operation == "hlda_release"
    assert session.complete
    assert cpu.halted
    bus.reset = True
    reset_session = cpu.begin_timed_instruction()
    while not reset_session.complete:
        reset_session.step()
    assert not cpu.halted
    assert cpu.pc == 0


def test_hold_does_not_duplicate_a_t3_bus_transaction():
    cpu, bus = make_cpu((0xD3, 0x20))
    cpu.a = 0xA6
    transactions = []
    bus.subscribe_transactions(transactions.append)
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    bus.hold = True
    while not cpu.hlda:
        session.step()
    output_writes = [
        item
        for item in transactions
        if getattr(item, "operation", None) == "write" and getattr(item, "port", None) == 0x20
    ]
    assert len(output_writes) == 1
    bus.hold = False
    while not session.complete:
        session.step()
    output_writes = [
        item
        for item in transactions
        if getattr(item, "operation", None) == "write" and getattr(item, "port", None) == 0x20
    ]
    assert len(output_writes) == 1
