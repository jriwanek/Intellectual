# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.bus8226 import Intel8226


def test_8226_inverts_input_to_db():
    dev = Intel8226(data_input=0xA, dien=False, cs=False)
    assert dev.db_output == 0x5
    assert dev.do_output is None


def test_8226_inverts_db_to_do():
    dev = Intel8226(bus_input=0x5, dien=True, cs=False)
    assert dev.db_output is None
    assert dev.do_output == 0xA


def test_8226_preserves_8216_enable_and_direction_boundary():
    dev = Intel8226(data_input=0xF, bus_input=0x0, dien=False, cs=False)
    assert dev.db_output == 0
    dev.set_cs(True)
    assert dev.db_output is None
    assert dev.do_output is None
    dev.set_cs(False)
    dev.set_dien(True)
    assert dev.do_output == 0xF


def test_8226_state_round_trip_uses_shared_control_state():
    dev = Intel8226(data_input=0x3, bus_input=0xC, dien=True, cs=False)
    state = dev.save_state()
    restored = Intel8226()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.do_output == 0x3


def test_8226_8080_pair_uses_dbin_and_busen_direction_boundary():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8080 import Intel8080Machine

    machine = Intel8080Machine(
        memory=MemoryBus(16), io=IOBus(), clock=Clock(2_000_000), bus=MCS80Bus()
    )
    machine.attach_8226_pair()
    machine.set_8226_controls(dbin=False, busen=True)
    assert machine.drive_8226_system_data(0xA5) == (0xA, 0x5)
    machine.set_8226_controls(dbin=True, busen=True)
    assert machine.sample_8226_cpu_data(0x5A) == 0xA5


def test_8226_8080_pair_disabled_by_busen():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8080 import Intel8080Machine

    machine = Intel8080Machine(
        memory=MemoryBus(16), io=IOBus(), clock=Clock(2_000_000), bus=MCS80Bus()
    )
    machine.attach_8226_pair()
    machine.set_8226_controls(dbin=False, busen=False)
    assert machine.drive_8226_system_data(0xA5) == (None, None)
