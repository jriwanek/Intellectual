# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080 import Intel8080
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def test_external_reset_preserves_working_state_but_clears_control_state():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.pc, cpu.sp = 0x4567, 0xBEEF
    cpu.registers8[:] = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77]
    cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry = 1, 0, 1, 0, 1
    cpu.halted = True
    cpu.interrupt_enabled = True
    cpu.interrupt_enable_pending = True
    cpu.request_interrupt(0xCF)
    cpu.hlda = True
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    events = [session.step(), session.step(), session.step()]
    assert [e.state for e in events] == [Intel8080State.T1, Intel8080State.T2, Intel8080State.T3]
    assert all(e.cycle == Intel8080MachineCycle.RESET for e in events)
    assert cpu.pc == 0 and cpu.sp == 0xBEEF
    assert cpu.registers8 == [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77]
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (1, 0, 1, 0, 1)
    assert not cpu.halted and not cpu.interrupt_enabled and not cpu.interrupt_enable_pending
    assert not cpu.interrupt_pending and cpu.interrupt_opcode is None and not cpu.hlda
    assert session.complete


def test_reset_release_allows_execution_from_zero():
    bus = MCS80Bus()
    bus.program[0:2] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc, cpu.a = 0x1234, 0x55
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    while not session.complete:
        session.step()
    cpu.release_reset()
    cpu.step()
    assert cpu.pc == 2 and cpu.a == 0xA5


def test_reset_clears_hlda_but_does_not_clear_external_hold_request():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    bus.hold = True
    cpu.hlda = True
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    while not session.complete:
        session.step()
    assert not cpu.hlda and bus.hold
