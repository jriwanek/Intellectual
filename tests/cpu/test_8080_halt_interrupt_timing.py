# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def make_cpu(program=(), *, pc=0, sp=0x8000):
    bus = MCS80Bus()
    for offset, value in enumerate(program):
        bus.write_program(pc + offset, value)
    cpu = Intel8080(bus)
    cpu.pc = pc
    cpu.sp = sp
    return cpu, bus


def drain(session, *, ready=True):
    events = []
    while not session.complete:
        events.append(session.step(ready=ready))
    return events


def test_hlt_native_timing_enters_halt_state():
    cpu, _ = make_cpu((0x76,))
    session = cpu.begin_timed_instruction()
    events = drain(session)
    assert len(events) == 7
    assert [event.cycle for event in events[-3:]] == [Intel8080MachineCycle.HALT] * 3
    assert events[-1].state == Intel8080State.T3
    assert cpu.halted
    assert cpu.pc == 1


def test_hlt_wait_state_is_inserted_before_halt_cycle():
    cpu, bus = make_cpu((0x76,))
    bus.ready = False
    session = cpu.begin_timed_instruction()
    first = session.step()
    assert first.state == Intel8080State.T1
    second = session.step()
    assert second.state == Intel8080State.T2
    wait = session.step()
    assert wait.state == Intel8080State.WAIT
    bus.ready = True
    events = [second, wait]
    while not session.complete:
        events.append(session.step())
    assert any(event.state == Intel8080State.WAIT for event in events)
    assert cpu.halted


def test_halted_cpu_accepts_native_restart_interrupt_acknowledge():
    cpu, bus = make_cpu((0x76,), pc=0x0100, sp=0x9000)
    cpu.step()
    assert cpu.halted
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCF)  # RST 1
    session = cpu.begin_timed_instruction()
    events = drain(session)
    assert events[0].cycle == Intel8080MachineCycle.INTERRUPT
    assert events[0].status == 0x23
    assert events[2].operation == "interrupt"
    assert cpu.pc == 0x0008
    assert cpu.sp == 0x8FFE
    assert bus.read_program(0x8FFE) == 0x01
    assert bus.read_program(0x8FFF) == 0x01
    assert not cpu.halted
    assert not cpu.interrupt_enabled


def test_native_interrupt_call_saves_interrupted_pc_and_uses_supplied_target():
    cpu, bus = make_cpu((0x34, 0x12), pc=0x0200, sp=0x9000)
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCD)
    session = cpu.begin_timed_instruction()
    events = drain(session)
    assert events[0].cycle == Intel8080MachineCycle.INTERRUPT
    assert events[2].data == 0xCD
    assert cpu.pc == 0x1234
    assert cpu.sp == 0x8FFE
    assert bus.read_program(0x8FFE) == 0x00
    assert bus.read_program(0x8FFF) == 0x02
    assert not cpu.interrupt_pending
    assert not cpu.interrupt_enabled
