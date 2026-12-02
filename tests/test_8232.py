# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later


from emulator.devices.fpu8232 import Am9512, Am9512_1, Intel8232, Intel8232_8


def push_le(fpu, value, width):
    for byte in int(value).to_bytes(width, "little"):
        fpu.write_data(byte)


def read_be(fpu, width):
    return int.from_bytes(bytes(fpu.read_data() for _ in range(width)), "big")


def test_8232_identity_and_speed_grades():
    assert Intel8232().name == "intel-8232"
    assert Intel8232().clock_hz == 4_000_000.0
    assert Intel8232_8().clock_hz == 2_000_000.0


def test_8232_ieee_encodings():
    assert Intel8232.encode_single(1.0) == 0x3F800000
    assert Intel8232.encode_double(1.0) == 0x3FF0000000000000
    assert Intel8232.decode_single(0x3F800000) == 1.0
    assert Intel8232.decode_double(0x3FF0000000000000) == 1.0


def test_8232_single_add_and_stack_result():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_single(1.0), 4)
    push_le(fpu, Intel8232.encode_single(3.0), 4)
    fpu.write_command(0x01)
    assert fpu.busy
    fpu.tick(57)
    assert fpu.busy
    fpu.tick(1)
    assert not fpu.busy
    assert fpu.end
    assert Intel8232.decode_single(read_be(fpu, 4)) == 4.0


def test_8232_single_divide_by_zero_sets_divide_exception():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_single(3.0), 4)
    push_le(fpu, Intel8232.encode_single(0.0), 4)
    fpu.write_command(0x04)
    fpu.tick(228)
    assert fpu.status & fpu.STATUS_DIVIDE
    assert fpu.error
    assert Intel8232.decode_single(read_be(fpu, 4)) == 3.0


def test_8232_double_multiply_and_xch():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_double(2.0), 8)
    push_le(fpu, Intel8232.encode_double(4.0), 8)
    fpu.write_command(0x2B)
    fpu.tick(1748)
    assert Intel8232.decode_double(read_be(fpu, 8)) == 8.0

    push_le(fpu, Intel8232.encode_double(7.0), 8)
    fpu.write_command(0x2E)
    fpu.tick(40)
    assert Intel8232.decode_double(read_be(fpu, 8)) == 7.0


def test_8232_sre_end_and_service_acknowledge():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_single(2.0), 4)
    fpu.write_command(0x85)  # SRE + CHSS
    fpu.tick(10)
    assert fpu.end
    assert fpu.service_request
    fpu.service_acknowledge()
    assert not fpu.service_request
    assert Intel8232.decode_single(read_be(fpu, 4)) == -2.0


def test_8232_push_pop_and_exchange_follow_documented_stack_direction():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_single(1.0), 4)
    push_le(fpu, Intel8232.encode_single(2.0), 4)
    fpu.write_command(0x08)
    fpu.tick(26)
    assert Intel8232.decode_single(read_be(fpu, 4)) == 1.0
    assert Intel8232.decode_single(read_be(fpu, 4)) == 2.0


def test_8232_reset_clears_stack_status_and_outputs():
    fpu = Intel8232()
    push_le(fpu, Intel8232.encode_single(1.0), 4)
    fpu.write_command(0x01)
    fpu.reset()
    assert fpu.stack == []
    assert fpu.status_byte == 0
    assert not fpu.busy
    assert not fpu.end
    assert not fpu.service_request
    assert not fpu.error


def test_am9512_reference_name_and_speed_grades():
    assert issubclass(Am9512, Intel8232)
    assert Am9512().name == "amd-am9512"
    assert Am9512().clock_hz == 2_000_000.0
    assert Am9512_1().name == "amd-am9512-1"
    assert Am9512_1().clock_hz == 3_000_000.0


def test_am9512_reference_format_and_status_match_8232_class():
    assert Am9512.encode_single(1.0) == Intel8232.encode_single(1.0)
    assert Am9512.encode_double(1.0) == Intel8232.encode_double(1.0)
    assert Am9512.STATUS_BUSY == 0x80
    assert Am9512.STATUS_SIGN == 0x40
    assert Am9512.STATUS_ZERO == 0x20
    assert Am9512.STATUS_DIVIDE == 0x08
    assert Am9512.STATUS_UNDERFLOW == 0x04
    assert Am9512.STATUS_OVERFLOW == 0x02


def test_am9512_reference_arithmetic_uses_8232_command_set():
    fpu = Am9512()
    push_le(fpu, fpu.encode_single(2.0), 4)
    push_le(fpu, fpu.encode_single(5.0), 4)
    fpu.write_command(0x01)
    fpu.tick(58)
    assert fpu.end
    assert fpu.decode_single(read_be(fpu, 4)) == 7.0
