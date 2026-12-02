# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4265
from emulator.machines.intel4004 import Intel4004Machine
from emulator.machines.intel4040 import Intel4040Machine


def test_4004_4265_mode12_wpm_wrm_rdm_path():
    machine = Intel4004Machine.create()
    device = machine.attach_4265(Intel4265(memory=bytearray(256)))
    machine.mcs4_bus.program[:8] = bytes((0x20, 0xA5, 0xDD, 0xE1, 0xDE, 0xE0, 0xD0, 0xE9))
    for _ in range(6):
        machine.cpu.step()
    assert device.mode == 13
    # WMP selects the mode from A; repeat with the documented mode 12 value.
    machine.mcs4_bus.program[2] = 0xDC
    machine.cpu.state.pc = 2
    machine.cpu.step()
    machine.cpu.step()
    assert device.mode == 12
    machine.cpu.state.src = 0xA5
    machine.cpu.state.pc = 5
    machine.cpu.state.accumulator = 0xB
    machine.cpu.step()
    machine.cpu.state.pc = 7
    machine.cpu.state.accumulator = 0
    machine.cpu.step()
    assert device.read_memory(0xA5) == 0xB
    machine.cpu.step()
    assert machine.cpu.accumulator == 0xB


def test_4040_4265_rd0_wr0_select_external_page():
    machine = Intel4040Machine.create()
    device = machine.attach_4265(Intel4265(memory=bytearray(1024)))
    device.wmp(12)
    machine.cpu.state.src = 0x42
    machine.cpu.accumulator = 0xD
    machine.mcs40_bus.program[:1] = bytes((0xE4,))
    machine.cpu.step()
    assert device.memory_page == 0
    assert device.read_memory(0x42) == 0xD

    machine.cpu.state.accumulator = 0xE
    machine.mcs40_bus.program[0] = 0xE7
    machine.cpu.state.pc = 0
    machine.cpu.step()
    assert device.memory_page == 3
    assert device.read_memory(0x42) == 0xE

    machine.mcs40_bus.program[0] = 0xEC
    machine.cpu.state.pc = 0
    machine.cpu.accumulator = 0
    machine.cpu.step()
    assert machine.cpu.accumulator == 0xD
    assert device.memory_page == 0


def test_4265_attachment_round_trips_machine_state():
    machine = Intel4040Machine.create()
    device = machine.attach_4265(Intel4265(memory=bytearray(1024)))
    device.wmp(12)
    device.set_memory_address(0x55)
    device.set_memory_page(2)
    device.write_memory(0x55, 0xC)
    state = machine.save_state()

    restored = Intel4040Machine.create()
    restored.load_state(state)
    assert restored.mcs40_bus.external_4265 is not None
    assert restored.mcs40_bus.external_4265.peek(0) == 12
    assert restored.mcs40_bus.external_4265.peek(6) == 2
    assert restored.mcs40_bus.external_4265.peek(5, 0x55) == 0xC
