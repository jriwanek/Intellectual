# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs80 import MCS80Bus
from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine


def test_mcs80_bus_state_preserves_external_controls():
    bus = MCS80Bus()
    bus.ready = False
    bus.hold = True
    bus.reset = True
    bus.wait_states = 3

    state = bus.save_state()
    restored = MCS80Bus()
    restored.load_state(state)

    assert restored.ready is False
    assert restored.hold is True
    assert restored.reset is True
    assert restored.wait_states == 3


def test_mcs80_bus_reset_clears_external_controls():
    bus = MCS80Bus()
    bus.ready = False
    bus.hold = True
    bus.reset = True
    bus.wait_states = 4
    bus.reset_bus()

    assert bus.ready is True
    assert bus.hold is False
    assert bus.reset is False
    assert bus.wait_states == 0


def test_8080_machine_state_includes_mcs80_bus_controls():
    machine = Intel8080Machine.create()
    machine.mcs80_bus.ready = False
    machine.mcs80_bus.hold = True
    machine.mcs80_bus.wait_states = 2

    state = machine.save_state()
    machine.mcs80_bus.ready = True
    machine.mcs80_bus.hold = False
    machine.mcs80_bus.wait_states = 0
    machine.load_state(state)

    assert machine.mcs80_bus.ready is False
    assert machine.mcs80_bus.hold is True
    assert machine.mcs80_bus.wait_states == 2


def test_8085_machine_state_includes_mcs80_bus_controls():
    machine = Intel8085Machine.create()
    machine.mcs80_bus.ready = False
    machine.mcs80_bus.hold = True
    machine.mcs80_bus.wait_states = 2

    state = machine.save_state()
    machine.mcs80_bus.ready = True
    machine.mcs80_bus.hold = False
    machine.mcs80_bus.wait_states = 0
    machine.load_state(state)

    assert machine.mcs80_bus.ready is False
    assert machine.mcs80_bus.hold is True
    assert machine.mcs80_bus.wait_states == 2


def test_mcs80_machine_reset_restores_bus_controls():
    for machine in (Intel8080Machine.create(), Intel8085Machine.create()):
        machine.mcs80_bus.ready = False
        machine.mcs80_bus.hold = True
        machine.mcs80_bus.wait_states = 5
        machine.reset()
        assert machine.mcs80_bus.ready is True
        assert machine.mcs80_bus.hold is False
        assert machine.mcs80_bus.wait_states == 0


def test_mcs80_bus_line_control_api_validates_and_drives_inputs():
    bus = MCS80Bus()
    bus.set_ready(False)
    bus.assert_hold()
    bus.assert_reset()
    bus.set_wait_states(3)

    assert bus.ready is False
    assert bus.hold is True
    assert bus.reset is True
    assert bus.wait_states == 3

    bus.release_hold()
    bus.release_reset()
    bus.set_ready(True)
    bus.set_wait_states()

    assert bus.ready is True
    assert bus.hold is False
    assert bus.reset is False
    assert bus.wait_states == 0

    try:
        bus.set_wait_states(-1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative wait states must be rejected")


def test_mcs80_machine_line_control_api_uses_shared_bus():
    for machine in (Intel8080Machine.create(), Intel8085Machine.create()):
        machine.set_ready(False)
        machine.request_hold()
        machine.assert_reset()
        machine.set_wait_states(2)

        assert machine.mcs80_bus.ready is False
        assert machine.mcs80_bus.hold is True
        assert machine.mcs80_bus.reset is True
        assert machine.mcs80_bus.wait_states == 2

        machine.release_hold()
        machine.release_reset()
        machine.set_ready()

        assert machine.mcs80_bus.ready is True
        assert machine.mcs80_bus.hold is False
        assert machine.mcs80_bus.reset is False
        assert machine.cpu.hlda is False
        assert machine.cpu.hold_requested is False
