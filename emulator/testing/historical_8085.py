# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Unpack

from emulator.machines.intel8085 import Intel8085Machine
from emulator.testing import cpm_com
from emulator.testing.cpm_com import CPMResult, CPMRunOptions, run_com_image


@dataclass(frozen=True)
class Historical8085Program:
    """Metadata for historically distributed 8080/8085 CPU validation media."""

    name: str
    filename: str
    description: str
    expected_output: tuple[str, ...]
    expected_instructions: int | None = None
    expected_cycles: int | None = None


# These historical programs are explicitly 8080/8085-oriented or are commonly
# used as the shared instruction/CPU validation corpus, sourced from:
# https://altairclone.com/downloads/cpu_tests/
HISTORICAL_8085_PROGRAMS = (
    Historical8085Program(
        "Microcosm CPU Diagnostic",
        "TST8080.COM",
        "1980 Microcosm Associates 8080/8085 CPU Diagnostic, normally run as a CP/M COM program.",
        ("MICROCOSM ASSOCIATES 8080/8085 CPU DIAGNOSTIC", "CPU IS OPERATIONAL"),
        651,
        4924,
    ),
    Historical8085Program(
        "Supersoft Diagnostics II",
        "CPUTEST.COM",
        "1981 Supersoft Associates Diagnostics II v1.2 CPU test; "
        "part of the historical 8080/8085 validation corpus.",
        ("DIAGNOSTICS II V1.2 - CPU TEST", "CPU TESTS OK"),
        None,
        255653383,
    ),
    Historical8085Program(
        "8080/8085 CPU Exerciser",
        "8080EXM.COM",
        "Historical 8080/8085 CPU Exerciser by Ian Bartholomew and Frank Cringles.",
        ("8080 instruction exerciser", "Tests complete"),
        None,
        None,
    ),
)


# The BDOS layer and COM loader are shared with the other MCS-80 harness (cpm_com).
# These names remain this module's public interface.
CPMBDOS8085 = cpm_com.CPMBDOS
Historical8085Result = CPMResult
load_com = cpm_com.load_com


def run_com(
    image: bytes,
    *,
    name: str = "8085 COM program",
    clock_hz: int = 3_000_000,
    **options: Unpack[CPMRunOptions],
) -> Historical8085Result:
    """Execute an 8080/8085 CP/M COM image on the 8085 core.

    See ``emulator.testing.cpm_com.run_com_image`` for the options: partial results on the
    instruction limit, progress reporting, live output, T-state counting and
    checkpoint/resume.
    """
    machine = Intel8085Machine.create(clock_hz=clock_hz)
    return run_com_image(machine, image, name=name, **options)


def run_historical_directory(
    directory: str | Path,
    *,
    max_instructions: int = 100_000_000,
) -> dict[str, Historical8085Result]:
    """Run all available historical 8080/8085 test binaries in a directory."""
    root = Path(directory)
    results: dict[str, Historical8085Result] = {}
    for program in HISTORICAL_8085_PROGRAMS:
        path = root / program.filename
        if not path.is_file():
            continue
        results[program.filename] = run_com(
            path.read_bytes(),
            name=program.name,
            max_instructions=max_instructions,
        )
    return results
