# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations


def even_parity(value: int) -> int:
    """Return 1 when the low eight bits contain an even number of set bits."""
    return int((value & 0xFF).bit_count() % 2 == 0)


def sign_zero_parity(value: int) -> tuple[int, int, int]:
    """Return Intel 8-bit sign, zero, and parity flag values."""
    value &= 0xFF
    return (value >> 7) & 1, int(value == 0), even_parity(value)
