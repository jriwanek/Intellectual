# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.apu8231 import Intel8231A


def push_le(apu, value, width):
    for byte in int(value).to_bytes(width, "little", signed=False):
        apu.write_data(byte)


def read_be(apu, width):
    return int.from_bytes(bytes(apu.read_data() for _ in range(width)), "big")


def test_8231a_floating_add_and_execution_busy():
    apu = Intel8231A()
    push_le(apu, apu.encode_float(2.0), 4)
    push_le(apu, apu.encode_float(3.0), 4)
    apu.write_command(0x10)
    assert apu.busy
    assert not apu.ready
    apu.tick(53)
    assert apu.busy
    apu.tick(1)
    assert not apu.busy
    assert apu.end
    result = apu.decode_float(read_be(apu, 4))
    assert abs(result - 5.0) < 1e-6


def test_8231a_single_fixed_add_and_status():
    apu = Intel8231A()
    push_le(apu, 2, 2)
    push_le(apu, 3, 2)
    apu.write_command(0x6C)
    apu.tick(17)
    assert read_be(apu, 2) == 5
    assert apu.read_status() & apu.STATUS_ZERO == 0
    assert apu.status_error == apu.ERROR_NONE


def test_8231a_stack_push_pop_and_byte_order():
    apu = Intel8231A()
    push_le(apu, 0x12345678, 4)
    assert [apu.read_data() for _ in range(4)] == [0x12, 0x34, 0x56, 0x78]
    assert [apu.read_data() for _ in range(4)] == [0x12, 0x34, 0x56, 0x78]


def test_8231a_pi_push_and_service_request():
    apu = Intel8231A()
    apu.write_command(0x9A)
    apu.tick(16)
    assert apu.service_request
    assert apu.end
    result = apu.decode_float(read_be(apu, 4))
    assert abs(result - 3.14159265) < 1e-5
    apu.service_acknowledge()
    assert not apu.service_request


def test_8231a_reset_preserves_stack_and_command_but_clears_execution_state():
    apu = Intel8231A()
    push_le(apu, 0x12345678, 4)
    apu.write_command(0x10)
    assert apu.busy
    command = apu.command
    apu.reset()
    assert not apu.busy
    assert apu.ready
    assert apu.command == command
    assert [apu.read_data() for _ in range(4)] == [0x12, 0x34, 0x56, 0x78]
