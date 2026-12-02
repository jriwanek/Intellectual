# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.timing import (
    Intel8080MachineCycle,
    Intel8080State,
    instruction_timing,
    status_word,
)
from emulator.devices.mcs80 import MCS80Bus


def _run(opcode: int, *, taken: bool | None = None):
    bus = MCS80Bus()
    bus.program[0x0000] = opcode & 0xFF
    bus.program[0x0001] = 0x34
    bus.program[0x0002] = 0x12
    bus.program[0x1234] = 0x56
    bus.program[0x1235] = 0x78
    cpu = Intel8080(bus)
    cpu.sp = 0x8000

    if taken is not None:
        # Set every flag to the requested polarity.  Conditional opcodes
        # select exactly one of these bits, so this makes the requested
        # direction deterministic for every condition encoding.
        value = 0 if taken else 1
        cpu.sign = value
        cpu.zero = value
        cpu.parity = value
        cpu.carry = value

    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return cpu, session, events


def _machine_cycle_starts(events):
    starts = []
    previous = None
    for event in events:
        if event.state != Intel8080State.T1:
            previous = event
            continue
        # DAD's six-state internal execution phase ends with a T1 clock
        # without starting a third machine cycle.
        if (
            event.cycle == Intel8080MachineCycle.INTERNAL
            and previous is not None
            and previous.cycle == Intel8080MachineCycle.INTERNAL
            and previous.state == Intel8080State.T5
        ):
            previous = event
            continue
        starts.append(event.cycle)
        previous = event
    return starts


def test_all_opcodes_match_documented_machine_cycle_sequence():
    for opcode in range(256):
        _, session, events = _run(opcode)
        expected = list(
            instruction_timing(opcode, taken=getattr(session, "_taken", None)).machine_cycles
        )
        if opcode == 0x76:
            expected = [Intel8080MachineCycle.FETCH, Intel8080MachineCycle.HALT]
        assert _machine_cycle_starts(events) == expected, f"opcode {opcode:02X}"


def test_all_machine_cycle_t1_status_words_match_cycle_class():
    for opcode in range(256):
        _, _, events = _run(opcode)
        for event in events:
            if event.state != Intel8080State.T1 or event.cycle == Intel8080MachineCycle.INTERNAL:
                continue
            assert event.sync is True, f"opcode {opcode:02X}: {event.cycle} missing SYNC"
            assert event.status == status_word(event.cycle), f"opcode {opcode:02X}: {event.cycle}"


def test_conditional_call_and_return_cycle_sequences_match_both_paths():
    for opcode in range(256):
        if (opcode & 0xC7) not in (0xC0, 0xC4):
            continue
        for taken in (False, True):
            _, session, events = _run(opcode, taken=taken)
            expected = list(
                instruction_timing(opcode, taken=getattr(session, "_taken", None)).machine_cycles
            )
            assert _machine_cycle_starts(events) == expected, f"opcode {opcode:02X}, taken={taken}"
