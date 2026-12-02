# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus


def cpu():
    bus = MCS80Bus()
    return Intel8085(bus), bus


def collect_until_hold(session):
    events = []
    while True:
        event = session.step()
        events.append(event)
        if event.cycle == Intel8085MachineCycle.HOLD:
            return events


def test_8085_hold_is_acknowledged_only_after_current_read_cycle():
    c, b = cpu()
    b.program[0] = 0x00
    c.request_hold()
    session = c.begin_timed_instruction()
    events = collect_until_hold(session)

    assert [event.state for event in events[:4]] == [
        Intel8085State.T1,
        Intel8085State.T2,
        Intel8085State.T3,
        Intel8085State.T4,
    ]
    assert events[-1].cycle == Intel8085MachineCycle.HOLD
    assert events[-1].hlda
    assert events[-1].bus_floating
    assert c.hlda
    assert not session.complete


def test_8085_hold_during_instruction_waits_for_memory_cycle_boundary():
    c, b = cpu()
    b.program[0:3] = bytes((0x32, 0x34, 0x12))
    c.a = 0x5A
    session = c.begin_timed_instruction()
    events = [session.step() for _ in range(11)]
    c.request_hold()
    events.extend((session.step(), session.step()))
    events.append(session.step())

    assert events[-1].cycle == Intel8085MachineCycle.HOLD
    assert events[-1].state == Intel8085State.HOLD
    assert events[-1].hlda
    assert events[-1].bus_floating
    assert c.hlda
    assert b.program[0x1234] == 0x5A


def test_8085_hold_release_restores_bus_ownership_and_finishes_instruction():
    c, b = cpu()
    b.program[0] = 0x00
    c.request_hold()
    session = c.begin_timed_instruction()
    collect_until_hold(session)
    assert c.hlda

    c.release_hold()
    release = session.step()

    assert release.cycle == Intel8085MachineCycle.HOLD
    assert release.operation == "hlda_release"
    assert not release.hlda
    assert not release.bus_floating
    assert not c.hlda
    assert session.complete
    assert c.pc == 0x0001


def test_8085_hold_request_can_be_driven_through_the_bus_input():
    c, b = cpu()
    b.program[0] = 0x00
    b.hold = True
    session = c.begin_timed_instruction()
    events = collect_until_hold(session)

    assert events[-1].cycle == Intel8085MachineCycle.HOLD
    assert c.hlda

    b.hold = False
    release = session.step()
    assert release.operation == "hlda_release"
    assert not release.hlda
    assert not release.bus_floating
