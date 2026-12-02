# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8008 import Intel8008
from emulator.debug.breakpoints import BreakpointManager
from emulator.debug.disassembler import Intel8008Disassembler
from emulator.devices.mcs8 import MCS8Bus


def test_breakpoint_manager_masks_addresses_and_counts_hits():
    bp = BreakpointManager(14)
    assert bp.check(0x4000) is False
    bp.add(0x4000)
    assert bp.contains(0)
    assert bp.check(0) is True
    assert bp.values()[0].hits == 1


def test_breakpoint_toggle_and_remove():
    bp = BreakpointManager(14)
    bp.toggle(0x1234)
    assert bp.contains(0x1234)
    bp.toggle(0x1234)
    assert not bp.contains(0x1234)
    bp.remove(0x1234)
    assert bp.values() == ()


def test_8008_disassembler_decodes_immediate_and_address_operands():
    bus = MCS8Bus()
    bus.program[0:5] = bytes((0x06, 0xAA, 0x44, 0x34, 0x12))
    cpu = Intel8008(bus)
    dis = Intel8008Disassembler(cpu, bus.program)
    assert dis.decode(0).text == "LAI 0AAH"
    assert dis.decode(2).text == "JMP 1234H"


def test_8008_disassembler_window_stays_in_address_space():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    dis = Intel8008Disassembler(cpu, bus.program)
    rows = dis.window(0, before=2, after=2)
    assert rows[0].address == 0x3FFE
    assert rows[-1].address <= 0x3FFF


def test_8008_disassembler_uses_symbolic_branch_labels():
    bus = MCS8Bus()
    bus.program[0:5] = bytes((0x44, 0x03, 0x00, 0x00, 0x00))
    cpu = Intel8008(bus)
    dis = Intel8008Disassembler(cpu, bus.program)
    assert dis.decode(0, {3: "TARGET"}).text == "JMP TARGET"


def test_breakpoint_manager_supports_temporary_and_watchpoints():
    from emulator.debug.breakpoints import BreakpointKind

    bp = BreakpointManager(14)
    temp = bp.add(0x1234, temporary=True)
    watch = bp.add_watchpoint(0x0200, BreakpointKind.MEMORY_WRITE, size=2)
    assert temp.temporary and temp.kind == BreakpointKind.EXECUTION
    assert watch.kind == BreakpointKind.MEMORY_WRITE and watch.size == 2
    assert bp.contains(0x0200, kind=BreakpointKind.MEMORY_WRITE)
    bp.remove_temporary()
    assert not bp.contains(0x1234)


def test_breakpoint_ignore_count_defers_hit():
    bp = BreakpointManager(12)
    point = bp.add(0x100)
    point.ignore_count = 1
    assert not bp.check(0x100)
    assert bp.check(0x100)
    assert point.hits == 1


def test_every_supported_8008_opcode_round_trips_byte_for_byte():
    from emulator.assembler import Assembler
    from emulator.cpu.intel8008 import instruction

    assembler = Assembler("Intel 8008")
    checked = 0
    for opcode in range(256):
        bus = MCS8Bus()
        bus.program[0:3] = bytes((opcode, 0x42, 0x12))
        dis = Intel8008Disassembler(Intel8008(bus), bus.program)
        info = instruction(opcode)
        if info.mnemonic in {"RESERVED", "UNIMPLEMENTED"}:
            continue
        decoded = dis.decode(0)
        assembled = assembler.assemble(decoded.text).program
        assert assembled == decoded.bytes_, (f"{opcode:02X}", decoded.text)
        checked += 1
    assert checked == 250


def test_8008_disassembly_operands_use_assembler_hex_syntax():
    bus = MCS8Bus()
    bus.program[0:3] = bytes((0x06, 0x42, 0x00))
    dis = Intel8008Disassembler(Intel8008(bus), bus.program)
    assert dis.decode(0).text == "LAI 42H"
    bus.program[0:2] = bytes((0x06, 0xFF))
    assert dis.decode(0).text == "LAI 0FFH"
