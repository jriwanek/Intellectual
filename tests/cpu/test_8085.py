# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.devices.mcs80 import MCS80Bus


def cpu():
    bus = MCS80Bus()
    return Intel8085(bus), bus


def test_8085_inherits_8080_data_path():
    c, b = cpu()
    b.program[0:3] = bytes([0x3E, 0x42, 0x00])
    c.step()
    assert c.a == 0x42
    assert c.pc == 2


def test_sim_programs_masks_and_sod():
    c, b = cpu()
    c.a = 0xCF
    b.program[0] = 0x30
    c.step()
    assert c.rst55_masked and c.rst65_masked and c.rst75_masked
    assert c.sod_enabled and c.sod == 1


def test_sim_can_clear_rst75_latch():
    c, b = cpu()
    c.pulse_rst75()
    c.a = 0x10
    b.program[0] = 0x30
    c.step()
    assert not c.rst75_pending


def test_rim_reports_8085_interrupt_state_and_sid():
    c, b = cpu()
    c.sid = 1
    c.rst55_masked = True
    c.rst55_level = True
    c.rst65_level = True
    c.rst75_pending = True
    c.interrupt_enabled = True
    b.program[0] = 0x20
    c.step()
    assert c.a & 0x80
    assert c.a & 0x40
    assert c.a & 0x20
    assert c.a & 0x10
    assert c.a & 0x08
    assert c.a & 0x01


def test_interrupt_priority_and_rst_vectors():
    c, b = cpu()
    c.interrupt_enabled = True
    c.assert_rst55()
    c.assert_rst65()
    c.pulse_rst75()
    c.assert_trap()
    c.sp = 0x0100
    c.step()
    assert c.pc == 0x24
    assert c.sp == 0x00FE
    assert not c.interrupt_enabled


def test_rst75_pending_is_cleared_when_accepted():
    c, b = cpu()
    c.interrupt_enabled = True
    c.rst75_masked = False
    c.pulse_rst75()
    c.sp = 0x0100
    c.step()
    assert c.pc == 0x3C
    assert not c.rst75_pending


def test_reset_clears_8085_specific_state():
    c, b = cpu()
    c.rst55_masked = c.rst65_masked = c.rst75_masked = True
    c.rst75_pending = True
    c.sod = 1
    c.sod_enabled = True
    c.assert_reset()
    c.step()
    assert c.pc == 0
    assert c.rst55_masked and c.rst65_masked and c.rst75_masked
    assert not c.rst75_pending
    assert c.sod == 0 and not c.sod_enabled


def test_trap_is_not_masked_by_interrupt_enable():
    c, b = cpu()
    c.interrupt_enabled = False
    c.assert_trap()
    c.sp = 0x0100
    c.step()
    assert c.pc == 0x24
    assert c.sp == 0x00FE


def test_8085_state_round_trips():
    c, _ = cpu()
    c.rst55_masked = False
    c.rst65_masked = True
    c.rst75_pending = True
    c.sid = 1
    c.sod = 1
    c.sod_enabled = True
    state = c.save_state()
    restored, _ = cpu()
    restored.load_state(state)
    assert restored.rst55_masked is False
    assert restored.rst65_masked is True
    assert restored.rst75_pending is True
    assert restored.sid == 1 and restored.sod == 1 and restored.sod_enabled


def test_undocumented_control_flow_alias_bytes_remain_one_byte_nops_on_8085():
    c, b = cpu()
    for opcode in (0xCB, 0xD9, 0xDD, 0xED, 0xFD):
        c.reset()
        b.program[:3] = bytes([opcode, 0x34, 0x12])
        c.sp = 0x2000
        c.step()
        assert c.pc == 1
        assert c.sp == 0x2000


def test_undocumented_control_flow_alias_bytes_are_timed_as_8085_nops():
    for opcode in (0xCB, 0xD9, 0xDD, 0xED, 0xFD):
        c, b = cpu()
        b.program[:3] = bytes((opcode, 0x34, 0x12))
        c.sp = 0x2000
        session = c.begin_timed_instruction()
        events = []
        while not session.complete:
            events.append(session.step())
        assert len(events) == 4
        assert c.pc == 1
        assert c.sp == 0x2000


def test_undocumented_control_flow_alias_bytes_keep_8085_nop_timing_metadata():
    for opcode in (0xCB, 0xD9, 0xDD, 0xED, 0xFD):
        timing = Intel8085.instruction_timing(opcode)
        assert timing.opcode == opcode
        assert timing.states == 4
        assert timing.cycles == 1


def test_8085_ana_and_ani_always_set_auxiliary_carry():
    # Unlike the 8080 (AC = OR of bit 3 of the operands), the 8085 always sets AC for AND.
    for program in ((0xA0,), (0xE6, 0x00)):  # ANA B / ANI 00h
        c, b = cpu()
        b.program[: len(program)] = bytes(program)
        c.a, c.b, c.auxiliary_carry = 0x00, 0x00, 0
        c.step()
        assert c.auxiliary_carry == 1 and c.carry == 0
