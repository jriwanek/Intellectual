# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8085 import Intel8085
from emulator.devices.mcs80 import MCS80Bus


def cpu():
    bus = MCS80Bus()
    return Intel8085(bus), bus


def test_sim_only_changes_masks_when_mask_set_enable_is_one():
    c, b = cpu()
    c.rst55_masked = False
    c.rst65_masked = False
    c.rst75_masked = False
    c.a = 0x07  # MSE=0; mask bits must be ignored.
    b.program[0] = 0x30
    c.step()
    assert not c.rst55_masked
    assert not c.rst65_masked
    assert not c.rst75_masked


def test_sim_can_mask_and_unmask_each_restart_input():
    c, b = cpu()
    c.a = 0x0D  # MSE + M5.5 + M7.5.
    b.program[0] = 0x30
    c.step()
    assert c.rst55_masked
    assert not c.rst65_masked
    assert c.rst75_masked

    c.a = 0x08  # MSE with all mask bits clear.
    c.pc = 0
    c.step()
    assert not c.rst55_masked
    assert not c.rst65_masked
    assert not c.rst75_masked


def test_sim_bit4_clears_rst75_latch_even_when_masked():
    c, b = cpu()
    c.rst75_masked = True
    c.pulse_rst75()
    c.a = 0x10
    b.program[0] = 0x30
    c.step()
    assert not c.rst75_pending


def test_sim_bit6_zero_preserves_sod_latch():
    c, b = cpu()
    c.sod = 1
    c.sod_enabled = True
    c.a = 0x00
    b.program[0] = 0x30
    c.step()
    assert c.sod == 1
    assert c.sod_enabled


def test_sim_bit6_loads_sod_from_accumulator_bit7():
    c, b = cpu()
    c.a = 0xC0
    b.program[0] = 0x30
    c.step()
    assert c.sod == 1
    assert c.sod_enabled

    c.pc = 0
    c.a = 0x40
    c.step()
    assert c.sod == 0
    assert c.sod_enabled


def test_rim_reports_masks_pending_levels_ie_and_sid():
    c, b = cpu()
    c.rst55_masked = True
    c.rst65_masked = False
    c.rst75_masked = True
    c.rst55_level = True
    c.rst65_level = True
    c.interrupt_enabled = False
    c.sid = 1
    b.program[0] = 0x20
    c.step()
    assert c.a == 0xE5


def test_rst75_latches_rising_edge_and_requires_low_before_rearming():
    c, _ = cpu()
    c.rst75_masked = False
    c.interrupt_enabled = True
    c.assert_rst75(True)
    assert c.rst75_pending
    c.sp = 0x0100
    c.pc = 0x1000
    c.step()
    assert c.pc == 0x003C
    assert not c.rst75_pending

    c.pc = 0x2000
    c.step()
    assert c.pc == 0x2001

    c.assert_rst75(False)
    c.assert_rst75(True)
    assert c.rst75_pending


def test_trap_is_edge_and_level_sensitive_and_does_not_retrigger_while_high():
    c, _ = cpu()
    c.interrupt_enabled = False
    c.sp = 0x0100
    c.pc = 0x1000
    c.assert_trap(True)
    c.step()
    assert c.pc == 0x0024
    assert c.sp == 0x00FE

    c.pc = 0x2000
    c.step()
    assert c.pc == 0x2001

    c.assert_trap(False)
    c.assert_trap(True)
    c.sp = 0x0200
    c.pc = 0x3000
    c.step()
    assert c.pc == 0x0024


def test_rst65_and_rst55_are_level_sensitive():
    c, _ = cpu()
    c.interrupt_enabled = True
    c.rst65_masked = False
    c.rst55_masked = False
    c.sp = 0x0400
    c.pc = 0x1000
    c.assert_rst65(True)
    c.step()
    assert c.pc == 0x0034

    c.interrupt_enabled = True
    c.pc = 0x2000
    c.assert_rst65(False)
    c.assert_rst55(True)
    c.step()
    assert c.pc == 0x002C


def test_interrupt_priority_is_trap_rst75_rst65_rst55_intr():
    c, _ = cpu()
    c.interrupt_enabled = True
    c.rst75_masked = False
    c.rst65_masked = False
    c.rst55_masked = False
    c.rst75_pending = True
    c.rst65_level = True
    c.rst55_level = True
    c.request_intr(0xCF)
    c.sp = 0x0800
    c.pc = 0x1234
    c.step()
    assert c.pc == 0x003C


def test_8085_specific_interrupt_state_round_trips():
    c, _ = cpu()
    c.assert_trap(True)
    c._trap_acknowledged = True
    c.rst75_pending = True
    c.rst55_level = True
    c.rst65_level = True
    state = c.save_state()
    restored, _ = cpu()
    restored.load_state(state)
    assert restored.trap_level
    assert restored._trap_acknowledged
    assert restored.rst75_pending
    assert restored.rst55_level and restored.rst65_level
