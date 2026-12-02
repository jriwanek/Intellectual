# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle
from emulator.devices.mcs80 import MCS80Bus


def run(opcode, *, flags=None, pc=0x1000):
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.pc = pc
    if flags:
        cpu.sign, cpu.zero, cpu.parity, cpu.carry = flags
    bus.program[pc] = opcode
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return cpu, events


def test_8085_conditional_jump_skips_high_address_byte_when_false():
    cpu, events = run(0xC2, flags=(0, 1, 1, 0))
    assert len(events) == 7
    assert sum(e.cycle == Intel8085MachineCycle.MEMORY_READ for e in events) == 3
    assert cpu.pc == 0x1003


def test_8085_conditional_call_is_9_or_18_states():
    cpu, events = run(0xC4, flags=(0, 1, 1, 0))
    assert len(events) == 9
    assert cpu.pc == 0x1003

    cpu, events = run(0xC4, flags=(0, 0, 1, 0))
    assert len(events) == 18


def test_8085_conditional_return_is_6_or_12_states():
    cpu, events = run(0xC0, flags=(0, 1, 1, 0))
    assert len(events) == 6

    cpu, events = run(0xC0, flags=(0, 0, 1, 0))
    assert len(events) == 12


def test_8085_push_rst_and_call_use_12_18_states():
    for opcode in (0xC5, 0xC7):
        _, events = run(opcode)
        assert len(events) == 12
    _, events = run(0xCD)
    assert len(events) == 18


def test_8085_pch_sp_hl_and_inx_gain_internal_state():
    for opcode in (0xE9, 0xF9, 0x03):
        _, events = run(opcode)
        assert len(events) == 6


def test_8085_register_operations_shorten_to_four_states():
    for opcode in (0x40, 0x04, 0x80):
        _, events = run(opcode)
        assert len(events) == 4


def test_8085_hlt_is_five_states():
    _, events = run(0x76)
    assert len(events) == 5
    assert events[-1].cycle == Intel8085MachineCycle.HALT


def test_8085_xthl_is_sixteen_states():
    _, events = run(0xE3)
    assert len(events) == 16


def _condition_flags(opcode, taken):
    # Flag order used by run(): (sign, zero, parity, carry).
    condition = (opcode >> 3) & 7  # NZ, Z, NC, C, PO, PE, P, M
    flag_index = (1, 1, 3, 3, 2, 2, 0, 0)[condition]
    needs_flag_set = condition in (1, 3, 5, 7)
    flags = [0, 0, 0, 0]
    flags[flag_index] = int(needs_flag_set if taken else not needs_flag_set)
    return tuple(flags)


def test_static_instruction_timing_matches_native_timed_execution_for_every_opcode():
    for opcode in range(256):
        conditional = (opcode & 0xC7) in (0xC0, 0xC2, 0xC4)
        for taken in (True, False) if conditional else (None,):
            flags = _condition_flags(opcode, taken) if conditional else None
            _, events = run(opcode, flags=flags)
            timing = Intel8085.instruction_timing(opcode, taken=taken)
            assert timing.states == len(events), (hex(opcode), taken)


def test_8085_static_timing_metadata_uses_8085_state_counts():
    states = {
        0x76: 5,  # HLT
        0x03: 6,  # INX B
        0x3B: 6,  # DCX SP
        0x04: 4,  # INR B
        0x05: 4,  # DCR B
        0x34: 10,  # INR M is unchanged
        0x41: 4,  # MOV B,C
        0x46: 7,  # MOV B,M is unchanged
        0xE9: 6,  # PCHL
        0xF9: 6,  # SPHL
        0xE3: 16,  # XTHL
        0xC5: 12,  # PUSH B
        0xC7: 12,  # RST 0
        0xCD: 18,  # CALL
    }
    for opcode, expected in states.items():
        assert Intel8085.instruction_timing(opcode).states == expected, hex(opcode)

    assert [Intel8085.instruction_timing(0xC2, taken=t).states for t in (True, False)] == [10, 7]
    assert [Intel8085.instruction_timing(0xC4, taken=t).states for t in (True, False)] == [18, 9]
    assert [Intel8085.instruction_timing(0xC0, taken=t).states for t in (True, False)] == [12, 6]


def test_8085_skipped_conditional_jump_and_call_read_only_the_low_address_byte():
    for opcode in (0xC2, 0xC4):
        timing = Intel8085.instruction_timing(opcode, taken=False)
        assert timing.cycles == 2
        assert timing.machine_cycles == (
            Intel8085MachineCycle.FETCH,
            Intel8085MachineCycle.MEMORY_READ,
        )
