# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus


def cpu():
    bus = MCS80Bus()
    return Intel8085(bus), bus


def test_rst75_interrupt_acknowledge_then_vector_and_stack():
    c, b = cpu()
    c.pc = 0x1234
    c.sp = 0x8000
    c.interrupt_enabled = True
    c.rst75_masked = False
    c.pulse_rst75()
    session = c.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    assert len(events) == 12
    inta = events[:6]
    assert all(e.cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE for e in inta)
    assert [e.state for e in inta] == [
        Intel8085State.T1,
        Intel8085State.T2,
        Intel8085State.T3,
        Intel8085State.T4,
        Intel8085State.T5,
        Intel8085State.T6,
    ]
    assert inta[0].ale and inta[0].io_m == 1 and inta[0].s1 == 1 and inta[0].s0 == 1
    assert inta[1].inta and inta[2].inta
    assert inta[2].ad_bus == 0xFF
    assert all(not e.rd and not e.wr for e in inta)
    writes = events[6:]
    assert [e.state for e in writes[:3]] == [
        Intel8085State.T1,
        Intel8085State.T2,
        Intel8085State.T3,
    ]
    assert writes[0].address == 0x7FFF and writes[1].data == 0x12
    assert writes[3].address == 0x7FFE and writes[4].data == 0x34
    assert b.program[0x7FFF] == 0x12
    assert b.program[0x7FFE] == 0x34
    assert c.sp == 0x7FFE
    assert c.pc == 0x003C
    assert not c.rst75_pending
    assert not c.interrupt_enabled


def test_trap_has_priority_over_masked_maskable_interrupts():
    c, _ = cpu()
    c.pc = 0x0200
    c.sp = 0x9000
    c.interrupt_enabled = False
    c.rst55_masked = False
    c.rst55_level = True
    c.trap_level = True
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(12)]
    assert events[0].cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE
    assert events[2].data == 0xEF
    assert c.pc == 0x0024


def test_intr_rst_uses_supplied_opcode_and_does_not_increment_pc():
    c, _ = cpu()
    c.pc = 0x3456
    c.sp = 0x7000
    c.interrupt_enabled = True
    c.request_intr(0xF7)
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(12)]
    assert events[2].data == 0xF7
    assert c.pc == 0x0030
    assert c.sp == 0x6FFE


def test_intr_call_uses_three_inta_cycles_and_supplied_address():
    c, _ = cpu()
    c.pc = 0x4000
    c.sp = 0x9000
    c.interrupt_enabled = True
    c.request_intr(0xCD)
    c.interrupt_call_address = 0x5678
    session = c.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    assert len(events) == 18
    assert sum(e.cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE for e in events) == 12
    assert [
        e.data
        for e in events
        if e.operation == "interrupt_call_low" and e.state == Intel8085State.T3
    ] == [0x78]
    assert [
        e.data
        for e in events
        if e.operation == "interrupt_call_high" and e.state == Intel8085State.T3
    ] == [0x56]
    assert c.pc == 0x5678
    assert c.sp == 0x8FFE
