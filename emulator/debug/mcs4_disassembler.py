# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Table-driven 4004 and 4040 disassemblers.

Operands are written in the syntax accepted by :class:`emulator.assembler.Assembler`,
so disassembled text can be assembled back to the same bytes: hexadecimal values
carry an ``H`` suffix (with a leading ``0`` when they would start with a letter),
registers are ``R0`` to ``RF`` and register pairs ``P0`` to ``P7``.  Bytes that are
not instructions are shown as ``DB``.
"""

from __future__ import annotations

from collections.abc import Sequence

from emulator.cpu.intel4004.instructions import INSTRUCTIONS as MCS4_INSTRUCTIONS
from emulator.cpu.intel4004.instructions import InstructionInfo
from emulator.cpu.intel4040.instructions import INSTRUCTIONS as MCS40_INSTRUCTIONS

from .disassembler import DisassembledInstruction
from .formatting import hex_literal, small_literal


class _MCS4Disassembler:
    """Shared decoder for the MCS-4 and MCS-40 instruction encodings."""

    #: Opcode table (opcode -> metadata); opcodes not in it are shown as ``DB``.
    table: dict[int, InstructionInfo] = MCS4_INSTRUCTIONS
    #: Default program-address mask.
    default_address_mask = 0xFFF

    def __init__(self, memory: Sequence[int], address_mask: int | None = None) -> None:
        self.memory = memory
        self.address_mask = self.default_address_mask if address_mask is None else address_mask

    def _branch_operand(self, target: int, raw: str, symbols: dict[int, str] | None) -> str:
        if symbols and target in symbols:
            return symbols[target]
        return raw

    def _page_target(self, address: int, operand: int) -> int:
        # JCN and ISZ stay within the page of the address that follows the
        # instruction, so an instruction in the last two bytes of a page
        # branches into the next page.
        bank = address & self.address_mask & ~0xFFF
        return bank | (((address + 2) & 0xF00) | operand)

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
        top, n = opcode & 0xF0, opcode & 0x0F
        if top == 0x10:
            target = self._page_target(address, data[1])
            operand = self._branch_operand(target, hex_literal(data[1], 2), symbols)
            text = f"JCN {small_literal(n)},{operand}"
        elif top == 0x20 and not n & 1:
            text = f"FIM P{n >> 1},{hex_literal(data[1], 2)}"
        elif top == 0x20:
            text = f"SRC P{n >> 1}"
        elif top == 0x30:
            text = f"{'JIN' if n & 1 else 'FIN'} P{n >> 1}"
        elif top in (0x40, 0x50):
            target = (address & ~0xFFF & self.address_mask) | (n << 8) | data[1]
            operand = self._branch_operand(target, hex_literal((n << 8) | data[1], 3), symbols)
            text = f"{'JUN' if top == 0x40 else 'JMS'} {operand}"
        elif top == 0x70:
            target = self._page_target(address, data[1])
            operand = self._branch_operand(target, hex_literal(data[1], 2), symbols)
            text = f"ISZ R{n:X},{operand}"
        elif top in (0x60, 0x80, 0x90, 0xA0, 0xB0):
            name = {0x60: "INC", 0x80: "ADD", 0x90: "SUB", 0xA0: "LD", 0xB0: "XCH"}[top]
            text = f"{name} R{n:X}"
        elif top in (0xC0, 0xD0):
            text = f"{'BBL' if top == 0xC0 else 'LDM'} {small_literal(n)}"
        else:
            text = info.mnemonic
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


class Intel4004Disassembler(_MCS4Disassembler):
    """Disassembler for the Intel 4004 (4 KiB of program address space)."""


class Intel4040Disassembler(_MCS4Disassembler):
    """Disassembler for the Intel 4040: the 4004 set plus its fourteen extensions.

    The 4040 addresses 8 KiB of program memory as two 4 KiB banks; ``JUN``,
    ``JMS`` and the page-relative branches stay within the bank of the
    instruction.
    """

    table = MCS40_INSTRUCTIONS
    default_address_mask = 0x1FFF
