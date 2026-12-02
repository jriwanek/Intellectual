# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus

INVALID_8085_OPCODES = {0x08, 0x10, 0x18, 0x28, 0x38, 0xCB, 0xD9, 0xDD, 0xED, 0xFD}


def run(opcode: int, *, flags=(0, 0, 0, 0), taken: bool | None = None):
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x8000
    cpu.sign, cpu.zero, cpu.parity, cpu.carry = flags
    bus.program[0x1000:0x1008] = bytes((opcode, 0x34, 0x12, 0, 0, 0, 0, 0))
    if opcode in (
        0xC0,
        0xC2,
        0xC4,
        0xCC,
        0xCA,
        0xD4,
        0xDC,
        0xDA,
        0xE4,
        0xEC,
        0xEA,
        0xF4,
        0xFC,
        0xFA,
    ):
        # The tests use Z/C flags only for the relevant condition and leave the
        # other flags at zero.  The caller supplies the desired condition.
        pass
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return cpu, events


def expected_count(opcode: int, taken: bool = False) -> int:
    if opcode in INVALID_8085_OPCODES:
        raise ValueError(opcode)
    if opcode in (0x20, 0x30, 0x76, 0xE9, 0xF9):
        return {0x20: 4, 0x30: 4, 0x76: 5, 0xE9: 6, 0xF9: 6}[opcode]
    if opcode in (0x01, 0x11, 0x21, 0x31):
        return 10
    if opcode & 0xC7 in (0x03, 0x0B):
        return 6
    if opcode in (0x22, 0x2A):
        return 16
    if opcode in (0x32, 0x3A):
        return 13
    if opcode & 0xC7 in (0x02, 0x0A):
        return 7
    if opcode & 0xC7 in (0x04, 0x05):
        return 10 if ((opcode >> 3) & 7) == 6 else 4
    if opcode & 0xC7 == 0x06:
        return 10 if ((opcode >> 3) & 7) == 6 else 7
    if opcode in (0x09, 0x19, 0x29, 0x39):
        return 10
    if 0x40 <= opcode <= 0x7F:
        return 7 if (opcode & 7) == 6 or ((opcode >> 3) & 7) == 6 else 4
    if 0x80 <= opcode <= 0xBF:
        return 7 if (opcode & 7) == 6 else 4
    if opcode in (0xC1, 0xD1, 0xE1, 0xF1):
        return 10
    if opcode in (0xC5, 0xD5, 0xE5, 0xF5):
        return 12
    if opcode in (0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF):
        return 12
    if opcode == 0xC3:
        return 10
    if opcode & 0xC7 == 0xC2:
        return 10 if taken else 7
    if opcode == 0xCD:
        return 18
    if opcode & 0xC7 == 0xC4:
        return 18 if taken else 9
    if opcode == 0xC9:
        return 10
    if opcode & 0xC7 == 0xC0:
        return 12 if taken else 6
    if opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
        return 7
    if opcode in (0xCA, 0xDA, 0xEA, 0xFA):
        return 10 if taken else 7
    if opcode in (0xCC, 0xDC, 0xEC, 0xFC):
        return 18 if taken else 9
    if opcode in (0xC8, 0xD8, 0xE8, 0xF8):
        return 10 if taken else 6
    if opcode in (0xDB, 0xD3):
        return 10
    if opcode == 0xE3:
        return 16
    return 4


def condition_flags(opcode: int, taken: bool):
    code = (opcode >> 3) & 7
    values = {
        0: (0, 0, 0, 0) if taken else (0, 1, 0, 0),
        1: (0, 1, 0, 0) if taken else (0, 0, 0, 0),
        2: (0, 0, 0, 0) if taken else (0, 0, 0, 1),
        3: (0, 0, 0, 1) if taken else (0, 0, 0, 0),
        4: (0, 0, 0, 0) if taken else (0, 0, 1, 0),
        5: (0, 0, 1, 0) if taken else (0, 0, 0, 0),
        6: (0, 0, 0, 0) if taken else (1, 0, 0, 0),
        7: (1, 0, 0, 0) if taken else (0, 0, 0, 0),
    }
    return values[code]


def test_all_documented_8085_opcodes_have_expected_base_timing():
    conditional = {
        opcode
        for opcode in range(256)
        if opcode not in INVALID_8085_OPCODES and ((opcode & 0xC7) in (0xC0, 0xC2, 0xC4))
    }
    for opcode in range(256):
        if opcode in INVALID_8085_OPCODES or opcode in conditional:
            continue
        _, events = run(opcode)
        assert len(events) == expected_count(opcode), f"opcode {opcode:02X}: got {len(events)}"


def test_conditional_paths_have_documented_8085_counts():
    for opcode in range(256):
        if opcode in INVALID_8085_OPCODES or (opcode & 0xC7) not in (0xC0, 0xC2, 0xC4):
            continue
        for taken in (False, True):
            _, events = run(opcode, flags=condition_flags(opcode, taken))
            assert len(events) == expected_count(opcode, taken), (
                f"opcode {opcode:02X} taken={taken}: got {len(events)}"
            )


def test_external_bus_control_invariants_hold_across_all_documented_opcodes():
    for opcode in range(256):
        if opcode in INVALID_8085_OPCODES:
            continue
        flags = (0, 1, 0, 1) if opcode in range(0xC0, 0x100) else (0, 0, 0, 0)
        _, events = run(opcode, flags=flags)
        for event in events:
            if event.state == Intel8085State.T1 and event.cycle not in (
                Intel8085MachineCycle.INTERNAL,
                Intel8085MachineCycle.RESET,
                Intel8085MachineCycle.HALT,
            ):
                assert event.ale
            if event.ale:
                assert event.state == Intel8085State.T1
                assert event.ad_is_address
                assert not event.ad_is_data
            if event.rd:
                assert event.state in (Intel8085State.T2, Intel8085State.T3)
                assert not event.wr
            if event.wr:
                assert event.state in (Intel8085State.T2, Intel8085State.T3)
                assert not event.rd
            if event.bus_floating:
                assert event.hlda or event.cycle in (
                    Intel8085MachineCycle.HALT,
                    Intel8085MachineCycle.RESET,
                )
                assert not event.rd and not event.wr and not event.inta
