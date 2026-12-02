# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.machines.intel8080 import Intel8080Machine

# Historically useful generic MCS-80 peripheral windows. These are component
# reference profiles, not claims about one universal commercial address map.
MCS80_8254_PORT = 0x40
MCS80_8255_PORT = 0x60
MCS80_8259_PORT = 0x20
MCS80_8237_PORT = 0x00
MCS80_8257_PORT = 0x00


def create_mcs80_peripheral_reference(program: bytes = b"") -> Intel8080Machine:
    machine = Intel8080Machine.create(program=program)
    machine.attach_8254(base_port=MCS80_8254_PORT)
    machine.attach_8255(base_port=MCS80_8255_PORT)
    machine.attach_8259(base_port=MCS80_8259_PORT)
    return machine


def create_mcs80_dma_reference(program: bytes = b"") -> Intel8080Machine:
    machine = Intel8080Machine.create(program=program)
    machine.attach_8237(base_port=MCS80_8237_PORT)
    return machine


def create_mcs80_8257_reference(program: bytes = b"") -> Intel8080Machine:
    machine = Intel8080Machine.create(program=program)
    machine.attach_8257(base_port=MCS80_8257_PORT)
    return machine
