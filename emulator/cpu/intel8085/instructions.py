# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Intel 8085 instruction metadata: the 8080 set plus RIM and SIM."""

from __future__ import annotations

from emulator.cpu.intel8080.instructions import INSTRUCTIONS as MCS80_INSTRUCTIONS
from emulator.cpu.intel8080.instructions import UNDOCUMENTED as MCS80_UNDOCUMENTED
from emulator.cpu.intel8080.instructions import InstructionInfo

#: Instructions that exist only on the 8085.
EXTENSIONS: dict[int, InstructionInfo] = {
    0x20: InstructionInfo("RIM"),
    0x30: InstructionInfo("SIM"),
}

INSTRUCTIONS: dict[int, InstructionInfo] = {**MCS80_INSTRUCTIONS, **EXTENSIONS}

#: Opcodes the 8085 core executes as undocumented one-byte no-operations.
UNDOCUMENTED = tuple(op for op in MCS80_UNDOCUMENTED if op not in EXTENSIONS)
