# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.cpu.intel8085.timing import Intel8085MachineCycle, Intel8085State
from emulator.devices.mcs80 import MCS80Bus


def test_fetch_multiplexes_low_address_then_opcode_data():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.pc = 0x1234
    bus.program[0x1234] = 0x00
    session = cpu.begin_timed_instruction()
    events = [session.step() for _ in range(4)]
    assert events[0].state == Intel8085State.T1
    assert events[0].ale
    assert events[0].address_bus == 0x1234
    assert events[0].ad_bus == 0x34
    assert events[0].ad_is_address and not events[0].ad_is_data
    assert events[1].state == Intel8085State.T2
    assert not events[1].ale
    assert events[1].ad_bus is None
    assert events[2].state == Intel8085State.T3
    assert events[2].rd
    assert events[2].ad_bus == 0x00
    assert events[2].ad_is_data and not events[2].ad_is_address


def test_memory_write_presents_data_on_multiplexed_bus():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.pc = 0x0200
    bus.program[0x0200:0x0202] = bytes((0x3E, 0x5A))
    # STA 0x3456 follows the MVI A sequence at the next address.
    bus.program[0x0202:0x0205] = bytes((0x32, 0x56, 0x34))
    session = cpu.begin_timed_instruction()
    while not session.complete:
        session.step()
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    writes = [e for e in events if e.cycle == Intel8085MachineCycle.MEMORY_WRITE]
    assert writes[0].state == Intel8085State.T1
    assert writes[0].ad_bus == 0x56
    assert writes[0].ad_is_address
    t2 = writes[1]
    t3 = writes[2]
    assert t2.state == Intel8085State.T2
    assert t2.wr and t2.ad_bus == 0x5A and t2.ad_is_data
    assert t3.state == Intel8085State.T3
    assert t3.wr and t3.ad_bus == 0x5A and t3.ad_is_data
    assert bus.program[0x3456] == 0x5A


def test_io_output_presents_port_then_data_on_ad_bus():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    cpu.a = 0xA6
    bus.program[0:2] = bytes((0xD3, 0x7C))
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    outputs = [e for e in events if e.cycle == Intel8085MachineCycle.OUTPUT]
    assert outputs[0].ale and outputs[0].ad_bus == 0x7C
    assert outputs[0].ad_is_address
    assert outputs[1].state == Intel8085State.T2
    assert outputs[1].wr and outputs[1].ad_bus == 0xA6
    assert outputs[1].ad_is_data
    assert outputs[2].state == Intel8085State.T3
    assert outputs[2].wr and outputs[2].ad_bus == 0xA6
    assert bus.ports[0x7C] == 0xA6


def test_ready_wait_preserves_t1_address_and_delays_data_phase():
    bus = MCS80Bus()
    cpu = Intel8085(bus)
    bus.program[0:2] = bytes((0x3E, 0x42))
    session = cpu.begin_timed_instruction()
    t1 = session.step()
    t2 = session.step(ready=False)
    tw = session.step(ready=False)
    still_tw = session.step(ready=True)
    t3 = session.step(ready=True)
    assert t1.ale and t1.ad_bus == 0
    assert t2.state == Intel8085State.T2 and t2.ad_bus is None
    assert tw.state == Intel8085State.WAIT and tw.wait and tw.ad_bus is None
    assert still_tw.state == Intel8085State.WAIT and not still_tw.ready
    assert t3.state == Intel8085State.T3 and t3.rd and t3.ad_bus == 0x3E
