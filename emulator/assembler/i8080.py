# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Intel 8080 and 8085 assemblers (Intel mnemonics)."""

from __future__ import annotations

from collections import defaultdict

from emulator.cpu.intel8080.instructions import INSTRUCTIONS as MCS80_INSTRUCTIONS
from emulator.cpu.intel8080.instructions import InstructionInfo
from emulator.cpu.intel8085.instructions import INSTRUCTIONS as MCS85_INSTRUCTIONS

from .common import Context, TableAssembler

_PLACEHOLDERS = {"d8", "port", "d16", "a16"}


class Assembler8080(TableAssembler):
    """Two-pass assembler for Intel 8080 source."""

    cpu_type = "Intel 8080"
    table: dict[int, InstructionInfo] = MCS80_INSTRUCTIONS

    def __init__(self) -> None:
        self._forms: dict[str, list[tuple[int, InstructionInfo]]] = defaultdict(list)
        for opcode, info in self.table.items():
            self._forms[info.mnemonic].append((opcode, info))

    def encode(self, mnemonic: str, operands: list[str], context: Context) -> bytes:
        forms = self._forms.get(mnemonic)
        if not forms:
            raise context.error(f"unknown instruction {mnemonic}")
        if mnemonic == "RST":
            if len(operands) != 1:
                raise context.error("RST requires a restart number 0-7")
            number = context.value(operands[0])
            if not 0 <= number <= 7:
                raise context.error(f"RST {number} is out of range (0-7)")
            return bytes([0xC7 | number << 3])
        for opcode, info in forms:
            if len(info.operands) != len(operands):
                continue
            if all(
                template in _PLACEHOLDERS or template.upper() == operand.upper()
                for template, operand in zip(info.operands, operands, strict=True)
            ):
                out = bytearray([opcode])
                for template, operand in zip(info.operands, operands, strict=True):
                    if template in ("d8", "port"):
                        out.append(context.byte(operand))
                    elif template in ("d16", "a16"):
                        word = context.word(operand)
                        out += bytes((word & 0xFF, word >> 8))
                return bytes(out)
        raise context.error(f"cannot assemble {mnemonic} {','.join(operands)}".strip())


class Assembler8085(Assembler8080):
    """Two-pass assembler for Intel 8085 source (adds RIM and SIM)."""

    cpu_type = "Intel 8085"
    table = MCS85_INSTRUCTIONS
