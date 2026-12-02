# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Z80 DAA against the published algorithm, for every accumulator and flag byte.

ZEXALL's ``<daa,cpl,scf,ccf>`` group reported ``crc expected:6d2dd213 found:9655d023`` while the
core corrected a subtraction (N set) using only the H and C flags. The correction is chosen the
same way whether N is set or not (06h for a low digit above 9 or H, 60h for a value above 99h or
C); N only decides whether it is added or subtracted and how H is formed.
"""

from __future__ import annotations

import pytest

from emulator.machines.z80 import Z80CPMMachine

SIGN, ZERO, Y, HALF, X, PARITY, SUBTRACT, CARRY = 0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01
EVEN_PARITY = tuple(int(bin(value).count("1") % 2 == 0) for value in range(256))


def reference_daa(a: int, f: int) -> tuple[int, int]:
    """DAA as published in 'The Undocumented Z80 Documented' (section 4.7)."""
    subtract, half, carry = f & SUBTRACT, f & HALF, f & CARRY
    low = a & 0x0F
    correction = 0x06 if half or low > 9 else 0
    new_carry = carry
    if carry or a > 0x99:
        correction |= 0x60
        new_carry = CARRY
    if subtract:
        result = (a - correction) & 0xFF
        new_half = HALF if half and low < 6 else 0
    else:
        result = (a + correction) & 0xFF
        new_half = HALF if low > 9 else 0
    flags = (
        (result & (SIGN | Y | X))
        | (ZERO if result == 0 else 0)
        | (PARITY if EVEN_PARITY[result] else 0)
        | subtract
        | new_half
        | new_carry
    )
    return result, flags


def _daa(machine: Z80CPMMachine, a: int, f: int) -> tuple[int, int]:
    cpu = machine.cpu
    cpu.pc, cpu.a, cpu.f = 0x0100, a, f
    machine.step()
    return cpu.a, cpu.f


def _machine() -> Z80CPMMachine:
    machine = Z80CPMMachine.create(clock_hz=4_000_000)
    machine.memory.write(0x0100, 0x27)  # DAA
    return machine


@pytest.mark.parametrize(
    ("a", "f", "expected_a"),
    [
        (0x0A, SUBTRACT, 0x04),  # invalid low digit after a subtraction: still corrected by 06h
        (0x9A, SUBTRACT, 0x34),  # both digits invalid: corrected by 66h
        (0x15, SUBTRACT | HALF, 0x0F),  # H subtracts 06h
        (0x2A, 0x00, 0x30),  # after an addition 2Ah adjusts to 30h
    ],
)
def test_daa_corrects_subtractions_the_same_way_as_additions(a, f, expected_a):
    result_a, result_f = _daa(_machine(), a, f)

    assert result_a == expected_a
    assert (result_a, result_f) == reference_daa(a, f)


def test_daa_matches_the_published_algorithm_for_all_65536_inputs():
    machine = _machine()
    for a in range(256):
        for f in range(256):
            assert _daa(machine, a, f) == reference_daa(a, f), f"a={a:02x} f={f:02x}"
