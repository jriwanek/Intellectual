# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Operand formatting shared by the disassemblers.

Numbers are written in the syntax the assemblers accept: hexadecimal with an
``H`` suffix, and a leading ``0`` when the first digit would be a letter.
"""

from __future__ import annotations


def hex_literal(value: int, digits: int) -> str:
    """Return *value* as a zero-padded hexadecimal literal such as ``42H`` or ``0AFH``."""
    text = f"{value:0{digits}X}"
    return ("0" + text if text[0] in "ABCDEF" else text) + "H"


def small_literal(value: int) -> str:
    """Return a 4-bit-or-smaller operand: decimal below 10, otherwise hexadecimal."""
    return str(value) if value < 10 else hex_literal(value, 1)
