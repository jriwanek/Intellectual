# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import json

import pytest

from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine
from emulator.testing import historical_8080, historical_8085
from emulator.testing.cpm_com import CPMInstructionLimit, CPMProgress, CPMRun

# MVI C,9 / LXI D,0111h / CALL 5 / MVI B,5 / loop: DCR B / JNZ loop / JMP 0 / "HI$"
HELLO_LOOP = bytes.fromhex("0e09 111101 cd0500 0605 05 c20a01 c30000 484924")

# MVI C,2 / MVI E,'A' / CALL 5 / MVI B,0 / loop: DCR B / JNZ loop / JMP 0
PRINT_AND_SPIN = bytes.fromhex("0e02 1e41 cd0500 0600 05 c20901 c30000")

HARNESSES = [
    pytest.param(historical_8080, Intel8080Machine, 126, id="8080"),
    pytest.param(historical_8085, Intel8085Machine, 119, id="8085"),
]


@pytest.mark.parametrize(("harness", "machine_class", "expected_t_states"), HARNESSES)
def test_run_com_reports_output_and_t_states_from_the_cpu_timing_table(
    harness, machine_class, expected_t_states
):
    result = harness.run_com(HELLO_LOOP, count_t_states=True)

    assert result.text == "HI"
    assert result.terminated and not result.limit_reached
    assert result.instructions == 15
    # The 8085 differs from the 8080 in CALL (18 vs 17), DCR (4 vs 5) and a not-taken JNZ (7).
    assert result.t_states == expected_t_states


def test_t_states_are_not_counted_unless_requested():
    assert historical_8080.run_com(HELLO_LOOP).t_states is None


def test_instruction_limit_raises_with_the_partial_result():
    with pytest.raises(CPMInstructionLimit, match="exceeded 20 instructions") as excinfo:
        historical_8080.run_com(PRINT_AND_SPIN, name="spin", max_instructions=20)

    assert isinstance(excinfo.value, TimeoutError)
    partial = excinfo.value.result
    assert partial.limit_reached and not partial.terminated
    assert partial.instructions == 20
    assert partial.text == "A"  # output captured before the limit is not lost


def test_instruction_limit_can_return_the_partial_result_instead():
    result = historical_8085.run_com(PRINT_AND_SPIN, max_instructions=20, raise_on_limit=False)

    assert result.limit_reached and not result.terminated
    assert (result.instructions, result.text) == (20, "A")


def test_a_run_that_ends_exactly_at_the_limit_is_not_a_timeout():
    full = historical_8080.run_com(HELLO_LOOP)

    result = historical_8080.run_com(HELLO_LOOP, max_instructions=full.instructions)

    assert result.terminated and not result.limit_reached


def test_progress_callback_reports_at_the_requested_interval():
    reports: list[CPMProgress] = []

    result = historical_8080.run_com(
        PRINT_AND_SPIN, progress=reports.append, progress_interval=100, count_t_states=True
    )

    assert [report.instructions for report in reports] == [100, 200, 300, 400, 500]
    assert all(report.output_bytes == 1 for report in reports)
    assert reports[-1].t_states is not None and reports[-1].t_states <= (result.t_states or 0)
    assert all(report.elapsed_seconds >= 0 for report in reports)


def test_console_output_can_be_streamed_while_the_program_runs():
    chunks: list[bytes] = []

    historical_8080.run_com(HELLO_LOOP, on_output=chunks.append)

    assert chunks == [b"HI"]


@pytest.mark.parametrize(("harness", "machine_class", "expected_t_states"), HARNESSES)
def test_checkpoint_and_resume_match_an_uninterrupted_run(
    tmp_path, harness, machine_class, expected_t_states
):
    checkpoint = tmp_path / "run.json"
    uninterrupted = harness.run_com(PRINT_AND_SPIN, count_t_states=True)

    with pytest.raises(CPMInstructionLimit):
        harness.run_com(
            PRINT_AND_SPIN,
            count_t_states=True,
            max_instructions=150,
            checkpoint_path=checkpoint,
            checkpoint_every=50,
        )
    assert checkpoint.is_file() and not (tmp_path / "run.json.tmp").exists()

    streamed: list[bytes] = []
    resumed = harness.run_com(
        PRINT_AND_SPIN,
        count_t_states=True,
        checkpoint_path=checkpoint,
        resume=True,
        on_output=streamed.append,
    )

    assert resumed == uninterrupted
    assert resumed.text == "A" and resumed.terminated
    # The "A" was printed before the checkpoint: it is restored, not executed again.
    assert streamed == []


def test_checkpoint_is_plain_json_that_records_the_run(tmp_path):
    checkpoint = tmp_path / "run.json"

    historical_8080.run_com(HELLO_LOOP, checkpoint_path=checkpoint)

    document = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert document["format"] == "intellectual-cpm-checkpoint"
    assert document["instructions"] == 15 and document["terminated"] is True
    assert document["machine_class"] == "Intel8080Machine"


def test_resuming_a_finished_checkpoint_returns_the_same_result(tmp_path):
    checkpoint = tmp_path / "run.json"
    first = historical_8080.run_com(HELLO_LOOP, checkpoint_path=checkpoint)

    assert historical_8080.run_com(HELLO_LOOP, checkpoint_path=checkpoint, resume=True) == first


def test_checkpoint_for_a_different_program_or_machine_is_rejected(tmp_path):
    checkpoint = tmp_path / "run.json"
    historical_8080.run_com(HELLO_LOOP, checkpoint_path=checkpoint)

    with pytest.raises(ValueError, match="different program"):
        CPMRun(Intel8080Machine.create(clock_hz=2_000_000), PRINT_AND_SPIN).load_checkpoint(
            checkpoint
        )
    with pytest.raises(ValueError, match="Intel8080Machine, not Intel8085Machine"):
        CPMRun(Intel8085Machine.create(clock_hz=3_000_000), HELLO_LOOP).load_checkpoint(checkpoint)
    with pytest.raises(ValueError, match="T-state counting"):
        CPMRun(
            Intel8080Machine.create(clock_hz=2_000_000), HELLO_LOOP, count_t_states=True
        ).load_checkpoint(checkpoint)


def test_a_file_that_is_not_a_checkpoint_is_rejected(tmp_path):
    other = tmp_path / "other.json"
    other.write_text('{"hello": 1}', encoding="utf-8")

    with pytest.raises(ValueError, match="not an Intellectual CP/M checkpoint"):
        CPMRun(Intel8080Machine.create(clock_hz=2_000_000), HELLO_LOOP).load_checkpoint(other)
