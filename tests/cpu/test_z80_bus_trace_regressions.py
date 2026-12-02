# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Bus-trace regressions found by cross-checking profiles against events."""

import pytest
from test_z80 import Bus

from emulator.cpu.zilogz80 import (
    _Z80_FIXED_BASE_TIMING_PROFILES,
    _Z80_INDEXED_CB_TIMING_PROFILES,
    _Z80_PREFIXED_TIMING_PROFILES,
    Z80,
    Z80TimingEvent,
)


def _cpu(code, **regs):
    bus = Bus(bytes(code) + bytes(8))
    cpu = Z80(bus)
    for name, value in regs.items():
        setattr(cpu, name, value)
    return cpu, bus


@pytest.mark.parametrize("prefix,idx", [(None, None), (0xDD, "ix"), (0xFD, "iy")])
def test_ex_sp_writes_high_byte_to_sp_plus_1_first(prefix, idx):
    # Hardware order: MR SP (3), MR SP+1 (4), MW SP+1 (3), MW SP (5).
    code = ([prefix] if prefix else []) + [0xE3]
    cpu, bus = _cpu(code, sp=0x8000)
    if idx:
        setattr(cpu, idx, 0x1234)
    else:
        cpu.h, cpu.l = 0x12, 0x34
    trace = cpu.step_timed()
    assert bus.writes == [(0x8001, 0x12), (0x8000, 0x34)]
    writes = [(e.address, e.tstates) for e in trace if e.kind == "memory_write"]
    assert writes == [(0x8001, 3), (0x8000, 5)]


@pytest.mark.parametrize("prefix", [0xDD, 0xFD])
def test_ld_indexed_immediate_has_real_read_of_n(prefix):
    cpu, bus = _cpu([prefix, 0x36, 0x05, 0x77], ix=0x9000, iy=0x9000)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.address) for e in trace] == [
        ("opcode_fetch", 4, 0),
        ("opcode_fetch", 4, 1),
        ("memory_read", 3, 2),
        ("memory_read", 5, 3),
        ("memory_write", 3, 0x9005),
    ]
    assert trace[3].data == 0x77 and trace[3].intrinsic_tstates == 2
    assert len(cpu.last_tstates) == 19


@pytest.mark.parametrize("op", range(0x40, 0x80, 8))
def test_ed_in_out_c_direction_follows_bit0(op):
    for opcode, kind in ((op, "io_read"), (op + 1, "io_write")):
        cpu, _ = _cpu([0xED, opcode], b=0x12, c=0x34)
        trace = cpu.step_timed()
        assert trace[-1].kind == kind
        assert len(cpu.last_tstates) == 12


def test_timing_dispatch_tables_cover_all_fixed_opcode_forms():
    runtime_control = {
        0x10, 0x18, 0x20, 0x28, 0x30, 0x38,
        0xC0, 0xC4, 0xC8, 0xCC, 0xD0, 0xD4, 0xD8, 0xDC,
        0xE0, 0xE4, 0xE8, 0xEC, 0xF0, 0xF4, 0xF8, 0xFC,
    }
    prefix_opcodes = {0xCB, 0xDD, 0xED, 0xFD}
    fixed_opcodes = set(range(256)) - runtime_control - prefix_opcodes

    assert {opcode for prefix, opcode in _Z80_FIXED_BASE_TIMING_PROFILES if prefix is None} == (
        fixed_opcodes
    )
    for prefix in (0xDD, 0xFD):
        assert {
            opcode
            for table_prefix, opcode in _Z80_PREFIXED_TIMING_PROFILES
            if table_prefix == prefix
        } == fixed_opcodes

    block_repeat_opcodes = {
        0xA0, 0xA1, 0xA2, 0xA3, 0xA8, 0xA9, 0xAA, 0xAB,
        0xB0, 0xB1, 0xB2, 0xB3, 0xB8, 0xB9, 0xBA, 0xBB,
    }
    assert {
        opcode
        for prefix, opcode in _Z80_PREFIXED_TIMING_PROFILES
        if prefix == 0xED
    } == set(range(256)) - block_repeat_opcodes
    assert {
        opcode
        for prefix, opcode in _Z80_PREFIXED_TIMING_PROFILES
        if prefix == 0xCB
    } == set(range(256))
    assert len(_Z80_INDEXED_CB_TIMING_PROFILES) == 2 * 256


def _forms():
    for op in range(256):
        yield [op, 1, 2, 3]
        for prefix in (0xCB, 0xED, 0xDD, 0xFD):
            yield [prefix, op, 1, 2, 3]
        for prefix in (0xDD, 0xFD):
            yield [prefix, 0xED, op, 1, 2, 3]
            yield [prefix, 0xCB, 5, op]
            yield [prefix, 0xDD, op, 1, 2]
        yield [0xDD, 0xFD, op, 1, 2, 3]
        yield [0xFD, 0xDD, op, 1, 2, 3]
        yield [0xDD, 0xFD, 0xDD, op, 1, 2, 3]
        yield [0xDD, 0xFD, 0xED, op, 1, 2]
        yield [0xFD, 0xDD, 0xCB, 5, op]


@pytest.mark.parametrize("flags,bc", [(0x00, 0x0001), (0xFF, 0x0003)])
def test_every_opcode_form_has_consistent_timing_everywhere(flags, bc):
    # Whenever a timing profile disagrees with the bus events the refinement
    # silently falls back to an empty per-T-state trace.  For every opcode
    # form (including repeating block instructions that loop and that
    # terminate), step(), the sum of step_timed() events and the per-T-state
    # trace must all agree.
    failures = []
    for code in _forms():
        regs = {"sp": 0x8000, "ix": 0x9000, "iy": 0xA000, "b": bc >> 8, "c": bc & 0xFF, "f": flags}
        cpu, _ = _cpu(code, **regs)
        twin, _ = _cpu(code, **regs)
        for c in (cpu, twin):
            c.h, c.l, c.d, c.e = 0x40, 0, 0x50, 0
        try:
            trace = cpu.step_timed()
            reference = twin.step()
        except RuntimeError:
            continue
        total = sum(e.tstates for e in trace)
        if not (total == reference == len(cpu.last_tstates)):
            failures.append((code[:5], reference, total, len(cpu.last_tstates)))
    assert not failures, failures[:10]


@pytest.mark.parametrize(
    "prefix,opcode,expected",
    [
        (prefix, opcode, expected)
        for prefix in (0xDD, 0xFD)
        for opcode, expected in (
            (0x00, 8),  # NOP: ignored prefix (4T) + 4T
            (0x03, 10),  # INC BC: 4T + 6T M1
            (0xC5, 15),  # PUSH BC: 4T + 5T M1 + 3T + 3T
            (0x76, 8),  # HALT: ignored prefix + HALT
        )
    ],
)
def test_ignored_index_prefix_costs_its_own_4t_m1(prefix, opcode, expected):
    cpu, _ = _cpu([prefix, opcode, 1, 2], sp=0x8000)
    twin, _ = _cpu([prefix, opcode, 1, 2], sp=0x8000)
    assert twin.step() == expected
    trace = cpu.step_timed()
    assert sum(e.tstates for e in trace) == expected
    assert len(cpu.last_tstates) == expected
    assert [e.address for e in trace if e.kind == "opcode_fetch"][:2] == [0, 1]


@pytest.mark.parametrize("prefix", [0xDD, 0xFD])
def test_push_and_pop_index_register_timing(prefix):
    for opcode, expected in ((0xE5, 15), (0xE1, 14)):
        cpu, _ = _cpu([prefix, opcode], sp=0x8000)
        twin, _ = _cpu([prefix, opcode], sp=0x8000)
        assert twin.step() == expected
        assert sum(e.tstates for e in cpu.step_timed()) == expected


@pytest.mark.parametrize("prefix", [0xDD, 0xFD])
def test_repeating_block_instruction_after_ignored_prefix_rewinds_to_ed(prefix):
    # LDIR with BC=2: the repeat rewinds PC to the ED byte, adding 5T.
    regs = {"b": 0, "c": 2, "h": 0x40, "l": 0, "d": 0x50, "e": 0}
    cpu, _ = _cpu([prefix, 0xED, 0xB0], **regs)
    twin, _ = _cpu([prefix, 0xED, 0xB0], **regs)
    assert twin.step() == 4 + 21
    assert sum(e.tstates for e in cpu.step_timed()) == 4 + 21
    assert cpu.pc == 1


@pytest.mark.parametrize(
    "events,profile,match",
    [
        (
            [Z80TimingEvent(1, "opcode_fetch", 4)],
            [("opcode_fetch", 4), ("memory_read", 3)],
            "stream ended",
        ),
        (
            [
                Z80TimingEvent(1, "opcode_fetch", 4),
                Z80TimingEvent(2, "memory_write", 3),
                Z80TimingEvent(3, "memory_read", 3),
            ],
            [("opcode_fetch", 4), ("memory_read", 3), ("memory_write", 3)],
            "expected 'memory_read', got 'memory_write'",
        ),
        (
            [
                Z80TimingEvent(1, "opcode_fetch", 4),
                Z80TimingEvent(2, "memory_read", 3),
                Z80TimingEvent(3, "memory_write", 3),
            ],
            [("opcode_fetch", 4), ("memory_read", 3)],
            "unconsumed bus event",
        ),
    ],
)
def test_timing_profile_rejects_missing_reordered_or_extra_bus_events(events, profile, match):
    with pytest.raises(ValueError, match=match):
        Z80._apply_timing_profile(events, profile)
