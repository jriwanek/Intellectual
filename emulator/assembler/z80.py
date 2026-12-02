# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Zilog Z80 assembler (Zilog mnemonics, including the undocumented forms)."""

from __future__ import annotations

import re
from collections import defaultdict

from emulator.cpu.zilogz80.instructions import INSTRUCTIONS, Instruction

from .common import Context, TableAssembler

_REGISTER_WORDS = {
    "A", "B", "C", "D", "E", "H", "L", "F", "I", "R",
    "AF", "AF'", "BC", "DE", "HL", "SP", "IX", "IY", "IXH", "IXL", "IYH", "IYL",
    "NZ", "Z", "NC", "PO", "PE", "P", "M",
}  # fmt: skip
_INDIRECT_REGISTERS = {"HL", "BC", "DE", "SP", "C"}
_INDEX = re.compile(r"(IX|IY)\s*(?:([+-].*))?", re.IGNORECASE)
_ALIASES = {"SL1": "SLL"}


def _wrapped(text: str) -> bool:
    """True if *text* is one parenthesised group, not ``(a)+(b)``."""
    if not (text.startswith("(") and text.endswith(")")):
        return False
    depth = 0
    for index, char in enumerate(text):
        depth += char == "("
        depth -= char == ")"
        if depth == 0 and index != len(text) - 1:
            return False
    return True


def _classify(text: str) -> tuple[str, str, str]:
    """Return ``(kind, register_or_inner, displacement)`` for an operand.

    *kind* is ``reg`` (a register word), ``index`` (``(IX+d)``), ``paren``
    (``(expression)``) or ``expr``.
    """
    stripped = text.strip()
    upper = stripped.upper().replace(" ", "")
    if upper in _REGISTER_WORDS:
        return "reg", upper, ""
    if _wrapped(stripped):
        inner = stripped[1:-1].strip()
        if inner.upper().replace(" ", "") in _INDIRECT_REGISTERS:
            return "reg", f"({inner.upper().replace(' ', '')})", ""
        match = _INDEX.fullmatch(inner)
        if match:
            return "index", match.group(1).upper(), match.group(2) or "0"
        return "paren", inner, ""
    return "expr", stripped, ""


class AssemblerZ80(TableAssembler):
    """Two-pass assembler for Zilog Z80 source."""

    cpu_type = "Zilog Z80"

    def __init__(self) -> None:
        self._forms: dict[str, list[Instruction]] = defaultdict(list)
        ordered = sorted(INSTRUCTIONS.values(), key=lambda i: (i.undocumented, i.prefix, i.opcode))
        for instruction in ordered:
            self._forms[instruction.mnemonic].append(instruction)

    def encode(self, mnemonic: str, operands: list[str], context: Context) -> bytes:
        mnemonic = _ALIASES.get(mnemonic, mnemonic)
        forms = self._forms.get(mnemonic)
        if not forms:
            raise context.error(f"unknown instruction {mnemonic}")
        shapes = [_classify(operand) for operand in operands]
        for instruction in forms:
            if len(instruction.operands) == len(operands) and all(
                self._matches(template, operand, shape, context)
                for template, operand, shape in zip(
                    instruction.operands, operands, shapes, strict=True
                )
            ):
                return self._emit(instruction, operands, shapes, context)
        raise context.error(f"cannot assemble {mnemonic} {','.join(operands)}".strip())

    @staticmethod
    def _matches(
        template: str, operand: str, shape: tuple[str, str, str], context: Context
    ) -> bool:
        kind, value, _ = shape
        if template.startswith("#"):
            return kind == "expr" and context.value(operand) == int(template[1:])
        if template in ("n", "nn", "e"):
            return kind == "expr"
        if template in ("(nn)", "(n)"):
            return kind == "paren"
        if template in ("(IX+d)", "(IY+d)"):
            return kind == "index" and value == template[1:3]
        return operand.upper().replace(" ", "") == template

    def _emit(
        self,
        instruction: Instruction,
        operands: list[str],
        shapes: list[tuple[str, str, str]],
        context: Context,
    ) -> bytes:
        out = bytearray(instruction.prefix)
        indexed_cb = len(instruction.prefix) == 2
        if not indexed_cb:
            out.append(instruction.opcode)
        for template, operand, shape in zip(instruction.operands, operands, shapes, strict=True):
            if template == "n":
                out.append(context.byte(operand))
            elif template == "nn":
                out += self._word(context.word(operand))
            elif template == "(nn)":
                out += self._word(context.word(shape[1]))
            elif template == "(n)":
                out.append(context.byte(shape[1]))
            elif template == "e":
                target = context.value(operand)
                offset = target - (context.pc + instruction.length)
                if context.final and not -128 <= offset <= 127:
                    raise context.error(f"relative jump target is out of range ({offset:+d})")
                out.append(offset & 0xFF)
            elif template in ("(IX+d)", "(IY+d)"):
                displacement = context.value(shape[2])
                if context.final and not -128 <= displacement <= 127:
                    raise context.error(f"displacement {displacement} is out of range")
                out.append(displacement & 0xFF)
        if indexed_cb:
            out.append(instruction.opcode)
        return bytes(out)

    @staticmethod
    def _word(value: int) -> bytes:
        return bytes((value & 0xFF, value >> 8))
