# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import os
from pathlib import Path

import pytest

from emulator.cpu.intel8080.timing import instruction_timing
from emulator.machines.intel8080 import Intel8080Machine
from emulator.testing.historical_8080 import (
    CPMBDOS,
    HISTORICAL_8080_PROGRAMS,
    load_com,
    run_com,
    run_historical_directory,
)

HISTORICAL_DIR = (
    Path(os.environ["INTELLECTUAL_8080_TEST_DIR"])
    if os.environ.get("INTELLECTUAL_8080_TEST_DIR")
    else None
)


def test_cpm_com_environment_supports_historical_console_calls():
    # LXI D,010Bh; MVI C,9; CALL 0005h; JMP 0000h; "HELLO$"
    program = bytes(
        (
            0x11,
            0x0B,
            0x01,
            0x0E,
            0x09,
            0xCD,
            0x05,
            0x00,
            0xC3,
            0x00,
            0x00,
            ord("H"),
            ord("E"),
            ord("L"),
            ord("L"),
            ord("O"),
            ord("$"),
        )
    )
    result = run_com(program, name="CP/M BDOS smoke")
    assert result.text == "HELLO"
    assert result.terminated
    assert result.unsupported_bdos == ()


def test_historical_8080_manifest_contains_reference_expectations():
    names = {entry.filename for entry in HISTORICAL_8080_PROGRAMS}
    assert names == {"TST8080.COM", "8080PRE.COM", "CPUTEST.COM", "8080EXM.COM"}
    assert (
        next(x for x in HISTORICAL_8080_PROGRAMS if x.filename == "TST8080.COM").expected_cycles
        == 4924
    )
    assert (
        next(
            x for x in HISTORICAL_8080_PROGRAMS if x.filename == "8080PRE.COM"
        ).expected_instructions
        == 1061
    )


@pytest.mark.skipif(
    HISTORICAL_DIR is None or not HISTORICAL_DIR.is_dir(),
    reason="set INTELLECTUAL_8080_TEST_DIR to the historical CPU-test directory",
)
def test_available_historical_8080_programs():
    results = run_historical_directory(HISTORICAL_DIR)
    assert results, "no historical 8080 test binaries found"
    for filename, result in results.items():
        reference = next(x for x in HISTORICAL_8080_PROGRAMS if x.filename == filename)
        for expected in reference.expected_output:
            assert expected in result.text
        assert result.unsupported_bdos == ()
        assert result.terminated


def _table_t_states(program: bytes) -> tuple[int, int, int]:
    """Run a COM program and return (instructions, summed table T-states, BDOS calls)."""
    machine = Intel8080Machine.create(clock_hz=2_000_000)
    load_com(machine, program)
    cpu = machine.cpu
    cpu.pc, cpu.sp = 0x0100, 0xF000
    bdos = CPMBDOS(machine)
    instructions = t_states = 0
    while instructions < 5_000_000:
        if bdos.service():
            continue
        if cpu.pc == 0:
            break
        opcode = machine.memory.read(cpu.pc)
        start = cpu.pc
        machine.step()
        instructions += 1
        timing = instruction_timing(opcode)
        if timing.conditional:
            length = 3 if (opcode & 0xC7) in (0xC2, 0xC4) else 1
            timing = instruction_timing(opcode, taken=cpu.pc != ((start + length) & 0xFFFF))
        t_states += timing.states
    return instructions, t_states, bdos.calls


@pytest.mark.skipif(
    HISTORICAL_DIR is None or not HISTORICAL_DIR.is_dir(),
    reason="set INTELLECTUAL_8080_TEST_DIR to the historical CPU-test directory",
)
@pytest.mark.parametrize("filename", ["TST8080.COM", "8080PRE.COM"])
def test_8080_timing_table_reproduces_reference_instruction_and_t_state_totals(filename):
    path = HISTORICAL_DIR / filename
    if not path.is_file():
        pytest.skip(f"{filename} is not in the historical CPU-test directory")
    reference = next(x for x in HISTORICAL_8080_PROGRAMS if x.filename == filename)
    instructions, t_states, bdos_calls = _table_t_states(path.read_bytes())
    # The reference counts also include the CP/M stub it executes: each BDOS call runs
    # IN A,0 and RET (2 instructions, 20 T-states), and the warm boot runs one OUT 0,A
    # (1 instruction, 10 T-states). This harness services BDOS directly instead.
    assert instructions + 2 * bdos_calls + 1 == reference.expected_instructions
    assert t_states + 20 * bdos_calls + 10 == reference.expected_cycles
