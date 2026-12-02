# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Intel 4040 instruction metadata.

The 4040 executes the complete 4004 instruction set and adds fourteen
single-word instructions in the 0000 0001 through 0000 1110 opcode range.
0000 1111 is unused.
"""

from __future__ import annotations

from emulator.cpu.intel4004.instructions import INSTRUCTIONS as MCS4_INSTRUCTIONS
from emulator.cpu.intel4004.instructions import InstructionInfo

#: Instructions that exist only on the 4040.
EXTENSIONS: dict[int, InstructionInfo] = {
    0x01: InstructionInfo("HLT"),
    0x02: InstructionInfo("BBS"),
    0x03: InstructionInfo("LCR"),
    0x04: InstructionInfo("OR4"),
    0x05: InstructionInfo("OR5"),
    0x06: InstructionInfo("AN6"),
    0x07: InstructionInfo("AN7"),
    0x08: InstructionInfo("DB0"),
    0x09: InstructionInfo("DB1"),
    0x0A: InstructionInfo("SB0"),
    0x0B: InstructionInfo("SB1"),
    0x0C: InstructionInfo("EIN"),
    0x0D: InstructionInfo("DIN"),
    0x0E: InstructionInfo("RPM"),
}

#: The full 4040 instruction table: every 4004 instruction plus the extensions.
INSTRUCTIONS: dict[int, InstructionInfo] = {**MCS4_INSTRUCTIONS, **EXTENSIONS}
