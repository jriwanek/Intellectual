# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.pit8253 import Intel8253
from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine


def _program_timer(machine, base_port):
    machine.io.write(base_port + 3, 0x36)  # counter 0, lobyte/hibyte, mode 3
    machine.io.write(base_port, 0x04)
    machine.io.write(base_port, 0x00)


def test_8080_8253_four_port_mapping_and_timer_tick():
    machine = Intel8080Machine.create(timer_8253_port=0x4D)
    pit = machine.devices["pit8253"]
    assert pit.base_port == 0x4D
    assert machine.io.read(0x50) == 0
    _program_timer(machine, 0x4D)
    machine.tick(2)
    assert pit.pit.output[0] is False
    machine.tick(2)
    assert pit.pit.output[0] is True


def test_8085_8253_counter_edge_routes_to_intr():
    machine = Intel8085Machine.create(
        timer_8253_port=0x4D,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xFF,
    )
    _program_timer(machine, 0x4D)
    machine.cpu.pc = 0x0100
    machine.cpu.sp = 0x2000
    machine.cpu.interrupt_enabled = True
    machine.tick(4)
    machine.cpu.step()
    assert machine.cpu.pc == 0x0038
    assert machine.cpu.sp == 0x1FFE


def test_8253_timer_interrupt_can_be_disabled_without_removing_mapping():
    machine = Intel8080Machine.create(timer_8253_port=0x40)
    assert isinstance(machine.devices["pit8253"].pit, Intel8253)
    assert machine.devices["pit8253"].interrupt_counter is None
    _program_timer(machine, 0x40)
    machine.tick(4)
    assert not machine.cpu.interrupt_pending


def test_8253_machine_state_preserves_timer_configuration():
    machine = Intel8085Machine.create(
        timer_8253_port=0x60,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xEF,
    )
    _program_timer(machine, 0x60)
    machine.tick(1)
    state = machine.save_state()

    restored = Intel8085Machine.create(
        timer_8253_port=0x60,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xEF,
    )
    restored.load_state(state)
    adapter = restored.devices["pit8253"]
    assert adapter.base_port == 0x60
    assert adapter.interrupt_counter == 0
    assert adapter.interrupt_opcode == 0xEF
    assert adapter.pit.reload[0] == 4
