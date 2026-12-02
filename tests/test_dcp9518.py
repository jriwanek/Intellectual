# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices import Am9518, AmZ8068


def test_am9518_des_vector_and_three_ports() -> None:
    dev = Am9518()
    dev.load_key(bytes.fromhex("133457799BBCDFF1"))
    dev.encrypt(bytes.fromhex("0123456789ABCDEF"))
    assert dev.busy_clocks == 8
    dev.tick(8)
    assert dev.read_output() == bytes.fromhex("85E813540F0AB405")
    assert dev.master_port[-8:] == bytes.fromhex("0123456789ABCDEF")
    assert dev.slave_port[-8:] == bytes.fromhex("85E813540F0AB405")
    assert dev.key_port[-8:] == bytes.fromhex("133457799BBCDFF1")


def test_am9518_cbc_round_trip() -> None:
    key = bytes.fromhex("133457799BBCDFF1")
    iv = bytes.fromhex("1234567890ABCDEF")
    plain = bytes.fromhex("0123456789ABCDEF")
    enc = Am9518()
    enc.set_mode("CBC")
    enc.load_key(key)
    enc.set_initialization_vector(iv)
    enc.encrypt(plain)
    enc.tick(8)
    cipher = enc.read_output()
    dec = Am9518()
    dec.set_mode("CBC")
    dec.load_key(key, register="decrypt")
    dec.set_initialization_vector(iv)
    dec.decrypt_block(cipher)
    dec.tick(8)
    assert dec.read_output() == plain


def test_am9518_rejects_bad_parity_and_preserves_z8068_identity() -> None:
    dev = Am9518()
    try:
        dev.load_key(bytes(8))
    except ValueError:
        pass
    else:
        raise AssertionError("expected key parity failure")
    assert dev.key_parity_error
    assert AmZ8068().name == "amz8068"
    assert AmZ8068().CLOCK_HZ == 4_000_000.0


def test_am9518_cfb_8bit_feedback_round_trip() -> None:
    key = bytes.fromhex("133457799BBCDFF1")
    iv = bytes.fromhex("1234567890ABCDEF")
    plain = b"ABCDEFGH"
    enc = Am9518()
    enc.set_mode("CFB")
    enc.load_key(key)
    enc.set_initialization_vector(iv)
    enc.encrypt(plain)
    enc.tick(8)
    cipher = enc.read_output()
    dec = Am9518()
    dec.set_mode("CFB")
    dec.load_key(key, register="decrypt")
    dec.set_initialization_vector(iv)
    dec.decrypt_block(cipher)
    dec.tick(8)
    assert dec.read_output() == plain
