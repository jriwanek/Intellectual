# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.serial import (
    TELETYPE_PROFILES,
    ASR33SerialConsole,
    BaudotCodec,
    TeletypeTerminal,
    get_teletype_profile,
)
from emulator.devices.tape import PaperTapeReaderPunch


def test_teletype_profiles_cover_requested_models():
    assert set((
        "ASR-32", "ASR-33", "ASR-35", "ASR-37", "ASR-38", "ASR-42", "ASR-43", "ASR-43 BSR"
    )) <= set(TELETYPE_PROFILES)
    assert get_teletype_profile("ASR-32").code == "baudot"
    assert get_teletype_profile("ASR-42").code == "baudot"
    assert get_teletype_profile("ASR-43").code == "ascii"


def test_historical_baud_rate_options_are_profile_specific():
    expected = {
        "ASR-32": (45, 49.5, 75),
        "ASR-33": (66, 74, 82.5, 110),
        "ASR-35": (66, 74, 82.5, 110),
        "ASR-37": (110, 150),
        "ASR-38": (110,),
        "ASR-42": (45, 50, 56, 75, 100, 200, 225),
        "ASR-43": (110, 300),
        "ASR-43 BSR": (110, 200, 300, 600, 1200, 1800, 2400),
    }
    for model, rates in expected.items():
        assert get_teletype_profile(model).baud_rates == rates


def test_asr33_compatibility_name_remains_generic_terminal():
    console = ASR33SerialConsole()
    assert console.profile.model == "ASR-33"
    assert console.BAUD_RATE == 110
    console.receive_text("a\n")
    assert console.read_port(0) == ord("A")
    assert console.read_port(0) == 13


def test_baudot_codec_round_trip():
    codec = BaudotCodec()
    frames = []
    for char in "HELLO 123":
        frames.extend(codec.encode(char))
    decoder = BaudotCodec()
    decoded = "".join(decoder.decode(frame) for frame in frames)
    assert decoded == "HELLO 123"


def test_asr32_and_asr42_use_baudot_on_transmit():
    for model in ("ASR-32", "ASR-42"):
        console = TeletypeTerminal(model)
        console.write_port(console.output_port, ord("A"))
        frames = console.take_output()
        assert frames
        assert all(0 <= value < 32 for value in frames)


def test_asr43_basic_and_buffered_models_expose_distinct_baud_rates():
    basic = TeletypeTerminal("ASR-43")
    assert basic.profile.baud_rates == (110, 300)
    try:
        basic.configure(baud_rate=1200)
    except ValueError as exc:
        assert "not supported" in str(exc)
    else:
        raise AssertionError("basic Model 43 must reject buffered-only baud rates")
    assert basic.profile.model == "ASR-43"
    assert basic.BAUD_RATE == 110

    buffered = TeletypeTerminal("ASR-43 BSR")
    buffered.configure(baud_rate=1200)
    assert buffered.BAUD_RATE == 1200
    assert buffered.profile.baud_rates == (110, 200, 300, 600, 1200, 1800, 2400)
    assert buffered.profile.columns == 132
    assert not buffered.profile.reader
    assert not buffered.profile.punch


def test_fractional_baud_rates_are_selectable_and_survive_state_round_trip():
    console = TeletypeTerminal("ASR-32")
    console.configure(baud_rate=49.5)
    assert console.BAUD_RATE == 49.5
    assert abs(console.timing_ms_per_character - (7500.0 / 49.5)) < 0.001
    state = console.save_state()
    restored = TeletypeTerminal("ASR-33")
    restored.load_state(state)
    assert restored.profile.model == "ASR-32"
    assert restored.BAUD_RATE == 49.5

    ascii_terminal = TeletypeTerminal("ASR-33")
    ascii_terminal.configure(baud_rate=82.5)
    assert ascii_terminal.BAUD_RATE == 82.5


def test_asr37_defaults_to_its_standard_150_baud_speed():
    assert TeletypeTerminal("ASR-37").BAUD_RATE == 150


def test_asr42_defaults_to_its_documented_50_baud_speed():
    console = TeletypeTerminal("ASR-42")
    assert console.BAUD_RATE == 50
    assert console.timing_ms_per_character == 150.0


def test_generic_tape_reader_uses_profile_character_rate():
    console = TeletypeTerminal("ASR-43")
    tape = PaperTapeReaderPunch(console, clock_hz=300)
    tape.load_reader(b"ABC")
    console.reader_enabled = True
    tape.tick(10)
    assert console.pending_input() == 1
    assert console.read_port(console.input_port) == ord("A")
