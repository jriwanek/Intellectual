# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Unpack

from emulator.machines.intel8080 import Intel8080Machine
from emulator.testing import cpm_com
from emulator.testing.cpm_com import CPMResult, CPMRunOptions, run_com_image


@dataclass(frozen=True)
class Historical8080Program:
    """Metadata for a historically distributed 8080 validation program."""

    name: str
    filename: str
    description: str
    expected_output: tuple[str, ...]
    expected_instructions: int | None = None
    expected_cycles: int | None = None


# Historical CP/M CPU validation binaries sourced from:
# https://altairclone.com/downloads/cpu_tests/
HISTORICAL_8080_PROGRAMS = (
    Historical8080Program(
        "Microcosm CPU Diagnostic",
        "TST8080.COM",
        "1980 Microcosm Associates 8080/8085 CPU Diagnostic, normally run as a CP/M COM program.",
        ("MICROCOSM ASSOCIATES 8080/8085 CPU DIAGNOSTIC", "CPU IS OPERATIONAL"),
        651,
        4924,
    ),
    Historical8080Program(
        "8080 Preliminary Tests",
        "8080PRE.COM",
        "Frank Cringle's preliminary 8080 instruction test distributed as a CP/M COM program.",
        ("8080 Preliminary tests complete",),
        1061,
        7817,
    ),
    Historical8080Program(
        "Supersoft Diagnostics II",
        "CPUTEST.COM",
        "1981 Supersoft Associates Diagnostics II v1.2 CPU test.",
        ("DIAGNOSTICS II V1.2 - CPU TEST", "CPU TESTS OK"),
        None,
        255653383,
    ),
    Historical8080Program(
        "8080 Instruction Exerciser",
        "8080EXM.COM",
        "Frank Cringle / Ian Bartholomew 8080 instruction exerciser.",
        ("8080 instruction exerciser", "Tests complete"),
        None,
        None,
    ),
)


# The BDOS layer and COM loader are shared with the other MCS-80 harness (cpm_com).
# These names remain this module's public interface.
CPMBDOS = cpm_com.CPMBDOS
Historical8080Result = CPMResult
load_com = cpm_com.load_com


def run_com(
    image: bytes,
    *,
    name: str = "8080 COM program",
    clock_hz: int = 2_000_000,
    **options: Unpack[CPMRunOptions],
) -> Historical8080Result:
    """Execute a CP/M COM image on the 8080 core with the minimal BDOS environment.

    See ``emulator.testing.cpm_com.run_com_image`` for the options: partial results on the
    instruction limit, progress reporting, live output, T-state counting and
    checkpoint/resume.
    """
    machine = Intel8080Machine.create(clock_hz=clock_hz)
    return run_com_image(machine, image, name=name, **options)


def run_historical_directory(
    directory: str | Path,
    *,
    max_instructions: int = 100_000_000,
) -> dict[str, Historical8080Result]:
    """Run all available historical 8080 test binaries in a directory."""
    root = Path(directory)
    results: dict[str, Historical8080Result] = {}
    for program in HISTORICAL_8080_PROGRAMS:
        path = root / program.filename
        if not path.is_file():
            continue
        results[program.filename] = run_com(
            path.read_bytes(),
            name=program.name,
            max_instructions=max_instructions,
        )
    return results
