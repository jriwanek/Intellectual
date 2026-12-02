# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State, instruction_timing
from emulator.devices.mcs80 import MCS80Bus


def _session(opcode: int, *, taken: bool = True):
    bus = MCS80Bus()
    for address in range(0x10000):
        bus.program[address] = (address * 37 + 0x53) & 0xFF
    bus.program[0x0000] = opcode & 0xFF
    bus.program[0x0001] = 0x34
    bus.program[0x0002] = 0x12
    bus.program[0x1234] = 0x56
    bus.program[0x1235] = 0x78
    cpu = Intel8080(bus=bus)
    cpu.sp = 0x8000
    # Conditional instructions are exercised in both directions by selecting
    # the zero flag; the default below makes Z/C/S/P conditions deterministic.
    cpu.zero = 0 if taken else 1
    cpu.carry = 0 if taken else 1
    cpu.sign = 0 if taken else 1
    cpu.parity = 0 if taken else 1
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return cpu, session, events


def test_all_256_opcodes_match_documented_tstate_count():
    for opcode in range(256):
        cpu, session, events = _session(opcode)
        timing = instruction_timing(opcode, taken=getattr(session, "_taken", None))
        assert len(events) == timing.states, f"opcode {opcode:02X}"
        assert events[0].state == Intel8080State.T1, f"opcode {opcode:02X}"
        assert events[0].sync is True, f"opcode {opcode:02X}"


def test_native_t3_controls_match_machine_cycle_class():
    for opcode in range(256):
        _, session, events = _session(opcode)
        for event in events:
            if event.state != Intel8080State.T3:
                continue
            if event.cycle in (
                Intel8080MachineCycle.FETCH,
                Intel8080MachineCycle.MEMORY_READ,
                Intel8080MachineCycle.STACK_READ,
                Intel8080MachineCycle.INPUT,
                Intel8080MachineCycle.INTERRUPT,
            ):
                assert event.dbin is True, f"opcode {opcode:02X}: {event.cycle}"
                assert event.write is False, f"opcode {opcode:02X}: {event.cycle}"
            elif event.cycle in (
                Intel8080MachineCycle.MEMORY_WRITE,
                Intel8080MachineCycle.STACK_WRITE,
                Intel8080MachineCycle.OUTPUT,
            ):
                assert event.write is True, f"opcode {opcode:02X}: {event.cycle}"
                assert event.dbin is False, f"opcode {opcode:02X}: {event.cycle}"


def test_hlt_trace_contains_fetch_and_halt_machine_cycles():
    _, _, events = _session(0x76)
    assert [event.cycle for event in events[:4]] == [
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
    ]
    assert [event.cycle for event in events[4:]] == [
        Intel8080MachineCycle.HALT,
        Intel8080MachineCycle.HALT,
        Intel8080MachineCycle.HALT,
    ]
