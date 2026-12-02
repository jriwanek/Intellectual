# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""scripts/run_com.py exit codes and scripts/exerciser_subset.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CPU_TESTS = Path(__file__).resolve().parents[1] / "cpu_tests"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_com = _load("run_com")
subset = _load("exerciser_subset")


def _print_and_exit(text: str) -> bytes:
    """MVI C,9 / LXI D,text / CALL 5 / JMP 0, followed by the text."""
    return bytes.fromhex("0e09 110b01 cd0500 c30000") + text.encode("ascii") + b"$"


def _fake_exerciser(names: list[str], table_offset: int = 0x3A, stride: int = 0x60) -> bytes:
    """An image with a pointer table and fixed-size groups carrying a name at +0x41."""
    first = 0x100 + 0x70
    image = bytearray(0x100 + stride * (len(names) + 2))
    addresses = [first + stride * i for i in range(len(names))]
    for slot, address in enumerate([*addresses, 0]):
        image[table_offset + 2 * slot] = address & 0xFF
        image[table_offset + 2 * slot + 1] = address >> 8
    for address, name in zip(addresses, names):
        start = address - 0x100 + 0x41
        image[start : start + len(name) + 1] = name.encode("ascii") + b"$"
    return bytes(image)


def _words(image: bytes, offset: int, count: int) -> list[int]:
    return [image[offset + 2 * i] | image[offset + 2 * i + 1] << 8 for i in range(count)]


def test_run_com_exits_zero_for_a_clean_program_and_one_for_a_reported_failure(tmp_path, capsys):
    clean, failing = tmp_path / "clean.com", tmp_path / "failing.com"
    clean.write_bytes(_print_and_exit("ALL GOOD"))
    failing.write_bytes(_print_and_exit("aluop nn  ERROR **** crc expected:1 found:2"))

    assert run_com.main([str(clean), "--progress", "0"]) == 0
    assert run_com.main([str(failing), "--progress", "0"]) == 1
    assert "FAILED: the program reported ['ERROR']" in capsys.readouterr().err


def test_run_com_exits_three_when_it_stops_at_the_instruction_limit(tmp_path):
    spin = tmp_path / "spin.com"
    spin.write_bytes(bytes.fromhex("c30001"))  # JMP 0100h

    assert run_com.main([str(spin), "--progress", "0", "--max-instructions", "1000"]) == 3


def test_find_table_and_group_names_in_a_synthetic_exerciser():
    names = ["dad <b,d,h,sp>", "aluop nn", "<daa,cma,stc,cmc>"]
    image = _fake_exerciser(names)

    offset, addresses = subset.find_table(image)

    assert offset == 0x3A and len(addresses) == 3
    assert [subset.group_name(image, address) for address in addresses] == names


def test_build_subset_keeps_the_selected_groups_in_table_order():
    image = _fake_exerciser(["one", "two", "three", "four"])
    originals = _words(image, 0x3A, 4)

    by_number = subset.build_subset(image, ["4", "2"])
    by_name = subset.build_subset(image, ["THR", "two"])

    assert _words(by_number, 0x3A, 3) == [originals[1], originals[3], 0]
    assert _words(by_name, 0x3A, 3) == [originals[1], originals[2], 0]
    assert len(by_number) == len(image)  # only the table changes
    differing = [i for i, (a, b) in enumerate(zip(image, by_number)) if a != b]
    assert all(0x3A <= i < 0x3A + 2 * 5 for i in differing)


def test_build_subset_rejects_unknown_selectors():
    image = _fake_exerciser(["one", "two", "three"])

    with pytest.raises(ValueError, match="out of range"):
        subset.build_subset(image, ["4"])
    with pytest.raises(ValueError, match="no group name contains 'missing'"):
        subset.build_subset(image, ["missing"])


def test_an_image_without_a_test_table_is_rejected():
    with pytest.raises(ValueError, match="no exerciser test table"):
        subset.find_table(bytes(range(256)) * 4)


@pytest.mark.skipif(not (CPU_TESTS / "8080EXM.COM").is_file(), reason="8080EXM.COM not present")
def test_real_8080exm_image_lists_its_25_groups_and_can_run_just_the_daa_group():
    image = (CPU_TESTS / "8080EXM.COM").read_bytes()

    offset, addresses = subset.find_table(image)
    names = [subset.group_name(image, address) for address in addresses]

    assert (offset, len(addresses)) == (0x3A, 25)
    assert names[3].startswith("<daa,cma,stc,cmc>")
    assert _words(subset.build_subset(image, ["daa"]), offset, 2) == [0x028E, 0]
