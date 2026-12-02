# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def test_functional_interrupt_is_blocked_while_hlda_is_active():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.pc = 0x1234
    cpu.sp = 0x8000
    cpu.interrupt_enabled = True
    cpu.hlda = True
    cpu.request_interrupt(0xCF)
    cpu.step()
    assert cpu.pc == 0x1234
    assert cpu.interrupt_pending
    assert cpu.interrupt_opcode == 0xCF
    assert cpu.hlda


def test_timed_instruction_rejects_new_execution_while_hlda_is_active():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.hlda = True
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCF)
    with pytest.raises(RuntimeError, match="suspended in HOLD"):
        cpu.begin_timed_instruction()
    assert cpu.interrupt_pending
    assert cpu.hlda


def test_release_hold_preserves_pending_interrupt_for_next_timed_boundary():
    bus = MCS80Bus()
    bus.program[0x0000] = 0x00
    cpu = Intel8080(bus)
    cpu.interrupt_enabled = True
    cpu.hlda = True
    cpu.request_interrupt(0xCF)
    cpu.release_hold()
    session = cpu.begin_timed_instruction()
    assert session.interrupt
    while not session.complete:
        event = session.step()
    assert event.cycle == Intel8080MachineCycle.STACK_WRITE
    assert cpu.pc == 0x0008
    assert not cpu.interrupt_pending
    assert not cpu.interrupt_enabled


def test_reset_overrides_hlda_and_pending_interrupt():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.pc = 0x4567
    cpu.sp = 0xBEEF
    cpu.a = 0x5A
    cpu.hlda = True
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCF)
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    assert session.cpu is cpu
    while not session.complete:
        session.step()
    assert cpu.pc == 0
    assert cpu.sp == 0xBEEF
    assert cpu.a == 0x5A
    assert not cpu.hlda
    assert not cpu.interrupt_enabled
    assert not cpu.interrupt_pending
    assert cpu.interrupt_opcode is None


def test_reset_asserted_during_timed_instruction_aborts_instruction():
    bus = MCS80Bus()
    bus.program[0x0000:0x0002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    session = cpu.begin_timed_instruction()
    first = session.step()
    assert first.state == Intel8080State.T1
    bus.reset = True
    events = [session.step(), session.step(), session.step()]
    assert [event.cycle for event in events] == [Intel8080MachineCycle.RESET] * 3
    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
    ]
    assert session.complete
    assert cpu.pc == 0
    assert cpu.a == 0
    assert not cpu.halted
    assert not cpu.interrupt_enabled


def test_reset_asserted_after_timed_write_does_not_replay_completed_write():
    bus = MCS80Bus()
    bus.program[0x0000] = 0xC5
    cpu = Intel8080(bus)
    cpu.b = 0x12
    cpu.c = 0x34
    cpu.sp = 0x2000
    transactions = []
    bus.subscribe_transactions(transactions.append)
    session = cpu.begin_timed_instruction()
    for _ in range(7):
        session.step()
    assert bus.program[0x1FFF] == 0x12
    before = len(transactions)
    bus.reset = True
    reset_events = [session.step(), session.step(), session.step()]
    assert all(event.cycle == Intel8080MachineCycle.RESET for event in reset_events)
    assert len(transactions) == before
    assert bus.program[0x1FFF] == 0x12
    assert bus.program[0x1FFE] == 0
    assert cpu.pc == 0
    assert cpu.sp == 0x2000
