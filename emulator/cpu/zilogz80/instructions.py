# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Zilog Z80 instruction metadata, generated from the opcode structure.

Every encodable form is keyed by ``(prefix, opcode)`` where *prefix* is a tuple
of prefix bytes: ``()``, ``(0xCB,)``, ``(0xED,)``, ``(0xDD,)``, ``(0xFD,)``,
``(0xDD, 0xCB)`` or ``(0xFD, 0xCB)``.

Operand placeholders: ``n`` (8-bit immediate), ``nn`` (16-bit immediate), ``e``
(relative jump target), ``(nn)`` (direct address), ``(n)`` (I/O port),
``(IX+d)`` / ``(IY+d)`` (indexed address) and ``#k`` (the number *k*, for bit
numbers, interrupt modes and restart vectors).  Any other operand is a literal
register, register pair, condition or indirect register.

Undocumented forms (``IXH``/``IXL``/``IYH``/``IYL`` operands, ``SLL``, the
register-copying ``DDCB``/``FDCB`` forms, ``IN F,(C)`` and ``OUT (C),0``) are
flagged ``undocumented``.  ``ED`` opcodes that are not listed, and ``DD``/``FD``
prefixes before opcodes with no indexed form, are not instructions of their own:
the core executes an unlisted ``ED xx`` as a two-byte no-operation and ignores
such a prefix.
"""

from __future__ import annotations

from dataclasses import dataclass

REGISTERS = ("B", "C", "D", "E", "H", "L", "(HL)", "A")
PAIRS = ("BC", "DE", "HL", "SP")
STACK_PAIRS = ("BC", "DE", "HL", "AF")
CONDITIONS = ("NZ", "Z", "NC", "C", "PO", "PE", "P", "M")
ROTATES = ("RLC", "RRC", "RL", "RR", "SLA", "SRA", "SLL", "SRL")
ACCUMULATOR_OPERATIONS = ("ADD", "ADC", "SUB", "SBC", "AND", "XOR", "OR", "CP")
INTERRUPT_MODES = (0, 0, 1, 2, 0, 0, 1, 2)

_SIZE = {"n": 1, "nn": 2, "e": 1, "(nn)": 2, "(n)": 1, "(IX+d)": 1, "(IY+d)": 1}


@dataclass(frozen=True, slots=True)
class Instruction:
    prefix: tuple[int, ...]
    opcode: int
    mnemonic: str
    operands: tuple[str, ...]
    length: int
    undocumented: bool = False

    @property
    def text(self) -> str:
        """The instruction with operand placeholders, e.g. ``LD A,(IX+d)``."""
        return self.mnemonic + (" " + ",".join(self.operands) if self.operands else "")


Key = tuple[tuple[int, ...], int]


def _make(
    prefix: tuple[int, ...],
    opcode: int,
    mnemonic: str,
    operands: tuple[str, ...] = (),
    *,
    undocumented: bool = False,
) -> Instruction:
    length = len(prefix) + 1 + sum(_SIZE.get(op, 0) for op in operands)
    return Instruction(prefix, opcode, mnemonic, operands, length, undocumented)


def _base() -> dict[Key, Instruction]:
    table: dict[Key, Instruction] = {}

    def add(opcode: int, mnemonic: str, *operands: str) -> None:
        table[((), opcode)] = _make((), opcode, mnemonic, operands)

    for opcode in range(256):
        x, y, z = opcode >> 6, opcode >> 3 & 7, opcode & 7
        p, q = y >> 1, y & 1
        if x == 0:
            if z == 0:
                if y == 0:
                    add(opcode, "NOP")
                elif y == 1:
                    add(opcode, "EX", "AF", "AF'")
                elif y == 2:
                    add(opcode, "DJNZ", "e")
                elif y == 3:
                    add(opcode, "JR", "e")
                else:
                    add(opcode, "JR", CONDITIONS[y - 4], "e")
            elif z == 1:
                if q == 0:
                    add(opcode, "LD", PAIRS[p], "nn")
                else:
                    add(opcode, "ADD", "HL", PAIRS[p])
            elif z == 2:
                loads = (("(BC)", "A"), ("(DE)", "A"), ("(nn)", "HL"), ("(nn)", "A"))[p]
                if q == 0:
                    add(opcode, "LD", *loads)
                else:
                    add(opcode, "LD", loads[1], loads[0])
            elif z == 3:
                add(opcode, "INC" if q == 0 else "DEC", PAIRS[p])
            elif z == 4:
                add(opcode, "INC", REGISTERS[y])
            elif z == 5:
                add(opcode, "DEC", REGISTERS[y])
            elif z == 6:
                add(opcode, "LD", REGISTERS[y], "n")
            else:
                add(opcode, ("RLCA", "RRCA", "RLA", "RRA", "DAA", "CPL", "SCF", "CCF")[y])
        elif x == 1:
            if y == 6 and z == 6:
                add(opcode, "HALT")
            else:
                add(opcode, "LD", REGISTERS[y], REGISTERS[z])
        elif x == 2:
            operation = ACCUMULATOR_OPERATIONS[y]
            if operation in ("ADD", "ADC", "SBC"):
                add(opcode, operation, "A", REGISTERS[z])
            else:
                add(opcode, operation, REGISTERS[z])
        else:
            if z == 0:
                add(opcode, "RET", CONDITIONS[y])
            elif z == 1:
                if q == 0:
                    add(opcode, "POP", STACK_PAIRS[p])
                else:
                    add(opcode, *(("RET",), ("EXX",), ("JP", "(HL)"), ("LD", "SP", "HL"))[p])
            elif z == 2:
                add(opcode, "JP", CONDITIONS[y], "nn")
            elif z == 3:
                if y == 0:
                    add(opcode, "JP", "nn")
                elif y == 2:
                    add(opcode, "OUT", "(n)", "A")
                elif y == 3:
                    add(opcode, "IN", "A", "(n)")
                elif y == 4:
                    add(opcode, "EX", "(SP)", "HL")
                elif y == 5:
                    add(opcode, "EX", "DE", "HL")
                elif y == 6:
                    add(opcode, "DI")
                elif y == 7:
                    add(opcode, "EI")
                # y == 1 is the CB prefix
            elif z == 4:
                add(opcode, "CALL", CONDITIONS[y], "nn")
            elif z == 5:
                if q == 0:
                    add(opcode, "PUSH", STACK_PAIRS[p])
                elif p == 0:
                    add(opcode, "CALL", "nn")
                # p == 1, 2, 3 are the DD, ED and FD prefixes
            elif z == 6:
                operation = ACCUMULATOR_OPERATIONS[y]
                if operation in ("ADD", "ADC", "SBC"):
                    add(opcode, operation, "A", "n")
                else:
                    add(opcode, operation, "n")
            else:
                add(opcode, "RST", f"#{y * 8}")
    return table


def _cb() -> dict[Key, Instruction]:
    table: dict[Key, Instruction] = {}
    for opcode in range(256):
        x, y, z = opcode >> 6, opcode >> 3 & 7, opcode & 7
        if x == 0:
            instruction = _make(
                (0xCB,), opcode, ROTATES[y], (REGISTERS[z],), undocumented=ROTATES[y] == "SLL"
            )
        else:
            name = ("BIT", "RES", "SET")[x - 1]
            instruction = _make((0xCB,), opcode, name, (f"#{y}", REGISTERS[z]))
        table[((0xCB,), opcode)] = instruction
    return table


def _ed() -> dict[Key, Instruction]:
    table: dict[Key, Instruction] = {}

    def add(opcode: int, mnemonic: str, *operands: str, undocumented: bool = False) -> None:
        table[((0xED,), opcode)] = _make(
            (0xED,), opcode, mnemonic, operands, undocumented=undocumented
        )

    for opcode in range(0x40, 0x80):
        y, z = opcode >> 3 & 7, opcode & 7
        p, q = y >> 1, y & 1
        if z == 0:
            if y == 6:
                add(opcode, "IN", "F", "(C)", undocumented=True)
            else:
                add(opcode, "IN", REGISTERS[y], "(C)")
        elif z == 1:
            if y == 6:
                add(opcode, "OUT", "(C)", "#0", undocumented=True)
            else:
                add(opcode, "OUT", "(C)", REGISTERS[y])
        elif z == 2:
            add(opcode, "SBC" if q == 0 else "ADC", "HL", PAIRS[p])
        elif z == 3:
            # ED 63 and ED 6B duplicate the unprefixed LD (nn),HL and LD HL,(nn).
            duplicate = opcode in (0x63, 0x6B)
            if q == 0:
                add(opcode, "LD", "(nn)", PAIRS[p], undocumented=duplicate)
            else:
                add(opcode, "LD", PAIRS[p], "(nn)", undocumented=duplicate)
        elif z == 4:
            add(opcode, "NEG", undocumented=opcode != 0x44)
        elif z == 5:
            add(opcode, "RETI" if y == 1 else "RETN", undocumented=opcode not in (0x45, 0x4D))
        elif z == 6:
            add(
                opcode,
                "IM",
                f"#{INTERRUPT_MODES[y]}",
                undocumented=opcode not in (0x46, 0x56, 0x5E),
            )
        else:
            if y < 6:
                names = (("LD", "I", "A"), ("LD", "R", "A"), ("LD", "A", "I"), ("LD", "A", "R"))
                if y < 4:
                    add(opcode, *names[y])
                else:
                    add(opcode, "RRD" if y == 4 else "RLD")
    block = (
        ("LDI", "LDD", "LDIR", "LDDR"),
        ("CPI", "CPD", "CPIR", "CPDR"),
        ("INI", "IND", "INIR", "INDR"),
        ("OUTI", "OUTD", "OTIR", "OTDR"),
    )
    for z in range(4):
        for y in range(4, 8):
            add(0x80 | y << 3 | z, block[z][y - 4])
    return table


def _substitute(instruction: Instruction, register: str) -> Instruction | None:
    """Return the DD/FD (IX/IY) form of a base instruction, or None if it has none."""
    prefix = (0xDD if register == "IX" else 0xFD,)
    operands = list(instruction.operands)
    mnemonic = instruction.mnemonic
    undocumented = False
    if mnemonic == "JP" and operands == ["(HL)"]:
        operands = [f"({register})"]
    elif mnemonic == "EX" and operands == ["DE", "HL"]:
        return None
    elif "(HL)" in operands:
        operands = [f"({register}+d)" if op == "(HL)" else op for op in operands]
    elif "H" in operands or "L" in operands:
        operands = [register + op if op in ("H", "L") else op for op in operands]
        undocumented = True
    elif "HL" in operands:
        operands = [register if op == "HL" else op for op in operands]
    else:
        return None
    return _make(prefix, instruction.opcode, mnemonic, tuple(operands), undocumented=undocumented)


def _indexed(base: dict[Key, Instruction]) -> dict[Key, Instruction]:
    table: dict[Key, Instruction] = {}
    for (prefix, opcode), instruction in base.items():
        for register in ("IX", "IY"):
            variant = _substitute(instruction, register)
            if variant is not None:
                table[(variant.prefix, opcode)] = variant
    return table


def _indexed_cb() -> dict[Key, Instruction]:
    table: dict[Key, Instruction] = {}
    for first, register in ((0xDD, "IX"), (0xFD, "IY")):
        prefix = (first, 0xCB)
        index = f"({register}+d)"
        for opcode in range(256):
            x, y, z = opcode >> 6, opcode >> 3 & 7, opcode & 7
            if x == 0:
                operands = (index,) if z == 6 else (index, REGISTERS[z])
                undocumented = z != 6 or ROTATES[y] == "SLL"
                instruction = _make(prefix, opcode, ROTATES[y], operands, undocumented=undocumented)
            elif x == 1:
                instruction = _make(prefix, opcode, "BIT", (f"#{y}", index), undocumented=z != 6)
            else:
                operands = (f"#{y}", index) if z == 6 else (f"#{y}", index, REGISTERS[z])
                instruction = _make(
                    prefix, opcode, ("RES", "SET")[x - 2], operands, undocumented=z != 6
                )
            table[(prefix, opcode)] = instruction
    return table


def _build() -> dict[Key, Instruction]:
    base = _base()
    table: dict[Key, Instruction] = {}
    table.update(base)
    table.update(_cb())
    table.update(_ed())
    table.update(_indexed(base))
    table.update(_indexed_cb())
    return table


INSTRUCTIONS: dict[Key, Instruction] = _build()

#: Opcodes that are prefixes rather than instructions.
PREFIXES = (0xCB, 0xDD, 0xED, 0xFD)
