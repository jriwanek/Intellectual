# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import math

import pytest

from emulator.devices.apu8231 import Am9511A, Intel8231, Intel8231A
from emulator.devices.fpu8232 import Am9512, Am9512_1, Intel8232, Intel8232_8


def push_le(device, value, width):
    for byte in int(value).to_bytes(width, "little", signed=False):
        device.write_data(byte)


def read_be(device, width):
    return int.from_bytes(bytes(device.read_data() for _ in range(width)), "big")


def complete(device, command, cycles):
    device.write_command(command)
    assert device.busy
    if cycles > 1:
        device.tick(cycles - 1)
        assert device.busy
    device.tick(1)
    assert not device.busy
    assert device.end


@pytest.mark.parametrize(
    ("value", "encoded"),
    [
        (2.0, 0x02800000),
        (100.5, 0x07C90000),
        (-2.0, 0xFD800000),
        (0.0, 0x00000000),
    ],
)
def test_8231a_reference_float_encoding(value, encoded):
    assert Intel8231A.encode_float(value) == encoded
    assert Intel8231A.decode_float(encoded) == value


def test_8231a_reference_float_normalization_and_round_trip():
    for value in [0.5, 1.0, 1.5, 3.25, -0.5, -1.0, -12.75, 2.0**-20, 2.0**20]:
        encoded = Intel8231A.encode_float(value)
        if value > 0:
            assert encoded & 0x00800000
        assert math.isclose(Intel8231A.decode_float(encoded), value, rel_tol=2e-7, abs_tol=2e-12)


def test_8231a_fixed16_reference_add_subtract_and_carry():
    apu = Intel8231A()
    push_le(apu, 0x7FFF, 2)
    push_le(apu, 1, 2)
    complete(apu, 0x6C, 17)
    assert read_be(apu, 2) == 0x8000
    assert apu.status & apu.STATUS_CARRY

    push_le(apu, 3, 2)
    push_le(apu, 1, 2)
    complete(apu, 0x6D, 30)
    assert apu.decode_float(apu.encode_float(2)) == 2.0
    assert read_be(apu, 2) == 2
    assert not (apu.status & apu.STATUS_CARRY)


def test_8231a_fixed16_multiply_and_divide_match_signed_reference():
    apu = Intel8231A()
    push_le(apu, (-12) & 0xFFFF, 2)
    push_le(apu, 7, 2)
    complete(apu, 0x6E, 84)
    assert read_be(apu, 2) == ((-84) & 0xFFFF)

    push_le(apu, 17, 2)
    push_le(apu, (-3) & 0xFFFF, 2)
    complete(apu, 0x6F, 84)
    assert read_be(apu, 2) == ((-5) & 0xFFFF)


def test_8231a_divide_by_zero_reports_reference_error():
    apu = Intel8231A()
    push_le(apu, 7, 2)
    push_le(apu, 0, 2)
    complete(apu, 0x6F, 84)
    assert read_be(apu, 2) == 0
    assert apu.status_error == apu.ERROR_DIVIDE_ZERO


def test_8231a_pupi_and_unary_sqrt_reference_results():
    apu = Intel8231A()
    complete(apu, 0x1A, 16)
    assert math.isclose(apu.decode_float(read_be(apu, 4)), math.pi, rel_tol=2e-7)

    push_le(apu, apu.encode_float(9.0), 4)
    complete(apu, 0x01, 800)
    assert apu.decode_float(read_be(apu, 4)) == pytest.approx(3.0)


def test_8231a_conversion_round_trip_preserves_signed_integer():
    apu = Intel8231A()
    push_le(apu, (-1234) & 0xFFFF, 2)
    complete(apu, 0x1D, 98)
    encoded = read_be(apu, 4)
    assert apu.decode_float(encoded) == pytest.approx(-1234.0)

    push_le(apu, encoded, 4)
    complete(apu, 0x7F, 92)
    assert read_be(apu, 2) == ((-1234) & 0xFFFF)


def test_8231a_stack_order_and_exchange_are_reference_byte_ordered():
    apu = Intel8231A()
    push_le(apu, 0x12345678, 4)
    push_le(apu, 0xAABBCCDD, 4)
    complete(apu, 0x19, 26)
    assert read_be(apu, 4) == 0x12345678
    assert read_be(apu, 4) == 0xAABBCCDD


def test_am9511a_reference_identity_and_status_layout():
    apu = Am9511A()
    assert apu.name == "amd-am9511a"
    assert apu.clock_hz == 3_000_000.0
    assert apu.STATUS_BUSY == 0x80
    assert apu.STATUS_SIGN == 0x20
    assert apu.STATUS_ZERO == 0x10
    assert apu.STATUS_CARRY == 0x01


def test_8231_variants_keep_reference_arithmetic_but_historical_clocks():
    assert Intel8231().clock_hz == 3_000_000.0
    assert Intel8231A().clock_hz == 4_000_000.0
    assert Am9511A().clock_hz == 3_000_000.0
    assert issubclass(Am9511A, Intel8231A)


@pytest.mark.parametrize(
    ("command", "cycles"),
    [
        (0x01, 58),
        (0x02, 56),
        (0x03, 198),
        (0x04, 228),
        (0x05, 10),
        (0x06, 16),
        (0x07, 14),
        (0x08, 26),
        (0x29, 578),
        (0x2A, 578),
        (0x2B, 1748),
        (0x2C, 4560),
    ],
)
def test_8232_published_execution_periods(command, cycles):
    fpu = Intel8232()
    if command in {0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08}:
        push_le(fpu, Intel8232.encode_single(1.0), 4)
        if command in {0x01, 0x02, 0x03, 0x04, 0x08}:
            push_le(fpu, Intel8232.encode_single(2.0), 4)
    else:
        push_le(fpu, Intel8232.encode_double(1.0), 8)
        if command in {0x29, 0x2A, 0x2B, 0x2C}:
            push_le(fpu, Intel8232.encode_double(2.0), 8)
    fpu.write_command(command)
    fpu.tick(cycles - 1)
    assert fpu.busy
    fpu.tick(1)
    assert not fpu.busy
    assert fpu.end


def test_8232_published_single_precision_reference_vectors():
    vectors = [
        (0x01, 1.0, 1.0, 2.0),
        (0x02, 1.0, 1.0, 0.0),
        (0x03, 3.0, 1.5, 4.5),
        (0x04, 2.0, 1.0, 0.5),
    ]
    cycles = {0x01: 58, 0x02: 56, 0x03: 198, 0x04: 228}
    for command, top, next_value, expected in vectors:
        fpu = Intel8232()
        push_le(fpu, fpu.encode_single(next_value), 4)
        push_le(fpu, fpu.encode_single(top), 4)
        complete(fpu, command, cycles[command])
        assert fpu.decode_single(read_be(fpu, 4)) == pytest.approx(expected, rel=2e-6)


def test_8232_published_double_precision_reference_vectors():
    vectors = [
        (0x29, 1.0, 2.0, 3.0, 578),
        (0x2A, 1.0, 2.0, 1.0, 578),
        (0x2B, 1.5, 3.0, 4.5, 1748),
        (0x2C, 2.0, 4.0, 2.0, 4560),
    ]
    for command, top, next_value, expected, cycles in vectors:
        fpu = Intel8232()
        push_le(fpu, fpu.encode_double(next_value), 8)
        push_le(fpu, fpu.encode_double(top), 8)
        complete(fpu, command, cycles)
        assert fpu.decode_double(read_be(fpu, 8)) == pytest.approx(expected, rel=1e-12)


def test_8232_sign_zero_and_divide_status_are_independent_reference_bits():
    fpu = Intel8232()
    push_le(fpu, fpu.encode_single(1.0), 4)
    complete(fpu, 0x05, 10)
    assert fpu.status_byte & fpu.STATUS_SIGN
    assert not (fpu.status_byte & fpu.STATUS_ZERO)

    push_le(fpu, fpu.encode_single(3.0), 4)
    push_le(fpu, fpu.encode_single(0.0), 4)
    complete(fpu, 0x04, 228)
    assert fpu.status_byte & fpu.STATUS_DIVIDE
    assert fpu.error


def test_8232_reference_stack_transfers_and_exchange():
    fpu = Intel8232()
    push_le(fpu, fpu.encode_single(1.0), 4)
    complete(fpu, 0x06, 16)
    assert fpu.decode_single(read_be(fpu, 4)) == pytest.approx(1.0)

    push_le(fpu, fpu.encode_single(2.0), 4)
    complete(fpu, 0x08, 26)
    assert fpu.decode_single(read_be(fpu, 4)) == pytest.approx(1.0)
    assert fpu.decode_single(read_be(fpu, 4)) == pytest.approx(2.0)


def test_8232_reference_service_request_and_error_handshake():
    fpu = Intel8232()
    push_le(fpu, fpu.encode_single(1.0), 4)
    push_le(fpu, fpu.encode_single(1.0), 4)
    complete(fpu, 0x81, 58)
    assert fpu.service_request
    fpu.service_acknowledge()
    assert not fpu.service_request

    push_le(fpu, fpu.encode_single(3.0), 4)
    push_le(fpu, fpu.encode_single(0.0), 4)
    complete(fpu, 0x04, 228)
    assert fpu.error
    assert fpu.read_status() & fpu.STATUS_DIVIDE
    assert not fpu.error


def test_8232_reference_formats_and_speed_grades():
    assert Intel8232.encode_single(1.0) == 0x3F800000
    assert Intel8232.encode_double(1.0) == 0x3FF0000000000000
    assert Intel8232_8().clock_hz == 2_000_000.0
    assert Am9512().clock_hz == 2_000_000.0
    assert Am9512_1().clock_hz == 3_000_000.0
    assert issubclass(Am9512, Intel8232)


def test_8232_reset_is_reference_state_barrier():
    fpu = Intel8232()
    push_le(fpu, fpu.encode_single(1.0), 4)
    fpu.write_command(0x01)
    assert fpu.busy
    fpu.reset()
    assert fpu.stack == []
    assert not fpu.busy
    assert not fpu.end
    assert not fpu.service_request
    assert not fpu.error
    assert fpu.status_byte == 0
