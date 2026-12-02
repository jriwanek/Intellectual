# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import GPIBBus, Intel8293


def test_8293_mode1_data_and_dav_transceiver():
    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=1)
    d.set_direction(tr1=True)
    d.drive_local("DIO1", False)
    d.drive_local("DIO8", False)
    d.drive_local("DAV", False)
    assert bus.data & 0x81 == 0
    assert not bus.dav


def test_8293_mode1_receive_updates_local():
    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=1)
    bus.drive(data=0x5A, dav=False)
    d.set_direction(tr1=False)
    values = d.sample_bus()
    assert values["DIO1"] is False and values["DIO2"] is True
    assert values["DAV"] is False
    assert d.read_local("DIO2") is True


def test_8293_mode0_handshake_group():
    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=0)
    d.set_direction(tr1=True, tr2=True)
    d.drive_local("EOI", False)
    d.drive_local("ATN", False)
    d.drive_local("IFC", False)
    assert not bus.eoi and not bus.atn and not bus.ifc


def test_8293_mode_selection_and_state():
    d = Intel8293(mode=0)
    d.set_mode(3)
    d.set_direction(tr1=True, tr2=True)
    state = d.save_state()
    e = Intel8293()
    e.load_state(state)
    assert e.mode == 3 and e.t_r1 and e.t_r2


def test_8293_reset_preserves_mode():
    d = Intel8293(mode=2)
    d.set_direction(tr1=True, tr2=True)
    d.reset()
    assert d.mode == 2 and not d.t_r1 and not d.t_r2


def test_8293_open_collector_release_and_parallel_poll_mode():
    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=1)
    d.set_direction(tr1=True)
    assert d.output_mode == "three-state"
    d.drive_local("EOI", False)
    d.drive_local("ATN", False)
    assert d.output_mode == "open-collector" and d.sink_current_ma == 48
    d.drive_local("DIO1", False)
    assert not (bus.data & 0x01)
    d.drive_local("DIO1", True)
    assert bus.data & 0x01


def test_8293_three_state_output_enable():
    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=1)
    d.set_direction(tr1=True)
    d.drive_local("DIO1", False)
    assert not (bus.data & 0x01)
    d.set_output_enable(False)
    d.drive_local("DIO1", True)
    assert bus.data & 0x01
