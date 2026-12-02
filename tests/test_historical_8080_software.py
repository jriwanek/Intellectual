# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import os
from pathlib import Path

import pytest

from emulator.testing.historical_8080 import (
    HISTORICAL_8080_PROGRAMS,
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
