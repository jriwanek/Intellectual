# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def _cpu(program):
    bus = MCS80Bus()
    for address, value in enumerate(program):
        bus.write_program(address, value)
    cpu = Intel8080(bus=bus)
    return cpu, bus


def test_hold_event_exposes_hlda_and_floating_bus():
    cpu, bus = _cpu([0x00])
    bus.hold = True
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
        if events[-1].state == Intel8080State.HOLD:
            break

    hold = events[-1]
    assert hold.cycle == Intel8080MachineCycle.HOLD
    assert hold.hlda is True
    assert hold.bus_floating is True
    assert cpu.hlda is True


def test_hold_release_is_explicit_and_does_not_replay_fetch():
    cpu, bus = _cpu([0x00])
    bus.hold = True
    session = cpu.begin_timed_instruction()
    while True:
        event = session.step()
        if event.state == Intel8080State.HOLD:
            break

    bus.hold = False
    released = session.step()
    assert released.operation == "hlda_release"
    assert released.hlda is False
    assert released.bus_floating is False
    assert cpu.hlda is False
    assert cpu.pc == 1
