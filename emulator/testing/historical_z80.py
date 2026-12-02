# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Historical Z80 CP/M validation programs (the ZEXDOC and ZEXALL exercisers).

The harness is the same CP/M COM runner the 8080 and 8085 harnesses use (``cpm_com``) over
:class:`~emulator.machines.z80.Z80CPMMachine`. For the Z80 core ``result.cycles`` is a real
T-state count, because ``Z80.step()`` returns the instruction's T-states.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Unpack

from emulator.machines.z80 import Z80CPMMachine
from emulator.testing.cpm_com import CPMResult, CPMRunOptions, run_com_image


@dataclass(frozen=True)
class HistoricalZ80Program:
    """Metadata for a historically distributed Z80 validation program."""

    name: str
    filename: str
    description: str
    expected_output: tuple[str, ...]
    expected_instructions: int | None = None
    expected_cycles: int | None = None


# Frank D. Cringle's exercisers as released with YAZE-AG 2.51.3 (GPL v2), see
# https://github.com/superzazu/z80 and the ZEXALL distribution in cpu_tests/ZEXALL.
HISTORICAL_Z80_PROGRAMS = (
    HistoricalZ80Program(
        "ZEXDOC Z80 Instruction Exerciser",
        "zexdoc.com",
        "Z80 instruction exerciser checking only the documented flag bits.",
        ("Z80 instruction exerciser", "Tests complete"),
    ),
    HistoricalZ80Program(
        "ZEXALL Z80 Instruction Exerciser",
        "zexall.com",
        "Z80 instruction exerciser checking the documented and undocumented (X/Y) flag bits.",
        ("Z80 instruction exerciser", "Tests complete"),
    ),
)

HistoricalZ80Result = CPMResult


def run_com(
    image: bytes,
    *,
    name: str = "Z80 COM program",
    clock_hz: int = 4_000_000,
    **options: Unpack[CPMRunOptions],
) -> HistoricalZ80Result:
    """Execute a CP/M COM image on the Z80 core with the minimal BDOS environment.

    See ``emulator.testing.cpm_com.run_com_image`` for the options. A complete ZEXDOC or ZEXALL
    run is billions of instructions; ``scripts/exerciser_subset.py`` builds an image that runs
    only chosen groups.
    """
    machine = Z80CPMMachine.create(clock_hz=clock_hz)
    return run_com_image(machine, image, name=name, **options)


def run_historical_directory(
    directory: str | Path,
    *,
    max_instructions: int = 100_000_000,
) -> dict[str, HistoricalZ80Result]:
    """Run all available historical Z80 test binaries in a directory."""
    root = Path(directory)
    results: dict[str, HistoricalZ80Result] = {}
    for program in HISTORICAL_Z80_PROGRAMS:
        path = root / program.filename
        if not path.is_file():
            continue
        results[program.filename] = run_com(
            path.read_bytes(),
            name=program.name,
            max_instructions=max_instructions,
        )
    return results
