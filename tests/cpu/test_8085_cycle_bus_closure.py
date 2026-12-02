# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus


def test_8085_is_declared_cycle_accurate():
    cpu = Intel8085(MCS80Bus())
    assert cpu.capabilities.cycle_accurate


def test_8085_reset_exposes_floating_external_bus():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    events = [session.step() for _ in range(3)]
    assert [event.state for event in events] == [
        Intel8085State.T1,
        Intel8085State.T2,
        Intel8085State.T3,
    ]
    assert all(event.cycle == Intel8085MachineCycle.RESET for event in events)
    assert all(event.bus_floating for event in events)
    assert all(event.address_bus is None and event.ad_bus is None for event in events)


def test_8085_halt_enters_floating_bus_state():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    bus.program[0] = 0x76
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    halt = [event for event in events if event.cycle == Intel8085MachineCycle.HALT]
    assert halt
    assert all(event.bus_floating for event in halt)
    assert all(not event.ale and not event.rd and not event.wr and not event.inta for event in halt)


def test_8085_interrupt_acknowledge_has_six_t_states_and_no_rd_wr():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.interrupt_enabled = True
    cpu.request_intr(0xFF)
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    inta = [event for event in events if event.cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE]
    assert [event.state for event in inta] == [
        Intel8085State.T1,
        Intel8085State.T2,
        Intel8085State.T3,
        Intel8085State.T4,
        Intel8085State.T5,
        Intel8085State.T6,
    ]
    assert not inta[0].inta
    assert all(event.inta for event in inta[1:3])
    assert not any(event.inta for event in inta[3:])
    assert all(not event.rd and not event.wr for event in inta)
    assert inta[0].ale and inta[0].ad_is_address
    assert not inta[1].ale
    assert inta[2].ad_is_data
    assert all((event.io_m, event.s1, event.s0) == (1, 1, 1) for event in inta)


def test_8085_ready_wait_preserves_multiplexed_bus_phase():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    bus.program[0:2] = bytes((0x3E, 0x42))
    session = cpu.begin_timed_instruction()
    t1 = session.step()
    t2 = session.step(ready=False)
    tw = session.step(ready=False)
    session.step(ready=True)
    t3 = session.step(ready=True)
    assert t1.state == Intel8085State.T1
    assert t1.ale and t1.ad_bus == 0
    assert t2.state == Intel8085State.T2 and not t2.wait
    assert tw.state == Intel8085State.WAIT and tw.wait and not tw.ready
    assert t3.state == Intel8085State.T3 and t3.rd and t3.ad_bus == 0x3E
