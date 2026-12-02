# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus


def cpu():
    bus = MCS80Bus()
    return Intel8085(bus), bus


def test_fetch_exposes_8085_status_and_ale():
    c, b = cpu()
    b.program[0] = 0x00
    session = c.begin_timed_instruction()
    t1 = session.step()
    t2 = session.step()
    t3 = session.step()
    t4 = session.step()
    assert t1.cycle == Intel8085MachineCycle.FETCH
    assert (t1.io_m, t1.s1, t1.s0) == (0, 1, 1)
    assert t1.ale and not t1.rd and not t1.wr
    assert not t2.ale
    assert t3.rd
    assert t4.state == Intel8085State.T4


def test_memory_read_has_8085_status_and_no_ale_after_t1():
    c, b = cpu()
    b.program[0:2] = bytes([0x3E, 0x42])
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(7)]
    reads = [e for e in events if e.cycle == Intel8085MachineCycle.MEMORY_READ]
    assert reads[0].ale
    assert all((e.io_m, e.s1, e.s0) == (0, 1, 0) for e in reads)
    assert any(e.rd for e in reads)
    assert c.a == 0x42


def test_io_read_uses_io_m_and_rd():
    c, b = cpu()
    b.program[0:2] = bytes([0xDB, 0x20])
    b.ports[0x20] = 0xA5
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(10)]
    io_events = [e for e in events if e.cycle == Intel8085MachineCycle.INPUT]
    assert io_events
    assert io_events[0].ale
    assert all((e.io_m, e.s1, e.s0) == (1, 1, 0) for e in io_events)
    assert any(e.rd for e in io_events)
    assert c.a == 0xA5


def test_io_write_uses_io_m_and_wr():
    c, b = cpu()
    c.a = 0x5A
    b.program[0:2] = bytes([0xD3, 0x20])
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(10)]
    io_events = [e for e in events if e.cycle == Intel8085MachineCycle.OUTPUT]
    assert io_events
    assert all((e.io_m, e.s1, e.s0) == (1, 0, 1) for e in io_events)
    assert any(e.wr for e in io_events)
    assert b.ports[0x20] == 0x5A


def test_sim_and_rim_have_native_timing_sessions():
    c, b = cpu()
    b.program[0] = 0x30
    c.a = 0xC0
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(4)]
    assert events[-1].state == Intel8085State.T4
    assert c.sod_enabled and c.sod == 1
    assert c.pc == 1

    b.program[1] = 0x20
    c.sid = 1
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(4)]
    assert events[-1].state == Intel8085State.T4
    assert c.a & 0x80
    assert c.pc == 2


def test_reset_timing_is_three_states():
    c, b = cpu()
    c.a = 0x55
    c.assert_reset()
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(3)]
    assert [e.state for e in events] == [Intel8085State.T1, Intel8085State.T2, Intel8085State.T3]
    assert all(e.cycle == Intel8085MachineCycle.RESET for e in events)
    assert c.pc == 0
    assert c.a == 0x55
