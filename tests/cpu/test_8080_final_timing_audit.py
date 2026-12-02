# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.cpu import Intel8080TimingEvent
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State, decode_status
from emulator.devices.mcs80 import MCS80Bus


def make_cpu(program=(), *, pc=0x1000, sp=0x8000):
    bus = MCS80Bus()
    for offset, value in enumerate(program):
        bus.program[(pc + offset) & 0xFFFF] = value
    cpu = Intel8080(bus)
    cpu.pc = pc
    cpu.sp = sp
    return cpu, bus


def drain(session):
    events = []
    while not session.complete:
        events.append(session.step())
    return events


def test_external_reset_preserves_working_registers_flags_and_stack_pointer():
    cpu, bus = make_cpu((0x00,))
    cpu.a = 0xA1
    cpu.b, cpu.c = 0xB2, 0xC3
    cpu.d, cpu.e = 0xD4, 0xE5
    cpu.h, cpu.l = 0xF6, 0x17
    cpu.sp = 0x9ABC
    cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry = 1, 0, 1, 0, 1
    cpu.halted = True
    cpu.interrupt_enabled = True
    cpu.interrupt_enable_pending = True
    cpu.request_interrupt(0xCF)
    cpu.hlda = True
    bus.reset = True

    session = cpu.begin_timed_instruction()
    events = drain(session)

    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
    ]
    assert cpu.pc == 0
    assert cpu.sp == 0x9ABC
    assert (cpu.a, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l) == (
        0xA1,
        0xB2,
        0xC3,
        0xD4,
        0xE5,
        0xF6,
        0x17,
    )
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (1, 0, 1, 0, 1)
    assert not cpu.halted
    assert not cpu.interrupt_enabled
    assert not cpu.interrupt_enable_pending
    assert not cpu.interrupt_pending
    assert cpu.interrupt_opcode is None
    assert not cpu.hlda


def test_holda_trace_is_bus_floating_and_release_is_non_bus_transaction():
    cpu, bus = make_cpu((0x3E, 0x5A))
    bus.hold = True
    session = cpu.begin_timed_instruction()
    events = []
    while not cpu.hlda:
        events.append(session.step())
    hold = session.step()
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert hold.hlda and hold.bus_floating
    bus.hold = False
    release = session.step()
    assert release.operation == "hlda_release"
    assert not release.hlda and not release.bus_floating
    assert release.address is None and release.data is None
    events.extend((hold, release))
    events.extend(drain(session))
    assert cpu.a == 0x5A
    assert not any(
        event.operation in ("read", "write") and event.cycle == Intel8080MachineCycle.HOLD
        for event in events
    )


def test_all_status_control_events_obey_signal_invariants():
    opcodes = (0x00, 0x3E, 0x36, 0xC3, 0xCD, 0xC1, 0xD3, 0xDB, 0x76)
    for opcode in opcodes:
        operand = (0x34, 0x12) if opcode in (0xC3, 0xCD) else (0x20,)
        cpu, bus = make_cpu((opcode, *operand))
        cpu.sp = 0x9000
        session = cpu.begin_timed_instruction()
        events = drain(session)
        for event in events:
            assert isinstance(event, Intel8080TimingEvent)
            assert not (event.dbin and event.write)
            assert not (event.wait and (event.dbin or event.write))
            if event.hlda:
                assert event.bus_floating
            if event.state == Intel8080State.T1 and event.cycle != Intel8080MachineCycle.RESET:
                assert event.sync
            decode_status(event.status)
