# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InstructionInfo:
    mnemonic: str
    length: int = 1
    cycles: int = 8


def _build():
    t = {0x00: InstructionInfo("NOP")}
    for c in range(16):
        t[0x10 | c] = InstructionInfo(f"JCN {c:X},", 2, 16)
    for p in range(8):
        t[0x20 | (p << 1)] = InstructionInfo(f"FIM P{p},#", 2, 16)
        t[0x21 | (p << 1)] = InstructionInfo(f"SRC P{p}")
        # FIN is a one-word opcode but consumes two complete instruction
        # cycles: the second cycle performs the indirect ROM fetch.
        t[0x30 | (p << 1)] = InstructionInfo(f"FIN P{p}", 1, 16)
        t[0x31 | (p << 1)] = InstructionInfo(f"JIN P{p}")
    for n in range(16):
        t[0x60 | n] = InstructionInfo(f"INC R{n:X}")
        t[0x70 | n] = InstructionInfo(f"ISZ R{n:X}", 2, 16)
        t[0x80 | n] = InstructionInfo(f"ADD R{n:X}")
        t[0x90 | n] = InstructionInfo(f"SUB R{n:X}")
        t[0xA0 | n] = InstructionInfo(f"LD R{n:X}")
        t[0xB0 | n] = InstructionInfo(f"XCH R{n:X}")
        t[0xC0 | n] = InstructionInfo(f"BBL {n:X}")
        t[0xD0 | n] = InstructionInfo(f"LDM {n:X}")
    for base, name in ((0x40, "JUN"), (0x50, "JMS")):
        for n in range(16):
            t[base | n] = InstructionInfo(name, 2, 16)
    names = [
        "WRM",
        "WMP",
        "WRR",
        "WPM",
        "WR0",
        "WR1",
        "WR2",
        "WR3",
        "SBM",
        "RDM",
        "RDR",
        "ADM",
        "RD0",
        "RD1",
        "RD2",
        "RD3",
        "CLB",
        "CLC",
        "IAC",
        "CMC",
        "CMA",
        "RAL",
        "RAR",
        "TCC",
        "DAC",
        "TCS",
        "STC",
        "DAA",
        "KBP",
        "DCL",
    ]
    for i, name in enumerate(names):
        t[0xE0 + i] = InstructionInfo(name)
    return t


INSTRUCTIONS = _build()
