# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.assembler import Assembler, AssemblyError


def test_4004_labels_org_and_db():
    result = Assembler("Intel 4004").assemble("ORG 100H\nSTART: LDM 5\nJUN START\nDB 0AAH\n")
    assert result.symbols["START"] == 0x100
    assert result.program[0x100:0x104] == bytes([0xD5, 0x41, 0x00, 0xAA])


def test_4004_fim_and_isz():
    result = Assembler("Intel 4004").assemble("FIM P2,#34H\nISZ R3,80H\n")
    assert result.program == bytes([0x24, 0x34, 0x73, 0x80])


def test_4040_specific_instructions():
    result = Assembler("Intel 4040").assemble("HLT\nBBS\nEIN\nRPM\n")
    assert result.program == bytes([0x01, 0x02, 0x0C, 0x0E])


def test_8008_immediate_and_branch_label():
    result = Assembler("Intel 8008").assemble("START: LAI 42H\nADI 1\nJMP START\n")
    assert result.program == bytes([0x06, 0x42, 0x04, 0x01, 0x44, 0x00, 0x00])
    assert result.symbols["START"] == 0


def test_8008_allows_14_bit_branch_target():
    result = Assembler("Intel 8008").assemble("ORG 3FF0H\nJMP 3FF0H\n")
    assert result.program[-3:] == bytes([0x44, 0xF0, 0x3F])
    assert result.lines[0].address == 0x3FF0


def test_assembler_reports_source_line():
    with pytest.raises(AssemblyError, match=r"line 2"):
        Assembler("Intel 8008").assemble("HLT\nNOPE\n")


def test_duplicate_label_rejected():
    with pytest.raises(AssemblyError, match="duplicate label"):
        Assembler("Intel 4004").assemble("X: NOP\nX: NOP\n")


def test_4004_register_operands_accept_hexadecimal_names():
    result = Assembler("Intel 4004").assemble("INC RA\nLD RF\nISZ RB,80H\nXCH R9\nADD R10\n")
    assert result.program == bytes([0x6A, 0xAF, 0x7B, 0x80, 0xB9, 0x8A])


def test_4040_extension_instructions_assemble_to_their_opcodes():
    names = "HLT BBS LCR OR4 OR5 AN6 AN7 DB0 DB1 SB0 SB1 EIN DIN RPM".split()
    result = Assembler("Intel 4040").assemble("\n".join(names) + "\n")
    assert result.program == bytes(range(0x01, 0x0F))
    with pytest.raises(AssemblyError):
        Assembler("Intel 4004").assemble("HLT\n")


def test_4004_jcn_and_isz_accept_labels_on_any_page():
    source = "ORG 100H\nLOOP: NOP\nJCN 8,LOOP\nISZ R3,LOOP\nORG 1F0H\nJCN 8,LOOP\nNOP\n"
    result = Assembler("Intel 4004").assemble(source)
    assert result.symbols["LOOP"] == 0x100
    assert result.program[0x101:0x105] == bytes([0x18, 0x00, 0x73, 0x00])
    assert result.program[0x1F0:0x1F2] == bytes([0x18, 0x00])


def test_4004_jcn_label_in_another_page_is_rejected():
    source = "ORG 100H\nFAR: NOP\nORG 300H\nJCN 8,FAR\n"
    with pytest.raises(AssemblyError, match="not in the page"):
        Assembler("Intel 4004").assemble(source)


def test_4004_jcn_in_the_last_bytes_of_a_page_targets_the_next_page():
    source = "ORG 0FEH\nJCN 8,NEXT\nNEXT: NOP\n"
    result = Assembler("Intel 4004").assemble(source)
    assert result.symbols["NEXT"] == 0x100
    assert result.program[0xFE:0x100] == bytes([0x18, 0x00])


def test_4004_small_values_remain_page_offsets():
    result = Assembler("Intel 4004").assemble("ORG 300H\nJCN 8,40H\n")
    assert result.program[0x300:0x302] == bytes([0x18, 0x40])


def test_4040_jun_label_in_the_second_bank_assembles_within_that_bank():
    result = Assembler("Intel 4040").assemble("ORG 1010H\nHERE: JUN HERE\n")
    assert result.program[0x1010:0x1012] == bytes([0x40 | 0x00, 0x10])
    with pytest.raises(AssemblyError, match="bank"):
        Assembler("Intel 4040").assemble("ORG 10H\nJUN 1123H\n")



def test_8008_rst_operand_encodes_restart_vector():
    result = Assembler("Intel 8008").assemble("RST 5\n")
    assert result.program == bytes([0x2D])

    for number in range(8):
        result = Assembler("Intel 8008").assemble(f"RST {number}\n")
        assert result.program == bytes([0x05 | (number << 3)])


def test_8008_rst_rejects_invalid_restart_number():
    with pytest.raises(AssemblyError, match="RST requires a restart number"):
        Assembler("Intel 8008").assemble("RST\n")
    with pytest.raises(AssemblyError, match="exceeds 7"):
        Assembler("Intel 8008").assemble("RST 8\n")



@pytest.mark.parametrize("cpu_type", ["Intel 4004", "Intel 4040"])
@pytest.mark.parametrize(
    ("pair", "opcode"),
    [("R0", 0x20), ("R2", 0x22), ("R4", 0x24), ("RC", 0x2C), ("RE", 0x2E)],
)
def test_mcs4_fim_accepts_even_register_as_pair_alias(cpu_type, pair, opcode):
    result = Assembler(cpu_type).assemble(f"FIM {pair},#3FH\n")
    assert result.program == bytes([opcode, 0x3F])


@pytest.mark.parametrize("cpu_type", ["Intel 4004", "Intel 4040"])
@pytest.mark.parametrize("pair", ["R1", "R3", "RD", "RF"])
def test_mcs4_fim_rejects_odd_register_pair_alias(cpu_type, pair):
    with pytest.raises(AssemblyError, match="invalid register pair"):
        Assembler(cpu_type).assemble(f"FIM {pair},#3FH\n")
