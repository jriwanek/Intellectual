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


def test_hold_on_fetch_keeps_internal_t4_before_hold_state():
    cpu, bus = make_cpu((0x00,))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.T3
    assert cpu.hlda
    assert not session.complete
    t4 = session.step()
    assert t4.state == Intel8080State.T4
    assert not session.complete
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert cpu.hlda


def test_hold_on_final_stack_write_does_not_replay_stack_write():
    cpu, bus = make_cpu((0xC5,))
    cpu.b, cpu.c = 0x12, 0x34
    session = cpu.begin_timed_instruction()
    for _ in range(8):
        session.step()
    bus.hold = True
    assert session.step().state == Intel8080State.T2
    write = session.step()
    assert write.cycle == Intel8080MachineCycle.STACK_WRITE
    assert write.state == Intel8080State.T3
    assert cpu.hlda
    t4 = session.step()
    assert t4.state == Intel8080State.T4
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert bus.program[0x7FFF] == 0x12
    assert bus.program[0x7FFE] == 0x34


def test_hold_release_after_internal_completion_resumes_at_next_machine_cycle():
    cpu, bus = make_cpu((0x00,))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    while session.step().state != Intel8080State.HOLD:
        pass
    bus.hold = False
    event = session.step()
    assert event.state == Intel8080State.HOLD
    assert session.complete
    assert not cpu.hlda
    assert cpu.pc == 0x1001
