# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.assembler import Assembler, AssemblyError


def _asm(source, cpu="Intel 8080", origin=0):
    return Assembler(cpu).assemble(source, origin).program


def test_assembles_a_small_program_with_labels_and_data():
    source = """
            ORG 100H
    START:  LXI SP,0FFFFH
            MVI A,'A'
            CALL SUB1
    LOOP:   DCR B
            JNZ LOOP
            RST 7
            HLT
    SUB1:   MOV M,A
            RET
    MSG:    DB 'Hi',0
            DW START
            DS 2,0FFH
    """
    result = Assembler("Intel 8080").assemble(source)
    assert result.program[0x100:] == bytes.fromhex("31ffff3e41cd0e0105c20801ff7677c94869000001ffff")
    assert result.symbols == {"START": 0x100, "LOOP": 0x108, "SUB1": 0x10E, "MSG": 0x110}


def test_mnemonics_registers_and_symbols_are_case_insensitive():
    assert _asm("start: lxi h,1234h\n jmp START\n") == bytes([0x21, 0x34, 0x12, 0xC3, 0x00, 0x00])


def test_forward_references_and_equ():
    source = "VALUE EQU 12H\nMVI A,VALUE+1\nJMP LATER\nLATER: NOP\n"
    assert _asm(source) == bytes([0x3E, 0x13, 0xC3, 0x05, 0x00, 0x00])


@pytest.mark.parametrize(
    "expression,value",
    [
        ("1+2*3", 7),
        ("(1+2)*3", 9),
        ("0FFH", 0xFF),
        ("0x10", 0x10),
        ("$10", 0x10),
        ("101B", 5),
        ("17Q", 15),
        ("'A'", 0x41),
        ("HIGH 1234H", 0x12),
        ("LOW 1234H", 0x34),
        ("1<<4|2", 0x12),
        ("0FFH & 0F0H", 0xF0),
        ("-1", 0xFFFF),
        ("~0", 0xFFFF),
        ("10/3", 3),
        ("10%3", 1),
        ("$+2", 0x102),
    ],
)
def test_expression_operators_and_number_forms(expression, value):
    program = _asm(f"ORG 100H\nDW {expression}\n")
    assert program[0x100:] == bytes([value & 0xFF, value >> 8])


def test_dollar_is_the_address_of_the_current_instruction():
    program = _asm("ORG 100H\nJMP $\n")
    assert program[0x100:] == bytes([0xC3, 0x00, 0x01])


def test_source_lines_map_addresses_to_line_numbers():
    result = Assembler("Intel 8080").assemble("ORG 10H\nNOP\n\nMVI A,1\n")
    assert [(line.address, line.line, line.bytes_) for line in result.lines] == [
        (0x10, 2, b"\x00"),
        (0x11, 4, b"\x3e\x01"),
    ]


def test_origin_argument_sets_the_load_address():
    result = Assembler("Intel 8080").assemble("HERE: JMP HERE\n", origin=0x200)
    assert result.symbols["HERE"] == 0x200
    assert result.program == bytes([0xC3, 0x00, 0x02])


def test_the_8085_assembles_rim_and_sim_but_the_8080_does_not():
    assert _asm("RIM\nSIM\n", "Intel 8085") == bytes([0x20, 0x30])
    with pytest.raises(AssemblyError, match="unknown instruction RIM"):
        _asm("RIM\n")


@pytest.mark.parametrize(
    "source,message",
    [
        ("FROB A\n", "unknown instruction FROB"),
        ("MOV M,M\n", "cannot assemble"),
        ("MOV A\n", "cannot assemble"),
        ("MVI A,300\n", "does not fit in 8 bits"),
        ("JMP 70000\n", "does not fit in 16 bits"),
        ("RST 8\n", "out of range"),
        ("JMP NOWHERE\n", "undefined symbol NOWHERE"),
        ("X: NOP\nX: NOP\n", "duplicate label X"),
        ("MVI A,1+\n", "line 1"),
        ("ORG 10000H\n", "outside the address space"),
    ],
)
def test_errors_report_the_line_and_reason(source, message):
    with pytest.raises(AssemblyError, match=message) as error:
        _asm(source)
    assert error.value.line is not None


def test_comments_and_strings_with_semicolons():
    assert _asm('NOP ; comment\nDB ";",0 ; another\n') == bytes([0x00, 0x3B, 0x00])
