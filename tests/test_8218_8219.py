# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Intel8218, Intel8219


def _acquire_8218(device: Intel8218) -> None:
    device.set_bus_inputs(bprn=False, breq=True, busy=True)
    device.set_bus_control_requests(bcr1=True, bcr2=False)
    device.request_strobe()
    device.clock_falling_edge()
    device.clock_falling_edge()


def test_8218_acquires_bus_and_generates_memory_read():
    d = Intel8218()
    _acquire_8218(d)
    assert d.bus_owned
    assert d.address_data_enable
    d.set_transfer_requests(memory_read=True)
    d.transfer_start()
    assert d.memory_read
    assert d.read_data
    assert d.outputs()["mrdc"]
    d.transfer_complete()
    assert not d.transfer_active


def test_8218_decodes_all_transfer_types():
    d = Intel8218()
    _acquire_8218(d)
    for kind in ("memory_read", "memory_write", "io_read", "io_write"):
        d.transfer_start(kind)
        assert d._transfer_kind == kind
        d.transfer_complete()
        d.clock_falling_edge()
        _acquire_8218(d)


def test_8218_priority_or_busy_blocks_acquisition():
    d = Intel8218()
    d.set_bus_control_requests(bcr1=True, bcr2=False)
    d.request_strobe()
    d.set_bus_inputs(bprn=True, breq=True, busy=False)
    d.clock_falling_edge()
    assert not d.bus_owned
    d.set_bus_inputs(bprn=False, busy=True)
    d.clock_falling_edge()
    d.clock_falling_edge()
    assert d.bus_owned


def test_8218_release_does_not_reacquire_without_new_request():
    d = Intel8218()
    _acquire_8218(d)
    d.transfer_start("memory_write")
    d.transfer_complete()
    d.clock_falling_edge()
    assert not d.bus_owned
    d.clock_falling_edge()
    d.clock_falling_edge()
    assert not d.bus_owned
    assert d.breq_output
    assert d.bpro


def test_8218_override_keeps_bus_between_transfers():
    d = Intel8218()
    _acquire_8218(d)
    d.set_bus_inputs(ovrd=True)
    d.transfer_start("io_write")
    d.transfer_complete()
    d.clock_falling_edge()
    assert d.bus_owned
    d.force_release()
    assert not d.bus_owned


def test_8219_decodes_8085_control_inputs():
    d = Intel8219()
    d.set_bus_control_requests(bcr1=True, bcr2=True)
    d.request_strobe()
    d.set_bus_inputs(bprn=False, breq=True, busy=True)
    d.clock_falling_edge()
    d.clock_falling_edge()
    assert d.bus_owned

    d.set_cpu_controls(rd=False, wr=True, io_m=False)
    d.transfer_start()
    assert d.memory_read
    d.transfer_complete()

    d.set_cpu_controls(rd=True, wr=False, io_m=True)
    d.set_bus_inputs(ovrd=True)
    d.transfer_start()
    assert d.io_write
    d.transfer_complete()
    assert d.bus_owned


def test_8219_bcr2_is_active_high():
    d = Intel8219()
    d.set_bus_control_requests(bcr1=True, bcr2=False)
    d.request_strobe()
    d.set_bus_inputs(bprn=False, busy=True)
    d.clock_falling_edge()
    assert not d.bus_owned
    d.set_bus_control_requests(bcr2=True)
    d.request_strobe()
    d.clock_falling_edge()
    d.clock_falling_edge()
    assert d.bus_owned


def test_state_round_trip_for_both_variants():
    for cls in (Intel8218, Intel8219):
        d = cls()
        d.set_bus_inputs(bprn=False, busy=True, ovrd=True)
        d.set_bus_control_requests(bcr1=True, bcr2=(False if cls is Intel8218 else True))
        d.request_strobe()
        d.clock_falling_edge()
        d.clock_falling_edge()
        if cls is Intel8219:
            d.set_cpu_controls(rd=False, wr=True, io_m=False)
        else:
            d.set_transfer_requests(memory_read=True)
        d.transfer_start()
        state = d.save_state()
        restored = cls()
        restored.load_state(state)
        assert restored.save_state() == state


def test_8218_xstr_xcp_transfer_boundaries_and_timing_metadata():
    d = Intel8218()
    _acquire_8218(d)
    d.set_transfer_requests(memory_read=True)
    d.transfer_start_request()
    assert d.transfer_active
    assert d.xstr_active
    assert d.memory_read
    assert d.timing_ns["xstr_to_xcv_max"] == 40
    assert d.timing_ns["xstr_to_control_min"] == 50
    assert d.timing_ns["xstr_to_control_max"] == 200
    d.transfer_complete_pulse()
    assert not d.transfer_active
    assert not d.xstr_active
    assert not d.xcp_active
    assert d.timing_ns["xcp_to_control_max"] == 70


def test_8219_uses_same_transfer_boundaries():
    d = Intel8219()
    d.set_bus_control_requests(bcr1=True, bcr2=True)
    d.request_strobe()
    d.set_bus_inputs(bprn=False, busy=True)
    d.clock_falling_edge()
    d.clock_falling_edge()
    d.set_cpu_controls(rd=False, wr=True, io_m=False)
    d.transfer_start_request()
    assert d.memory_write is False
    assert d.memory_read
    d.transfer_complete_pulse()
    assert not d.transfer_active
