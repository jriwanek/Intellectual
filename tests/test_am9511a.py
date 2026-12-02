# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.apu8231 import Am9511A, Intel8231A


def push_le(apu, value, width):
    for byte in int(value).to_bytes(width, "little", signed=False):
        apu.write_data(byte)


def read_be(apu, width):
    return int.from_bytes(bytes(apu.read_data() for _ in range(width)), "big")


def test_am9511a_is_the_amd_reference_name_for_8231a_behavior():
    assert issubclass(Am9511A, Intel8231A)
    assert Am9511A().name == "amd-am9511a"
    assert Am9511A().clock_hz == 3_000_000.0


def test_am9511a_command_encoding_matches_documented_formats():
    assert Am9511A._float_name(0x08) == "LOG"
    assert Am9511A._float_name(0x09) == "LN"
    assert Am9511A._float_name(0x0A) == "EXP"
    assert Am9511A._float_name(0x0B) == "PWR"
    assert Am9511A._double_name(0x0C) == "DADD"
    assert Am9511A._double_name(0x0F) == "DDIV"
    assert Am9511A._single_name(0x0C) == "SADD"
    assert Am9511A._single_name(0x0F) == "SDIV"


def test_am9511a_status_bit_positions_match_documentation():
    apu = Am9511A()
    push_le(apu, 1, 2)
    apu.write_command(0x74)
    apu.tick(22)
    assert apu.status & apu.STATUS_BUSY
    apu.tick(1)
    assert apu.status & apu.STATUS_SIGN
    assert not (apu.status & apu.STATUS_ZERO)
    assert apu.STATUS_SIGN == 0x20
    assert apu.STATUS_ZERO == 0x10


def test_am9511a_floating_point_format_uses_7_bit_exponent_and_24_bit_mantissa():
    assert Intel8231A.encode_float(2.0) == 0x02800000
    assert Intel8231A.encode_float(100.5) == 0x07C90000
    assert Intel8231A.decode_float(0x02800000) == 2.0
    assert abs(Intel8231A.decode_float(0x07C90000) - 100.5) < 1e-12
    assert Intel8231A.decode_float(Intel8231A.encode_float(-2.0)) == -2.0


def test_am9511a_floating_add_uses_reference_format():
    apu = Am9511A()
    push_le(apu, apu.encode_float(2.0), 4)
    push_le(apu, apu.encode_float(3.0), 4)
    apu.write_command(0x10)
    apu.tick(53)
    assert apu.busy
    apu.tick(1)
    assert not apu.busy
    assert apu.decode_float(read_be(apu, 4)) == 5.0
