# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Table-driven 8080 and 8085 disassemblers.

Operands use the syntax accepted by :class:`emulator.assembler.Assembler`:
hexadecimal values carry an ``H`` suffix.  Jump, call and direct-address
operands are replaced by a symbol when one is supplied for the address.  The
undocumented opcodes, which the cores execute as no-operations, are shown as
``DB``.
"""

from __future__ import annotations

from collections.abc import Sequence

from emulator.cpu.intel8080.instructions import INSTRUCTIONS as MCS80_INSTRUCTIONS
from emulator.cpu.intel8080.instructions import InstructionInfo
from emulator.cpu.intel8085.instructions import INSTRUCTIONS as MCS85_INSTRUCTIONS

from .disassembler import DisassembledInstruction
from .formatting import hex_literal


class _MCS80Disassembler:
    table: dict[int, InstructionInfo] = MCS80_INSTRUCTIONS

    def __init__(self, memory: Sequence[int], address_mask: int = 0xFFFF) -> None:
        self.memory = memory
        self.address_mask = address_mask

    def decode(
        self, address: int, symbols: dict[int, str] | None = None
    ) -> DisassembledInstruction:
        address &= self.address_mask
        opcode = self.memory[address] & 0xFF
        info = self.table.get(opcode)
        if info is None:
            return DisassembledInstruction(
                address, bytes([opcode]), f"DB {hex_literal(opcode, 2)}", 1
            )
        data = bytes(
            self.memory[(address + i) & self.address_mask] & 0xFF for i in range(info.length)
        )
        operands = []
        for operand in info.operands:
            if operand in ("d8", "port"):
                operands.append(hex_literal(data[1], 2))
            elif operand == "d16":
                operands.append(hex_literal(data[1] | data[2] << 8, 4))
            elif operand == "a16":
                target = data[1] | data[2] << 8
                name = symbols.get(target) if symbols else None
                operands.append(name if name is not None else hex_literal(target, 4))
            else:
                operands.append(operand)
        text = info.mnemonic + (" " + ",".join(operands) if operands else "")
        return DisassembledInstruction(address, data, text, info.length)

    def window(
        self, center: int, before: int = 8, after: int = 8, symbols: dict[int, str] | None = None
    ) -> list[DisassembledInstruction]:
        result: list[DisassembledInstruction] = []
        address = (center - before) & self.address_mask
        for _ in range(before + after + 1):
            insn = self.decode(address, symbols)
            result.append(insn)
            address = (address + max(1, insn.length)) & self.address_mask
        return result


class Intel8080Disassembler(_MCS80Disassembler):
    """Disassembler for the Intel 8080."""


class Intel8085Disassembler(_MCS80Disassembler):
    """Disassembler for the Intel 8085 (the 8080 set plus RIM and SIM)."""

    table = MCS85_INSTRUCTIONS
