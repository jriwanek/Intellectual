# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.machines import Z80CPMMachine
from emulator.machines.z80 import Z80CPMMachine as DirectZ80CPMMachine


def test_z80_cpm_machine_create_and_load_com():
    assert Z80CPMMachine is DirectZ80CPMMachine
    # LD A, 42H; OUT (01H), A; HALT
    com = bytes([0x3E, 0x42, 0xD3, 0x01, 0x76])
    machine = Z80CPMMachine.create(clock_hz=4_000_000)
    machine.load_com(com)
    assert machine.cpu.pc == 0x0100
    assert machine.cpu.sp == 0xF000
    machine.step()
    assert machine.cpu.a == 0x42


def test_z80_cpm_machine_save_and_load_state():
    machine = Z80CPMMachine.create(program=bytes([0x3E, 0x55, 0x76]))
    machine.step()
    state = machine.save_state()
    restored = Z80CPMMachine.create()
    restored.load_state(state)
    assert restored.cpu.a == 0x55
    assert restored.memory.peek(0x0001) == 0x55
