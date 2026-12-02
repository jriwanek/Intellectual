# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.wd2001 import WesternDigitalWD2001, WesternDigitalWD2002


def test_wd2001_known_des_vector() -> None:
    dev = WesternDigitalWD2001(clock_hz=500_000)
    dev.load_key(bytes.fromhex("133457799BBCDFF1"))
    dev.encrypt(bytes.fromhex("0123456789ABCDEF"))
    assert dev.busy_clocks == 98
    dev.tick(98)
    assert dev.read_output().hex().upper() == "85E813540F0AB405"


def test_wd2001_decrypts_and_has_documented_transfer_timing() -> None:
    dev = WesternDigitalWD2001(clock_hz=2_000_000)
    dev.load_key(bytes.fromhex("133457799BBCDFF1"))
    dev.decrypt_block(bytes.fromhex("85E813540F0AB405"))
    dev.tick(98)
    assert dev.read_output() == bytes.fromhex("0123456789ABCDEF")
    assert dev.transfer_time_seconds == 98 / 2_000_000


def test_wd2001_rejects_bad_key_parity() -> None:
    dev = WesternDigitalWD2001()
    dev.load_key(bytes(8))
    assert dev.key_parity_error
    try:
        dev.encrypt(bytes(8))
    except ValueError as exc:
        assert "parity" in str(exc)
    else:
        raise AssertionError("expected key parity failure")


def test_wd2002_preserves_dual_port_identity() -> None:
    dev = WesternDigitalWD2002()
    assert dev.dual_port
    assert dev.name == "wd2002"
