# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def make_cpu(program=(), *, pc=0x1000, sp=0x8000):
    bus = MCS80Bus()
    for offset, value in enumerate(program):
        bus.write_program(pc + offset, value)
    cpu = Intel8080(bus)
    cpu.pc = pc
    cpu.sp = sp
    return cpu, bus


def test_hold_during_fetch_asserts_hlda_at_t3_and_enters_hold_after_fetch_t4():
    cpu, bus = make_cpu((0x00,))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    events = [session.step() for _ in range(5)]
    assert [event.state for event in events[:4]] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
        Intel8080State.T4,
    ]
    assert cpu.hlda
    assert events[4].cycle == Intel8080MachineCycle.HOLD
    assert events[4].operation == "hlda"
    assert not session.complete


def test_hold_during_memory_read_pauses_after_read_cycle():
    cpu, bus = make_cpu((0x3E, 0xA5))
    session = cpu.begin_timed_instruction()
    for _ in range(4):
        session.step()
    bus.hold = True
    events = [session.step() for _ in range(4)]
    assert [event.state for event in events] == [
        Intel8080State.T2,
        Intel8080State.T3,
        Intel8080State.T4,
        Intel8080State.HOLD,
    ]
    assert cpu.hlda
    bus.hold = False
    session.step()
    assert session.complete
    assert not cpu.hlda
    assert cpu.a == 0xA5


def test_hold_during_memory_write_is_acknowledged_after_t3():
    cpu, bus = make_cpu((0x36, 0xA5))
    cpu.h, cpu.l = 0x20, 0x00
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    bus.hold = True
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    write = session.step()
    assert write.cycle == Intel8080MachineCycle.MEMORY_WRITE
    assert write.state == Intel8080State.T3
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert hold.state == Intel8080State.HOLD
    assert cpu.hlda
    assert bus.program[0x2000] == 0xA5


def test_hlda_persists_until_hold_is_released_then_instruction_resumes():
    cpu, bus = make_cpu((0x3E, 0xA5))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    while not cpu.hlda:
        session.step()
    assert not session.complete
    assert session.step().state == Intel8080State.HOLD
    bus.hold = False
    release = session.step()
    assert release.operation == "hlda_release"
    assert release.state == Intel8080State.HOLD
    assert session.step().state == Intel8080State.T1
    while not session.complete:
        session.step()
    assert not cpu.hlda
    assert cpu.a == 0xA5
    assert cpu.pc == 0x1002


def test_hold_is_not_acknowledged_while_ready_is_low_but_is_latched_after_wait():
    cpu, bus = make_cpu((0x00,))
    bus.ready = False
    bus.hold = True
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    wait = session.step()
    assert wait.state == Intel8080State.WAIT
    assert not cpu.hlda
    bus.ready = True
    assert session.step().state == Intel8080State.WAIT
    assert session.step().state == Intel8080State.T3
    assert cpu.hlda
    assert session.step().state == Intel8080State.T4
    assert session.step().cycle == Intel8080MachineCycle.HOLD


def test_hold_during_halt_releases_the_bus_without_losing_halt_state():
    cpu, bus = make_cpu((0x76,))
    session = cpu.begin_timed_instruction()
    for _ in range(4):
        session.step()
    bus.hold = True
    assert session.step().cycle == Intel8080MachineCycle.HALT
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.T3
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert cpu.hlda
    assert cpu.halted
    bus.hold = False
    session.step()
    assert session.complete
    assert cpu.halted


def test_hold_during_input_is_acknowledged_after_t3_before_instruction_commit():
    cpu, bus = make_cpu((0xDB, 0x20))
    bus.ports[0x20] = 0x5A
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    bus.hold = True
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    event = session.step()
    assert event.cycle == Intel8080MachineCycle.INPUT
    assert event.state == Intel8080State.T3
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert cpu.hlda
    assert cpu.a == 0x5A
    bus.hold = False
    while not session.complete:
        session.step()
    assert cpu.a == 0x5A


def test_hold_during_output_is_acknowledged_after_t3():
    cpu, bus = make_cpu((0xD3, 0x20))
    cpu.a = 0xA6
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    bus.hold = True
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    event = session.step()
    assert event.cycle == Intel8080MachineCycle.OUTPUT
    assert event.state == Intel8080State.T3
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert cpu.hlda
    assert bus.ports[0x20] == 0xA6
