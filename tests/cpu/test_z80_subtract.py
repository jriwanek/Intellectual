# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""SUB and SBC must differ only in whether they subtract the carry flag."""

from test_z80 import Bus

from emulator.cpu.zilogz80 import Z80

CARRY = 0x01


def _run(code, a, operand_register=None, value=0, carry=0):
    memory = bytearray(0x10000)
    memory[0 : len(code)] = bytes(code)
    cpu = Z80(Bus(bytes(memory)))
    cpu.a, cpu.f, cpu.h, cpu.l = a, CARRY if carry else 0, 0x80, 0x00
    cpu.ix, cpu.iy = 0x9000, 0xA000
    cpu.b = cpu.c = cpu.d = cpu.e = value
    cpu.bus.mem[0x8000] = value
    cpu.bus.mem[0x9005] = value
    cpu.bus.mem[0xA005] = value
    cpu.step()
    return cpu


def test_register_subtract_forms():
    for carry in (0, 1):
        for register in (0, 1, 2, 3, 6):
            sub = _run([0x90 | register], 0x10, value=3, carry=carry)
            sbc = _run([0x98 | register], 0x10, value=3, carry=carry)
            assert sub.a == 0x0D, (register, carry)  # SUB ignores the carry flag
            assert sbc.a == 0x0D - carry, (register, carry)  # SBC subtracts it


def test_immediate_subtract_forms():
    for carry in (0, 1):
        assert _run([0xD6, 0x03], 0x10, carry=carry).a == 0x0D
        assert _run([0xDE, 0x03], 0x10, carry=carry).a == 0x0D - carry


def test_indexed_subtract_forms():
    for prefix in (0xDD, 0xFD):
        for carry in (0, 1):
            assert _run([prefix, 0x96, 0x05], 0x10, value=3, carry=carry).a == 0x0D
            assert _run([prefix, 0x9E, 0x05], 0x10, value=3, carry=carry).a == 0x0D - carry


def test_subtract_with_carry_sets_the_carry_flag_on_borrow():
    cpu = _run([0xDE, 0x10], 0x10, carry=1)  # 0x10 - 0x10 - 1 borrows
    assert cpu.a == 0xFF and cpu.f & CARRY
    cpu = _run([0xD6, 0x10], 0x10, carry=1)  # SUB ignores the carry
    assert cpu.a == 0x00 and not cpu.f & CARRY


def _expected_subtract_flags(a, value, carry):
    result = a - value - carry
    byte = result & 0xFF
    flags = byte & 0xA8
    if byte == 0:
        flags |= 0x40
    if (a ^ value ^ byte) & 0x10:
        flags |= 0x10
    if ((a ^ value) & 0x80) and ((a ^ byte) & 0x80):
        flags |= 0x04
    flags |= 0x02
    if result < 0:
        flags |= 0x01
    return byte, flags


def test_sub_sbc_cover_every_register_operand_and_carry_edge():
    values = (0x00, 0x01, 0x0F, 0x10, 0x7F, 0x80, 0xFE, 0xFF)
    sources = (
        (0, "b"),
        (1, "c"),
        (2, "d"),
        (3, "e"),
        (4, "h"),
        (5, "l"),
        (6, "memory"),
        (7, "a"),
    )
    for a in values:
        for operand in values:
            for carry in (0, 1):
                for opcode_base, subtract_carry in ((0x90, 0), (0x98, 1)):
                    for register, name in sources:
                        memory = bytearray(0x10000)
                        memory[0] = opcode_base | register
                        cpu = Z80(Bus(bytes(memory)))
                        cpu.a = a
                        cpu.f = carry
                        cpu.b = cpu.c = cpu.d = cpu.e = 0
                        cpu.h, cpu.l = 0x80, 0x00
                        if name == "memory":
                            cpu.bus.mem[0x8000] = operand
                        elif name == "a":
                            cpu.a = operand
                        else:
                            setattr(cpu, name, operand)
                        expected_a, expected_f = _expected_subtract_flags(
                            cpu.a, operand, carry if subtract_carry else 0
                        )
                        cpu.step()
                        assert (cpu.a, cpu.f) == (expected_a, expected_f), (
                            hex(opcode_base | register),
                            hex(a),
                            hex(operand),
                            carry,
                            name,
                        )


def test_sub_sbc_cover_index_high_and_low_register_operands():
    values = (0x00, 0x01, 0x0F, 0x10, 0x7F, 0x80, 0xFE, 0xFF)
    for prefix, index_name in ((0xDD, "ix"), (0xFD, "iy")):
        for register, shift in ((4, 8), (5, 0)):
            for a in values:
                for operand in values:
                    for carry in (0, 1):
                        for opcode_base, subtract_carry in ((0x90, 0), (0x98, 1)):
                            memory = bytearray(0x10000)
                            memory[:2] = bytes((prefix, opcode_base | register))
                            cpu = Z80(Bus(bytes(memory)))
                            cpu.a = a
                            cpu.f = carry
                            preserved = 0x3400 if shift == 0 else 0x0056
                            index_value = (operand << shift) | preserved
                            setattr(cpu, index_name, index_value)
                            expected_a, expected_f = _expected_subtract_flags(
                                a, operand, carry if subtract_carry else 0
                            )
                            cpu.step()
                            assert (cpu.a, cpu.f) == (expected_a, expected_f), (
                                hex(prefix),
                                hex(opcode_base | register),
                                hex(a),
                                hex(operand),
                                carry,
                            )
