# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State, status_word
from emulator.devices.mcs80 import MCS80Bus


def _run(opcode, *, taken=True):
    bus = MCS80Bus()
    bus.program[0] = opcode & 0xFF
    bus.program[1] = 0x34
    bus.program[2] = 0x12
    cpu = Intel8080(bus)
    cpu.pc = 0
    cpu.sp = 0x8000
    cpu.h = 0x20
    cpu.l = 0x00
    if (opcode & 0xC7) in (0xC2, 0xC4, 0xC0):
        condition = (opcode >> 3) & 7
        if condition == 0:
            cpu.zero = int(not taken)
        elif condition == 1:
            cpu.zero = int(taken)
        elif condition == 2:
            cpu.carry = int(not taken)
        elif condition == 3:
            cpu.carry = int(taken)
        elif condition == 4:
            cpu.parity = int(not taken)
        elif condition == 5:
            cpu.parity = int(taken)
        elif condition == 6:
            cpu.sign = int(not taken)
        else:
            cpu.sign = int(taken)
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return events


def _expected(opcode, *, taken=True):
    """Independent 8080 reference timing table, based on Intel's instruction summary."""
    opcode &= 0xFF
    fetch = Intel8080MachineCycle.FETCH
    read = Intel8080MachineCycle.MEMORY_READ
    write = Intel8080MachineCycle.MEMORY_WRITE
    sread = Intel8080MachineCycle.STACK_READ
    swrite = Intel8080MachineCycle.STACK_WRITE

    if opcode == 0x76:
        return 7, (fetch, Intel8080MachineCycle.HALT)
    if opcode == 0x00 or opcode in (
        0x08,
        0x10,
        0x18,
        0x20,
        0x28,
        0x30,
        0x38,
    ):
        return 4, (fetch,)
    if opcode == 0xCB:
        return 10, (fetch, read, read)
    if opcode == 0xD9:
        return 10, (fetch, sread, sread)
    if opcode in (0xDD, 0xED, 0xFD):
        return 17, (fetch, read, read, swrite, swrite)
    if opcode in (0x01, 0x11, 0x21, 0x31):
        return 10, (fetch, read, read)
    if opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B):
        return 5, (fetch,)
    if opcode in (0x02, 0x12):
        return 7, (fetch, write)
    if opcode in (0x0A, 0x1A):
        return 7, (fetch, read)
    if opcode in (
        0x04,
        0x05,
        0x0C,
        0x0D,
        0x14,
        0x15,
        0x1C,
        0x1D,
        0x24,
        0x25,
        0x2C,
        0x2D,
        0x3C,
        0x3D,
    ):
        return 5, (fetch,)
    if opcode in (0x34, 0x35):
        return 10, (fetch, read, write)
    if opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
        return 4, (fetch,)
    if opcode in (0x09, 0x19, 0x29, 0x39):
        return 10, (fetch, Intel8080MachineCycle.INTERNAL)
    if opcode in (0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x3E):
        return 7, (fetch, read)
    if opcode == 0x36:
        return 10, (fetch, read, write)
    if opcode == 0x22:
        return 16, (fetch, read, read, write, write)
    if opcode == 0x2A:
        return 16, (fetch, read, read, read, read)
    if opcode == 0x32:
        return 13, (fetch, read, read, write)
    if opcode == 0x3A:
        return 13, (fetch, read, read, read)
    if 0x40 <= opcode <= 0x7F:
        if opcode == 0x76:
            raise AssertionError("HLT handled above")
        dst, src = (opcode >> 3) & 7, opcode & 7
        if dst == 6:
            return 7, (fetch, write)
        if src == 6:
            return 7, (fetch, read)
        return 5, (fetch,)
    if 0x80 <= opcode <= 0xBF:
        return (7, (fetch, read)) if opcode & 7 == 6 else (4, (fetch,))
    if opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
        return 7, (fetch, read)
    if opcode == 0xC3 or opcode & 0xC7 == 0xC2:
        return 10, (fetch, read, read)
    if opcode == 0xCD:
        return 17, (fetch, read, read, swrite, swrite)
    if opcode & 0xC7 == 0xC4:
        return (17, (fetch, read, read, swrite, swrite)) if taken else (11, (fetch, read, read))
    if opcode == 0xC9:
        return 10, (fetch, sread, sread)
    if opcode & 0xC7 == 0xC0:
        return (11, (fetch, sread, sread)) if taken else (5, (fetch,))
    if opcode & 0xC7 == 0xC7:
        return 11, (fetch, swrite, swrite)
    if opcode in (0xC5, 0xD5, 0xE5, 0xF5):
        return 11, (fetch, swrite, swrite)
    if opcode in (0xC1, 0xD1, 0xE1, 0xF1):
        return 10, (fetch, sread, sread)
    if opcode in (0xDB, 0xD3):
        cycle = Intel8080MachineCycle.INPUT if opcode == 0xDB else Intel8080MachineCycle.OUTPUT
        return 10, (fetch, read, cycle)
    if opcode == 0xE3:
        return 18, (fetch, sread, sread, swrite, swrite)
    if opcode in (0xE9, 0xF9):
        return 5, (fetch,)
    if opcode == 0xEB:
        return 4, (fetch,)
    if opcode in (0xF3, 0xFB):
        return 4, (fetch,)
    raise AssertionError(f"no independent timing entry for opcode {opcode:02X}")


def _starts(events):
    starts = []
    for event in events:
        if event.state == Intel8080State.T1:
            if (
                event.cycle == Intel8080MachineCycle.INTERNAL
                and starts
                and starts[-1] == Intel8080MachineCycle.INTERNAL
            ):
                continue
            starts.append(event.cycle)
    return tuple(starts)


def test_all_256_opcodes_match_independent_intel_timing_table():
    for opcode in range(256):
        expected_states, expected_cycles = _expected(opcode)
        events = _run(opcode)
        assert len(events) == expected_states, f"opcode {opcode:02X}: state count"
        assert _starts(events) == expected_cycles, f"opcode {opcode:02X}: machine cycles"


def test_conditional_call_and_return_match_both_8080_paths():
    for opcode in range(256):
        if opcode & 0xC7 not in (0xC0, 0xC4):
            continue
        for taken in (False, True):
            expected_states, expected_cycles = _expected(opcode, taken=taken)
            events = _run(opcode, taken=taken)
            assert len(events) == expected_states, f"opcode {opcode:02X}, taken={taken}: states"
            assert _starts(events) == expected_cycles, f"opcode {opcode:02X}, taken={taken}: cycles"


def test_each_external_machine_cycle_has_the_documented_status_and_control_direction():
    for opcode in range(256):
        for event in _run(opcode):
            if event.state == Intel8080State.T1 and event.cycle != Intel8080MachineCycle.INTERNAL:
                assert event.sync
                assert event.status == status_word(event.cycle)
            if event.state == Intel8080State.T3:
                assert not (event.dbin and event.write)
                if event.cycle in {
                    Intel8080MachineCycle.FETCH,
                    Intel8080MachineCycle.MEMORY_READ,
                    Intel8080MachineCycle.STACK_READ,
                    Intel8080MachineCycle.INPUT,
                    Intel8080MachineCycle.INTERRUPT,
                    Intel8080MachineCycle.INPUT,
                }:
                    assert event.dbin
                if event.cycle in {
                    Intel8080MachineCycle.MEMORY_WRITE,
                    Intel8080MachineCycle.STACK_WRITE,
                    Intel8080MachineCycle.OUTPUT,
                }:
                    assert event.write
