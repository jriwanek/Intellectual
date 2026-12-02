# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8228, Intel8238


def test_status_latch_and_fetch_read():
    d = Intel8228()
    d.latch_status(0xA2)
    d.set_control_inputs(dbin=True, wr=True)
    assert d.memr is False
    assert d.ior is True
    assert d.system_bus_enabled


def test_memory_write_and_io_write():
    d = Intel8228()
    d.latch_status(0x02)
    d.set_control_inputs(dbin=False, wr=False)
    assert d.memw is False
    d.latch_status(0x10)
    assert d.iow is False


def test_interrupt_acknowledge_and_rst7():
    d = Intel8228(rst7_vector=True)
    d.latch_status(0x23)
    d.set_control_inputs(dbin=True)
    assert d.inta is False
    assert d.rst7_drive == 0xFF


def test_hlda_disables_active_control_and_bus_drive():
    d = Intel8228()
    d.latch_status(0x82)
    d.set_cpu_data(0x55)
    d.set_control_inputs(dbin=True, hlda=True)
    assert d.memr is True
    assert d.cpu_bus_drive is None
    assert d.system_bus_drive is None


def test_busen_disables_bus_and_controls():
    d = Intel8228()
    d.latch_status(0x82)
    d.set_control_inputs(dbin=True, busen=True)
    assert d.memr is True
    assert d.system_bus_drive is None


def test_8238_advanced_write_variant():
    d = Intel8238()
    d.latch_status(0x02)
    d.set_control_inputs(dbin=False, wr=True)
    assert d.memw is False
    d.latch_status(0x10)
    assert d.iow is False


def test_state_round_trip():
    d = Intel8228(rst7_vector=True)
    d.latch_status(0xA2)
    d.set_cpu_data(0x34)
    d.set_system_data(0x56)
    d.set_control_inputs(dbin=True, hlda=False, busen=False)
    state = d.save_state()
    restored = Intel8228()
    restored.load_state(state)
    assert restored.save_state() == state
