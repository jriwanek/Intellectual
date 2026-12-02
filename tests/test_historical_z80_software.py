# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Z80 historical harness: the shared CP/M runner on the Z80 core, and the ZEXDOC/ZEXALL images."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

from emulator.machines.z80 import Z80CPMMachine
from emulator.testing.cpm_com import CPMInstructionLimit, CPMRun
from emulator.testing.historical_z80 import (
    HISTORICAL_Z80_PROGRAMS,
    run_com,
    run_historical_directory,
)

ROOT = Path(__file__).resolve().parents[1]
ZEXALL_DIR = ROOT / "cpu_tests" / "ZEXALL"
_HISTORICAL_ENV = os.environ.get("INTELLECTUAL_Z80_TEST_DIR")
HISTORICAL_DIR = Path(_HISTORICAL_ENV) if _HISTORICAL_ENV else None

# These opcodes mean the same on the 8080 and the Z80, so the programs from test_cpm_com apply:
# MVI C,9 / LXI D,0111h / CALL 5 / MVI B,5 / loop: DCR B / JNZ loop / JMP 0 / "HI$"
HELLO_LOOP = bytes.fromhex("0e09 111101 cd0500 0605 05 c20a01 c30000 484924")
# MVI C,2 / MVI E,'A' / CALL 5 / MVI B,0 / loop: DCR B / JNZ loop / JMP 0
PRINT_AND_SPIN = bytes.fromhex("0e02 1e41 cd0500 0600 05 c20901 c30000")

# The cheapest ZEXDOC/ZEXALL groups (a few seconds in total): ld (nn) forms and ld (ix+d),a.
QUICK_GROUPS = ["33", "34", "52", "66", "67"]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_names_both_exercisers_and_they_are_in_the_repository():
    assert [p.filename for p in HISTORICAL_Z80_PROGRAMS] == ["zexdoc.com", "zexall.com"]
    for program in HISTORICAL_Z80_PROGRAMS:
        assert program.expected_output == ("Z80 instruction exerciser", "Tests complete")
        assert (ZEXALL_DIR / program.filename).is_file()


def test_z80_run_com_reports_output_and_real_t_states():
    result = run_com(HELLO_LOOP)

    assert result.text == "HI" and result.terminated and result.instructions == 15
    # LD C,n 7 + LD DE,nn 10 + CALL 17 + LD B,n 7 + 5 x (DEC B 4 + JP NZ 10) + JP 10
    assert result.cycles == 121 and result.t_states is None


def test_z80_instruction_limit_keeps_the_partial_result():
    with pytest.raises(CPMInstructionLimit) as excinfo:
        run_com(PRINT_AND_SPIN, max_instructions=20)

    assert excinfo.value.result.limit_reached and excinfo.value.result.text == "A"


def test_z80_checkpoint_and_resume_match_an_uninterrupted_run(tmp_path):
    checkpoint = tmp_path / "z80.json"
    uninterrupted = run_com(PRINT_AND_SPIN)

    with pytest.raises(CPMInstructionLimit):
        run_com(
            PRINT_AND_SPIN, max_instructions=150, checkpoint_path=checkpoint, checkpoint_every=50
        )
    streamed: list[bytes] = []
    resumed = run_com(
        PRINT_AND_SPIN, checkpoint_path=checkpoint, resume=True, on_output=streamed.append
    )

    assert resumed == uninterrupted and streamed == []
    assert resumed.text == "A" and resumed.cycles > 0


def test_z80_has_no_instruction_table_for_the_mcs80_t_state_counter():
    with pytest.raises(ValueError, match="already counts T-states"):
        run_com(HELLO_LOOP, count_t_states=True)
    with pytest.raises(ValueError, match="already counts T-states"):
        CPMRun(Z80CPMMachine.create(), HELLO_LOOP, count_t_states=True)


def test_cli_runs_the_z80_and_rejects_mcs80_t_state_counting(tmp_path, capsys):
    cli = _load_script("run_com")
    program = tmp_path / "hello.com"
    program.write_bytes(HELLO_LOOP)

    assert cli.main([str(program), "--cpu", "z80", "--progress", "0"]) == 0
    assert "121 T-states" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main([str(program), "--cpu", "z80", "--t-states"])


@pytest.mark.parametrize("filename", ["zexdoc.com", "zexall.com"])
def test_exerciser_starts_and_prints_its_banner_and_first_group(filename):
    result = run_com(
        (ZEXALL_DIR / filename).read_bytes(), max_instructions=100_000, raise_on_limit=False
    )

    assert result.limit_reached
    assert result.text.startswith("Z80 instruction exerciser")
    assert "<adc,sbc> hl,<bc,de,hl,sp>" in result.text


@pytest.mark.parametrize("filename", ["zexdoc.com", "zexall.com"])
def test_quick_exerciser_groups_pass_against_their_own_crcs(filename):
    subset = _load_script("exerciser_subset")
    image = subset.build_subset((ZEXALL_DIR / filename).read_bytes(), QUICK_GROUPS)

    result = run_com(image, name=filename, max_instructions=20_000_000)

    lines = [line.strip() for line in result.text.replace("\r", "").split("\n")]
    group_lines = [line for line in lines if line.endswith(("OK", "ERROR"))]
    assert len(group_lines) == len(QUICK_GROUPS) and all(x.endswith("OK") for x in group_lines)
    assert "ERROR" not in result.text and lines[-1] == "Tests complete"


@pytest.mark.skipif(
    HISTORICAL_DIR is None or not HISTORICAL_DIR.is_dir(),
    reason="set INTELLECTUAL_Z80_TEST_DIR to run the complete ZEXDOC/ZEXALL exercisers",
)
def test_available_historical_z80_programs():
    # A complete run is billions of instructions (many hours): this is a manual check.
    assert HISTORICAL_DIR is not None
    results = run_historical_directory(HISTORICAL_DIR, max_instructions=100_000_000_000)

    for program in HISTORICAL_Z80_PROGRAMS:
        if program.filename in results:
            result = results[program.filename]
            assert all(text in result.text for text in program.expected_output)
            assert "ERROR" not in result.text
