# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.assembler import Assembler, AssemblyError


def _asm(source, origin=0):
    return Assembler("Zilog Z80").assemble(source, origin).program


def test_assembles_a_small_program_with_labels_and_data():
    source = """
            ORG 100H
    START:  LD SP,0FFFFH
            LD IX,TABLE
            LD A,(IX+2)
            LD B,5
    LOOP:   ADD A,B
            DJNZ LOOP
            JR NZ,START
            BIT 3,(IX+1)
            SET 0,(IY-2)
            LDIR
            EX AF,AF'    ; swap
            IM 1
            RST 38H
            HALT
    TABLE:  DB 1,2,3
    """
    result = Assembler("Zilog Z80").assemble(source)
    expected = "31ffffdd212001dd7e0206058010fd20efddcb015efdcbfec6edb008ed56ff76010203"
    assert result.program[0x100:].hex() == expected
    assert result.symbols == {"START": 0x100, "LOOP": 0x10C, "TABLE": 0x120}


def test_mnemonics_registers_and_symbols_are_case_insensitive():
    assert _asm("here: ld a,(ix+3)\n jp here\n") == bytes([0xDD, 0x7E, 0x03, 0xC3, 0x00, 0x00])


@pytest.mark.parametrize(
    "text,expected",
    [
        ("LD A,B", "78"),
        ("LD A,(HL)", "7e"),
        ("LD (HL),A", "77"),
        ("LD A,(BC)", "0a"),
        ("LD (DE),A", "12"),
        ("LD A,(1234H)", "3a3412"),
        ("LD (1234H),A", "323412"),
        ("LD HL,(1234H)", "2a3412"),
        ("LD (1234H),HL", "223412"),
        ("LD BC,(1234H)", "ed4b3412"),
        ("LD (1234H),SP", "ed733412"),
        ("LD SP,HL", "f9"),
        ("LD I,A", "ed47"),
        ("LD A,R", "ed5f"),
        ("LD (HL),5", "3605"),
        ("ADD A,5", "c605"),
        ("ADD A,(HL)", "86"),
        ("ADD HL,BC", "09"),
        ("SUB B", "90"),
        ("SUB 5", "d605"),
        ("SBC A,B", "98"),
        ("SBC HL,DE", "ed52"),
        ("ADC HL,SP", "ed7a"),
        ("CP 0FFH", "feff"),
        ("INC (HL)", "34"),
        ("DEC IX", "dd2b"),
        ("PUSH AF", "f5"),
        ("POP IY", "fde1"),
        ("EX DE,HL", "eb"),
        ("EX (SP),IX", "dde3"),
        ("EXX", "d9"),
        ("JP (HL)", "e9"),
        ("JP (IX)", "dde9"),
        ("JP NZ,1234H", "c23412"),
        ("CALL C,1234H", "dc3412"),
        ("RET PE", "e8"),
        ("RET", "c9"),
        ("RST 8", "cf"),
        ("RST 38H", "ff"),
        ("IN A,(0FEH)", "dbfe"),
        ("OUT (0FEH),A", "d3fe"),
        ("IN B,(C)", "ed40"),
        ("OUT (C),D", "ed51"),
        ("IM 0", "ed46"),
        ("IM 2", "ed5e"),
        ("NEG", "ed44"),
        ("RETN", "ed45"),
        ("RETI", "ed4d"),
        ("RLD", "ed6f"),
        ("CPIR", "edb1"),
        ("OTDR", "edbb"),
        ("RLC B", "cb00"),
        ("SRL (HL)", "cb3e"),
        ("BIT 7,H", "cb7c"),
        ("RES 3,(HL)", "cb9e"),
        ("SET 0,A", "cbc7"),
        ("LD A,(IX)", "dd7e00"),
        ("LD A,(IX + 5)", "dd7e05"),
        ("LD (IY-1),B", "fd70ff"),
        ("LD (IX+2),7", "dd360207"),
        ("INC (IY+127)", "fd347f"),
        ("DEC (IX-128)", "dd3580"),
        ("RLC (IX+3)", "ddcb0306"),
        ("BIT 2,(IY+4)", "fdcb0456"),
    ],
)
def test_encodings(text, expected):
    assert _asm(text).hex() == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("SLL B", "cb30"),
        ("SL1 B", "cb30"),
        ("IN F,(C)", "ed70"),
        ("OUT (C),0", "ed71"),
        ("LD IXH,5", "dd2605"),
        ("LD A,IXL", "dd7d"),
        ("ADD A,IYH", "fd84"),
        ("INC IYL", "fd2c"),
        ("LD IXH,IXL", "dd65"),
        ("RLC (IX+3),B", "ddcb0300"),
        ("SET 1,(IY+2),C", "fdcb02c9"),
    ],
)
def test_undocumented_forms(text, expected):
    assert _asm(text).hex() == expected


def test_relative_jumps_use_absolute_targets():
    assert _asm("ORG 100H\nJR $+5\n")[0x100:] == bytes([0x18, 0x03])
    assert _asm("ORG 100H\nHERE: JR HERE\n")[0x100:] == bytes([0x18, 0xFE])
    assert _asm("ORG 100H\nDJNZ AHEAD\nNOP\nAHEAD: NOP\n")[0x100:] == bytes([0x10, 0x01, 0, 0])


def test_forward_references_equ_and_expressions():
    source = "BASE EQU 8000H\nLD HL,BASE+10H\nLD A,HIGH BASE\nJP DONE\nDONE: HALT\n"
    assert _asm(source) == bytes([0x21, 0x10, 0x80, 0x3E, 0x80, 0xC3, 0x08, 0x00, 0x76])


def test_data_directives():
    assert _asm('DB "Hi",0\nDW 1234H\nDS 2,0FFH\n') == bytes(
        [0x48, 0x69, 0x00, 0x34, 0x12, 0xFF, 0xFF]
    )


def test_semicolons_in_strings_and_the_alternate_register_name():
    assert _asm("EX AF,AF'   ; swap\nDB ';'\n") == bytes([0x08, 0x3B])


def test_source_lines_map_addresses_to_line_numbers():
    result = Assembler("Zilog Z80").assemble("ORG 10H\nNOP\n\nLD A,1\n")
    assert [(line.address, line.line, line.bytes_) for line in result.lines] == [
        (0x10, 2, b"\x00"),
        (0x11, 4, b"\x3e\x01"),
    ]


@pytest.mark.parametrize(
    "source,message",
    [
        ("FROB A\n", "unknown instruction FROB"),
        ("LD (HL),(HL)\n", "cannot assemble"),
        ("LD A\n", "cannot assemble"),
        ("LD A,300\n", "does not fit in 8 bits"),
        ("LD HL,70000\n", "does not fit in 16 bits"),
        ("LD A,(IX+200)\n", "displacement 200 is out of range"),
        ("ORG 0\nJR 300\n", "out of range"),
        ("IM 3\n", "cannot assemble"),
        ("RST 7\n", "cannot assemble"),
        ("BIT 8,A\n", "cannot assemble"),
        ("JP NOWHERE\n", "undefined symbol NOWHERE"),
        ("X: NOP\nX: NOP\n", "duplicate label X"),
    ],
)
def test_errors_report_the_line_and_reason(source, message):
    with pytest.raises(AssemblyError, match=message) as error:
        _asm(source)
    assert error.value.line is not None
