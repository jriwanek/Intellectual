# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import math
from pathlib import Path

import pytest

from emulator.devices.cassette import (
    CASSETTE_PROFILES,
    CUTS_300,
    KCS_300,
    KCS_1200,
    TARBELL_1500,
    CassetteDrive,
    CassetteImage,
    CassetteProfile,
    get_cassette_profile,
)
from emulator.devices.serial import ASR33SerialConsole


def test_cassette_image_roundtrip(tmp_path: Path):
    image = CassetteImage(b"Hello\x00\xff", KCS_300)
    path = tmp_path / "test.cass"
    image.save(path)
    loaded = CassetteImage.load(path)
    assert loaded.data == image.data
    assert loaded.profile == image.profile


def test_raw_binary_import(tmp_path: Path):
    path = tmp_path / "raw.bin"
    path.write_bytes(b"ABC")
    assert CassetteImage.load(path).data == b"ABC"


def test_playback_is_clock_driven():
    console = ASR33SerialConsole()
    drive = CassetteDrive(console, clock_hz=300)
    drive.load_image(b"AB")
    drive.play()
    drive.tick(drive.bits_per_frame - 1)
    assert console.pending_input() == 0
    drive.tick(1)
    assert console.read_port(console.input_port) == ord("A")
    drive.tick(drive.bits_per_frame)
    assert console.read_port(console.input_port) == ord("B")
    assert drive.mode == "stopped"


def test_record_captures_transmitter():
    console = ASR33SerialConsole()
    drive = CassetteDrive(console)
    drive.record()
    console.write_port(console.output_port, ord("A"))
    console.write_port(console.output_port, ord("B"))
    assert bytes(drive.tape) == b"AB"
    assert drive.position == 2


def test_rewind_and_eject():
    console = ASR33SerialConsole()
    drive = CassetteDrive(console)
    drive.load_image(b"ABC")
    drive.play()
    drive.tick(math.ceil(drive.cycles_per_frame * 2))
    assert drive.position == 2
    drive.rewind()
    assert drive.position == 0
    drive.eject()
    assert drive.tape == bytearray()
    assert drive.mode == "stopped"


def test_wav_roundtrip(tmp_path: Path):
    console = ASR33SerialConsole()
    drive = CassetteDrive(console)
    drive.load_image(b"HELLO 123")
    path = tmp_path / "test.wav"
    drive.to_wav(path)
    decoded = CassetteDrive.from_wav(console, path)
    assert decoded.data == b"HELLO 123"


def test_custom_profile_roundtrip(tmp_path: Path):
    profile = CassetteProfile("test", 300, 1200, 2400, 8, 2)
    image = CassetteImage(b"XYZ", profile)
    path = tmp_path / "test.cass"
    image.save(path)
    loaded = CassetteImage.load(path)
    assert loaded.profile == profile


def test_invalid_clock():
    with pytest.raises(ValueError):
        CassetteDrive(ASR33SerialConsole(), clock_hz=0)


def test_historical_cassette_profiles_and_wav_roundtrip(tmp_path: Path):
    assert set(CASSETTE_PROFILES) == {"KCS-300", "KCS-1200", "CUTS-300", "TARBELL-1500"}
    assert get_cassette_profile("kcs-1200") == KCS_1200
    assert get_cassette_profile("cuts-300") == CUTS_300
    assert get_cassette_profile("tarbell-1500") == TARBELL_1500

    console = ASR33SerialConsole()
    for profile, sample in ((KCS_1200, b"FAST KCS"), (TARBELL_1500, b"TARBELL")):
        drive = CassetteDrive(console, profile=profile)
        drive.load_image(sample)
        wav_path = tmp_path / f"{profile.name}.wav"
        drive.to_wav(wav_path, sample_rate=48_000)
        decoded = CassetteDrive.from_wav(console, wav_path, profile=profile)
        assert decoded.data == sample
