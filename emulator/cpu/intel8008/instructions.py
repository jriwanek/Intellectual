# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InstructionInfo:
    opcode: int
    mnemonic: str
    length: int
    states: tuple[int, ...]
    flags: str = ""


def _table() -> list[InstructionInfo]:
    t = [InstructionInfo(i, "UNIMPLEMENTED", 1, ()) for i in range(256)]

    def set_(op, mnemonic, length=1, states=(5,), flags=""):
        t[op] = InstructionInfo(op, mnemonic, length, states, flags)

    # 00-3F: machine/control, immediate, rotate, RST and register inc/dec.
    set_(0x00, "HLT", 1, (4,))
    set_(0x01, "HLT", 1, (4,))
    set_(0x02, "RLC", 1, (5,), "C")
    set_(0x03, "RFC", 1, (3, 5))
    set_(0x04, "ADI", 2, (8,), "CZSP")
    set_(0x05, "RST 0", 1, (5,))
    set_(0x06, "LAI", 2, (8,))
    set_(0x07, "RET", 1, (5,))
    set_(0x08, "INB", 1, (5,), "ZSP")
    set_(0x09, "DCB", 1, (5,), "ZSP")
    set_(0x0A, "RRC", 1, (5,), "C")
    set_(0x0B, "RFZ", 1, (3, 5))
    set_(0x0C, "ACI", 2, (8,), "CZSP")
    set_(0x0D, "RST 1", 1, (5,))
    set_(0x0E, "LBI", 2, (8,))
    set_(0x0F, "RET", 1, (5,))
    set_(0x10, "INC B", 1, (5,), "ZSP")
    set_(0x11, "DEC B", 1, (5,), "ZSP")
    set_(0x12, "RAL", 1, (5,), "C")
    set_(0x13, "RFS", 1, (3, 5))
    set_(0x14, "SUI", 2, (8,), "CZSP")
    set_(0x15, "RST 2", 1, (5,))
    set_(0x16, "LCI", 2, (8,))
    set_(0x17, "RET", 1, (5,))
    set_(0x18, "IND", 1, (5,), "ZSP")
    set_(0x19, "DCD", 1, (5,), "ZSP")
    set_(0x1A, "RAR", 1, (5,), "C")
    set_(0x1B, "RFP", 1, (3, 5))
    set_(0x1C, "SBI", 2, (8,), "CZSP")
    set_(0x1D, "RST 3", 1, (5,))
    set_(0x1E, "LDI", 2, (8,))
    set_(0x1F, "RET", 1, (5,))
    set_(0x20, "INE", 1, (5,), "ZSP")
    set_(0x21, "DCE", 1, (5,), "ZSP")
    set_(0x22, "RESERVED", 1, ())
    set_(0x23, "RTC", 1, (3, 5))
    set_(0x24, "NDI", 2, (8,), "CZSP")
    set_(0x25, "RST 4", 1, (5,))
    set_(0x26, "LEI", 2, (8,))
    set_(0x27, "RET", 1, (5,))
    set_(0x28, "INH", 1, (5,), "ZSP")
    set_(0x29, "DCH", 1, (5,), "ZSP")
    set_(0x2A, "RESERVED", 1, ())
    set_(0x2B, "RTZ", 1, (3, 5))
    set_(0x2C, "XRI", 2, (8,), "CZSP")
    set_(0x2D, "RST 5", 1, (5,))
    set_(0x2E, "LHI", 2, (8,))
    set_(0x2F, "RET", 1, (5,))
    set_(0x30, "INL", 1, (5,), "ZSP")
    set_(0x31, "DCL", 1, (5,), "ZSP")
    set_(0x32, "RESERVED", 1, ())
    set_(0x33, "RTS", 1, (3, 5))
    set_(0x34, "ORI", 2, (8,), "CZSP")
    set_(0x35, "RST 6", 1, (5,))
    set_(0x36, "LLI", 2, (8,))
    set_(0x37, "RET", 1, (5,))
    set_(0x38, "RESERVED", 1, ())
    set_(0x39, "RESERVED", 1, ())
    set_(0x3A, "RESERVED", 1, ())
    set_(0x3B, "RTP", 1, (3, 5))
    set_(0x3C, "CPI", 2, (8,), "CZSP")
    set_(0x3D, "RST 7", 1, (5,))
    set_(0x3E, "LMI", 2, (9,))
    set_(0x3F, "RET", 1, (5,))

    # 40-7F: conditional/unconditional control plus I/O.
    conditions = [
        (0, "FC"),
        (2, "FZ"),
        (4, "FS"),
        (6, "FP"),
        (1, "TC"),
        (3, "TZ"),
        (5, "TS"),
        (7, "TP"),
    ]
    for base, (cond, name) in zip((0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70, 0x78), conditions):
        set_(base, f"J{name}", 3, (9, 11))
        set_(base + 2, f"C{name}", 3, (9, 11))
        set_(base + 4, "JMP", 3, (11,))
        set_(base + 6, "CAL", 3, (11,))
    for op in range(0x41, 0x50, 2):
        set_(op, f"INP {(op - 0x41) // 2}", 1, (8,))
    for op in range(0x51, 0x80, 2):
        set_(op, f"OUT {(op - 0x51) // 2 + 8}", 1, (6,))

    # 80-BF: ALU register/memory groups.
    alu = [
        (0x80, "AD"),
        (0x88, "AC"),
        (0x90, "SU"),
        (0x98, "SB"),
        (0xA0, "ND"),
        (0xA8, "XR"),
        (0xB0, "OR"),
        (0xB8, "CP"),
    ]
    for base, name in alu:
        for r in range(8):
            mnem = f"{name}M" if r == 7 else f"{name}{('A', 'B', 'C', 'D', 'E', 'H', 'L')[r]}"
            set_(base + r, mnem, 1, (8,) if r == 7 else (5,), "CZSP")

    # C0-FE: register/memory transfers. FF is another HLT encoding.
    names = ("A", "B", "C", "D", "E", "H", "L")
    for dst in range(7):
        for src in range(7):
            op = 0xC0 | (dst << 3) | src
            set_(op, f"L{names[dst]}{names[src]}", 1, (5,))
    for r in range(7):
        set_(0xC0 | (r << 3) | 7, f"L{names[r]}M", 1, (8,))
        set_(0xC0 | (7 << 3) | r, f"LM{names[r]}", 1, (7,))
    set_(0xFF, "HLT", 1, (4,))
    return t


INSTRUCTIONS = tuple(_table())


def instruction(opcode: int) -> InstructionInfo:
    return INSTRUCTIONS[opcode & 0xFF]
