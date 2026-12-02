# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Table-driven Zilog Z80 disassembler.

Output uses the syntax accepted by :class:`emulator.assembler.Assembler`
(Zilog mnemonics, hexadecimal with an ``H`` suffix).  Bytes that are not
instructions are shown as ``DB``: an ``ED`` opcode the core treats as a no-op
(``DB 0EDH,xxH``), and a ``DD`` or ``FD`` prefix that has no effect on the
instruction that follows it (``DB 0DDH``; the next instruction decodes on its
own).  Jump, call and direct-address operands use a symbol when one is given.
"""

from __future__ import annotations

from collections.abc import Sequence

from emulator.cpu.zilogz80.instructions import INSTRUCTIONS, Instruction

from .disassembler import DisassembledInstruction
from .formatting import hex_literal, small_literal

_ADDRESS_MNEMONICS = ("JP", "CALL")


class Z80Disassembler:
    """Disassembler for the Zilog Z80 family."""

    def __init__(self, memory: Sequence[int], address_mask: int = 0xFFFF) -> None:
        self.memory = memory
        self.address_mask = address_mask

    def _byte(self, address: int, offset: int) -> int:
        return self.memory[(address + offset) & self.address_mask] & 0xFF

    def _find(self, address: int) -> Instruction | None:
        first = self._byte(address, 0)
        if first in (0xDD, 0xFD):
            second = self._byte(address, 1)
            if second == 0xCB:
                return INSTRUCTIONS[((first, 0xCB), self._byte(address, 3))]
            return INSTRUCTIONS.get(((first,), second))
        if first == 0xED:
            return INSTRUCTIONS.get(((0xED,), self._byte(address, 1)))
        if first == 0xCB:
            return INSTRUCTIONS[((0xCB,), self._byte(address, 1))]
        return INSTRUCTIONS[((), first)]

    def decode(
        self, address: int, symbols: dict[int, str] | None = None
    ) -> DisassembledInstruction:
        address &= self.address_mask
        instruction = self._find(address)
        if instruction is None:
            first = self._byte(address, 0)
            if first == 0xED:
                data = bytes((first, self._byte(address, 1)))
                text = f"DB {hex_literal(data[0], 2)},{hex_literal(data[1], 2)}"
                return DisassembledInstruction(address, data, text, 2)
            return DisassembledInstruction(
                address, bytes([first]), f"DB {hex_literal(first, 2)}", 1
            )
        data = bytes(self._byte(address, i) for i in range(instruction.length))
        return DisassembledInstruction(
            address, data, self._text(instruction, data, address, symbols), instruction.length
        )

    def _text(
        self,
        instruction: Instruction,
        data: bytes,
        address: int,
        symbols: dict[int, str] | None,
    ) -> str:
        indexed_cb = len(instruction.prefix) == 2
        cursor = len(instruction.prefix) + (0 if indexed_cb else 1)
        operands = []
        for operand in instruction.operands:
            if operand.startswith("#"):
                value = int(operand[1:])
                operands.append(
                    hex_literal(value, 2) if instruction.mnemonic == "RST" else str(value)
                )
            elif operand == "n":
                operands.append(hex_literal(data[cursor], 2))
                cursor += 1
            elif operand == "(n)":
                operands.append(f"({hex_literal(data[cursor], 2)})")
                cursor += 1
            elif operand in ("nn", "(nn)"):
                word = data[cursor] | data[cursor + 1] << 8
                cursor += 2
                name = None
                if symbols and (operand == "(nn)" or instruction.mnemonic in _ADDRESS_MNEMONICS):
                    name = symbols.get(word)
                text = name if name is not None else hex_literal(word, 4)
                operands.append(f"({text})" if operand == "(nn)" else text)
            elif operand == "e":
                offset = data[cursor] - 256 if data[cursor] >= 128 else data[cursor]
                cursor += 1
                target = (address + instruction.length + offset) & self.address_mask
                name = symbols.get(target) if symbols else None
                operands.append(name if name is not None else hex_literal(target, 4))
            elif operand in ("(IX+d)", "(IY+d)"):
                displacement = data[cursor] - 256 if data[cursor] >= 128 else data[cursor]
                cursor += 1
                sign = "-" if displacement < 0 else "+"
                operands.append(f"({operand[1:3]}{sign}{small_literal(abs(displacement))})")
            else:
                operands.append(operand)
        return instruction.mnemonic + (" " + ",".join(operands) if operands else "")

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
