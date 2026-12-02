# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Intel 8080 instruction metadata.

The table lists the documented 8080 instructions. Seven undocumented bytes
(08 10 18 20 28 30 38) execute as one-byte NOPs. Five additional undocumented
bytes alias JMP (CB), RET (D9), and CALL (DD ED FD). They are not listed;
disassemblers show them as data. The 8085 treats all twelve as one-byte NOPs.

Operand placeholders: ``d8`` (8-bit immediate), ``d16`` (16-bit immediate),
``a16`` (16-bit address), ``port`` (8-bit I/O port).  Any other operand is a
literal register, register pair, condition or restart number.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InstructionInfo:
    mnemonic: str
    operands: tuple[str, ...] = ()
    length: int = 1

    @property
    def text(self) -> str:
        """The instruction with operand placeholders, e.g. ``MVI A,d8``."""
        return self.mnemonic + (" " + ",".join(self.operands) if self.operands else "")


REGISTERS = ("B", "C", "D", "E", "H", "L", "M", "A")
PAIRS = ("B", "D", "H", "SP")
STACK_PAIRS = ("B", "D", "H", "PSW")
CONDITIONS = ("NZ", "Z", "NC", "C", "PO", "PE", "P", "M")
ALU = ("ADD", "ADC", "SUB", "SBB", "ANA", "XRA", "ORA", "CMP")

_LENGTH = {"d8": 2, "port": 2, "d16": 3, "a16": 3}


def _info(mnemonic: str, *operands: str) -> InstructionInfo:
    length = 1 + max((_LENGTH[op] - 1 for op in operands if op in _LENGTH), default=0)
    return InstructionInfo(mnemonic, operands, length)


def _build() -> dict[int, InstructionInfo]:
    table: dict[int, InstructionInfo] = {0x00: _info("NOP")}
    for i, pair in enumerate(PAIRS):
        table[0x01 | i << 4] = _info("LXI", pair, "d16")
        table[0x03 | i << 4] = _info("INX", pair)
        table[0x09 | i << 4] = _info("DAD", pair)
        table[0x0B | i << 4] = _info("DCX", pair)
    for i, pair in enumerate(("B", "D")):
        table[0x02 | i << 4] = _info("STAX", pair)
        table[0x0A | i << 4] = _info("LDAX", pair)
    for r, register in enumerate(REGISTERS):
        table[0x04 | r << 3] = _info("INR", register)
        table[0x05 | r << 3] = _info("DCR", register)
        table[0x06 | r << 3] = _info("MVI", register, "d8")
    table.update(
        {
            0x07: _info("RLC"),
            0x0F: _info("RRC"),
            0x17: _info("RAL"),
            0x1F: _info("RAR"),
            0x22: _info("SHLD", "a16"),
            0x27: _info("DAA"),
            0x2A: _info("LHLD", "a16"),
            0x2F: _info("CMA"),
            0x32: _info("STA", "a16"),
            0x37: _info("STC"),
            0x3A: _info("LDA", "a16"),
            0x3F: _info("CMC"),
        }
    )
    for opcode in range(0x40, 0x80):
        table[opcode] = (
            _info("HLT")
            if opcode == 0x76
            else _info("MOV", REGISTERS[opcode >> 3 & 7], REGISTERS[opcode & 7])
        )
    for opcode in range(0x80, 0xC0):
        table[opcode] = _info(ALU[opcode >> 3 & 7], REGISTERS[opcode & 7])
    for c, condition in enumerate(CONDITIONS):
        table[0xC0 | c << 3] = _info("R" + condition)
        table[0xC2 | c << 3] = _info("J" + condition, "a16")
        table[0xC4 | c << 3] = _info("C" + condition, "a16")
        table[0xC7 | c << 3] = _info("RST", str(c))
    for i, pair in enumerate(STACK_PAIRS):
        table[0xC1 | i << 4] = _info("POP", pair)
        table[0xC5 | i << 4] = _info("PUSH", pair)
    for opcode, name in (
        (0xC6, "ADI"),
        (0xCE, "ACI"),
        (0xD6, "SUI"),
        (0xDE, "SBI"),
        (0xE6, "ANI"),
        (0xEE, "XRI"),
        (0xF6, "ORI"),
        (0xFE, "CPI"),
    ):
        table[opcode] = _info(name, "d8")
    table.update(
        {
            0xC3: _info("JMP", "a16"),
            0xC9: _info("RET"),
            0xCD: _info("CALL", "a16"),
            0xD3: _info("OUT", "port"),
            0xDB: _info("IN", "port"),
            0xE3: _info("XTHL"),
            0xE9: _info("PCHL"),
            0xEB: _info("XCHG"),
            0xF3: _info("DI"),
            0xF9: _info("SPHL"),
            0xFB: _info("EI"),
        }
    )
    return table


INSTRUCTIONS: dict[int, InstructionInfo] = _build()

#: Undocumented MCS-80 opcode bytes; the 8085 treats all as one-byte NOPs.
#: The 8080 treats the first seven as NOPs and the final five as control-flow aliases.
UNDOCUMENTED = (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xCB, 0xD9, 0xDD, 0xED, 0xFD)
