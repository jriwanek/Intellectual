# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the 4004 and 4040 disassemblers."""

import pytest

from emulator.assembler import Assembler
from emulator.cpu.intel4004.instructions import INSTRUCTIONS as MCS4_INSTRUCTIONS
from emulator.cpu.intel4040.instructions import EXTENSIONS
from emulator.cpu.intel4040.instructions import INSTRUCTIONS as MCS40_INSTRUCTIONS
from emulator.debug import Intel4004Disassembler, Intel4040Disassembler
from emulator.machines import Intel4004Machine

CPUS = [
    ("Intel 4004", Intel4004Disassembler, MCS4_INSTRUCTIONS),
    ("Intel 4040", Intel4040Disassembler, MCS40_INSTRUCTIONS),
]
OPERANDS = (0x00, 0x05, 0x7F, 0xA5, 0xFF)


def _decode(cls, *code, address=0, symbols=None):
    memory = bytearray(0x2000)
    memory[address : address + len(code)] = bytes(code)
    return cls(memory).decode(address, symbols)


@pytest.mark.parametrize("cpu,cls,table", CPUS)
def test_every_opcode_decodes_consistently_with_the_instruction_table(cpu, cls, table):
    for opcode in range(256):
        insn = _decode(cls, opcode, 0x5A)
        info = table.get(opcode)
        if info is None:
            assert insn.length == 1 and insn.text.startswith("DB "), hex(opcode)
            assert insn.bytes_ == bytes([opcode])
            continue
        assert insn.length == info.length, hex(opcode)
        assert insn.bytes_ == bytes([opcode, 0x5A][: info.length])
        assert insn.text.split()[0] == info.mnemonic.split()[0].rstrip(","), hex(opcode)


def test_undefined_opcodes_are_shown_as_data_bytes():
    undefined_4004 = sorted(set(range(256)) - set(MCS4_INSTRUCTIONS))
    undefined_4040 = sorted(set(range(256)) - set(MCS40_INSTRUCTIONS))
    assert undefined_4004 == [*range(0x01, 0x10), 0xFE, 0xFF]
    assert undefined_4040 == [0x0F, 0xFE, 0xFF]
    assert _decode(Intel4004Disassembler, 0x0C).text == "DB 0CH"
    assert _decode(Intel4040Disassembler, 0x0F).text == "DB 0FH"
    assert _decode(Intel4004Disassembler, 0xFE).text == "DB 0FEH"


def test_4040_extensions_are_decoded_by_name_and_are_data_on_the_4004():
    assert sorted(EXTENSIONS) == list(range(0x01, 0x0F))
    for opcode, info in EXTENSIONS.items():
        assert _decode(Intel4040Disassembler, opcode).text == info.mnemonic
        assert _decode(Intel4004Disassembler, opcode).text.startswith("DB ")


@pytest.mark.parametrize(
    "code,expected",
    [
        ((0x00,), "NOP"),
        ((0x1B, 0x05), "JCN 0BH,05H"),
        ((0x13, 0xAF), "JCN 3,0AFH"),
        ((0x24, 0x12), "FIM P2,12H"),
        ((0x2A, 0xAF), "FIM P5,0AFH"),
        ((0x25,), "SRC P2"),
        ((0x32,), "FIN P1"),
        ((0x37,), "JIN P3"),
        ((0x41, 0x23), "JUN 123H"),
        ((0x5A, 0xBC), "JMS 0ABCH"),
        ((0x6A,), "INC RA"),
        ((0x73, 0x80), "ISZ R3,80H"),
        ((0xAF,), "LD RF"),
        ((0xC5,), "BBL 5"),
        ((0xDA,), "LDM 0AH"),
        ((0xE9,), "RDM"),
        ((0xFD,), "DCL"),
    ],
)
def test_operand_formatting(code, expected):
    insn = _decode(Intel4004Disassembler, *code)
    assert insn.text == expected
    assert insn.bytes_ == bytes(code)


@pytest.mark.parametrize("cpu,cls,table", CPUS)
def test_every_instruction_round_trips_through_the_assembler(cpu, cls, table):
    failures = []
    for opcode in range(256):
        for operand in OPERANDS:
            memory = bytearray(0x2000)
            memory[0], memory[1] = opcode, operand
            insn = cls(memory).decode(0)
            assembled = Assembler(cpu).assemble(insn.text).program
            if bytes(assembled) != bytes(memory[: insn.length]):
                failures.append((hex(opcode), hex(operand), insn.text, assembled.hex()))
    assert not failures, failures[:5]


def test_symbols_replace_jump_and_call_targets():
    symbols = {0x123: "TARGET"}
    assert _decode(Intel4004Disassembler, 0x41, 0x23, symbols=symbols).text == "JUN TARGET"
    assert _decode(Intel4004Disassembler, 0x51, 0x23, symbols=symbols).text == "JMS TARGET"
    assert _decode(Intel4004Disassembler, 0x41, 0x24, symbols=symbols).text == "JUN 124H"


def test_page_relative_branches_resolve_symbols_in_the_instruction_page():
    cls = Intel4004Disassembler
    symbols = {0x140: "LOOP", 0x40: "WRONG_PAGE"}
    assert _decode(cls, 0x14, 0x40, address=0x120, symbols=symbols).text == "JCN 4,LOOP"
    assert _decode(cls, 0x73, 0x40, address=0x120, symbols=symbols).text == "ISZ R3,LOOP"
    assert _decode(cls, 0x14, 0x40, address=0x020, symbols=symbols).text == "JCN 4,WRONG_PAGE"


def test_branch_in_the_last_bytes_of_a_page_targets_the_next_page():
    symbols = {0x105: "NEXT"}
    insn = _decode(Intel4004Disassembler, 0x18, 0x05, address=0x0FE, symbols=symbols)
    assert insn.text == "JCN 8,NEXT"


@pytest.mark.parametrize("address", [0x010, 0x0FE, 0x0FF, 0x1FE])
def test_page_relative_targets_agree_with_the_cpu(address):
    program = bytearray(0x1000)
    program[address], program[address + 1] = 0x18, 0x05  # JCN 8: always taken
    machine = Intel4004Machine.create(program=bytes(program))
    machine.cpu.pc = address
    machine.step()
    disassembler = Intel4004Disassembler(machine.mcs4_bus.program)
    assert disassembler._page_target(address, 0x05) == machine.cpu.pc
    symbols = {machine.cpu.pc: "DEST"}
    assert disassembler.decode(address, symbols).text == "JCN 8,DEST"


def test_4040_branches_stay_in_the_instruction_bank():
    symbols = {0x1123: "BANK1", 0x123: "BANK0"}
    insn = _decode(Intel4040Disassembler, 0x41, 0x23, address=0x1010, symbols=symbols)
    assert insn.text == "JUN BANK1"
    insn = _decode(Intel4040Disassembler, 0x41, 0x23, address=0x0010, symbols=symbols)
    assert insn.text == "JUN BANK0"
    symbols = {0x1140: "LOOP"}
    insn = _decode(Intel4040Disassembler, 0x14, 0x40, address=0x1120, symbols=symbols)
    assert insn.text == "JCN 4,LOOP"


def test_window_covers_before_and_after_and_wraps_the_address_space():
    memory = bytearray(0x1000)
    memory[0x0FFE:0x1000] = bytes([0xD1, 0xD2])
    memory[0:2] = bytes([0xD3, 0xD4])
    rows = Intel4004Disassembler(memory).window(0x0000, before=2, after=2)
    assert [r.address for r in rows] == [0xFFE, 0xFFF, 0x000, 0x001, 0x002]
    assert [r.text for r in rows][:4] == ["LDM 1", "LDM 2", "LDM 3", "LDM 4"]


def test_addresses_are_masked_to_the_program_space():
    memory = bytearray(0x2000)
    memory[0x0005] = 0xD7
    assert Intel4004Disassembler(memory).decode(0x1005).address == 0x005
    memory[0x1005] = 0xD8
    assert Intel4040Disassembler(memory).decode(0x1005).text == "LDM 8"
