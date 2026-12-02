# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import json
import struct
import zipfile
from pathlib import Path

import pytest

from emulator.core.serialization import dumps_state, loads_state
from emulator.devices.cassette import MAGIC, VERSION, CassetteImage, CassetteProfile
from emulator.gui.session import ProjectFile, ProjectInfo


def test_state_json_is_deterministic_and_host_endian_independent():
    state = {
        "bytes": b"\x00\x01\x7f\xff",
        "nested": {"tuple": (1, 2, 3)},
        "numbers": [0, 0x12345678, -1],
    }
    encoded = dumps_state(state)
    assert encoded == dumps_state(state)
    assert loads_state(encoded) == state
    assert b"305419896" in encoded


def test_cassette_header_uses_explicit_little_endian_length(tmp_path: Path):
    image = CassetteImage(b"ABC", CassetteProfile())
    path = tmp_path / "test.cass"
    image.save(path)
    raw = path.read_bytes()
    assert raw.startswith(MAGIC)
    expected_header = json.dumps(
        {
            "version": VERSION,
            "profile": {
                "name": "KCS-300",
                "baud": 300,
                "mark_hz": 1200,
                "space_hz": 2400,
                "data_bits": 8,
                "stop_bits": 2,
            },
            "length": 3,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    assert raw[len(MAGIC) : len(MAGIC) + 2] == struct.pack("<H", len(expected_header))
    assert raw[-3:] == b"ABC"
    assert CassetteImage.load(path).data == b"ABC"


def test_cassette_rejects_unknown_version(tmp_path: Path):
    image = CassetteImage(b"A")
    path = tmp_path / "bad.cass"
    image.save(path)
    raw = bytearray(path.read_bytes())
    start = len(MAGIC) + 2
    header_len = struct.unpack_from("<H", raw, len(MAGIC))[0]
    header = json.loads(raw[start : start + header_len].decode())
    header["version"] = VERSION + 1
    encoded = json.dumps(header, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(MAGIC + struct.pack("<H", len(encoded)) + encoded + b"A")
    with pytest.raises(ValueError, match="unsupported cassette version"):
        CassetteImage.load(path)


def test_project_uses_portable_json_state_and_loads_it(tmp_path: Path):
    path = tmp_path / "test.reproj"
    info = ProjectInfo("Intel 4004", 1, 500_000, None, 0)
    state = {"value": 0x12345678, "bytes": b"\x00\xff"}
    ProjectFile.save(path, info=info, state=state, program=b"\x10\x20")
    with zipfile.ZipFile(path) as archive:
        assert "state.json" in archive.namelist()
        assert "state.pkl" not in archive.namelist()
    loaded_info, loaded_state, program = ProjectFile.load(path)
    assert loaded_info == info
    assert loaded_state == state
    assert program == b"\x10\x20"


def test_project_loads_legacy_pickle_state(tmp_path: Path):
    import pickle

    path = tmp_path / "legacy.reproj"
    info = {
        "format": "retro-emulator-project",
        "version": 1,
        "cpu_type": "Intel 4004",
        "ram_banks": 1,
        "clock_hz": 500000,
        "program_path": None,
        "load_address": 0,
        "has_program": False,
    }
    state = {"legacy": b"\xff"}
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("project.json", json.dumps(info))
        archive.writestr("state.pkl", pickle.dumps(state))
    _, loaded_state, _ = ProjectFile.load(path)
    assert loaded_state == state
