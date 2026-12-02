# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.zilogz80 import (
    Z80,
    Z80A,
    Z80B,
    Z80H,
    Z84C00,
    Z84C0006,
    Z84C0008,
    Z84C0010,
    Z84C0020,
    Z80TimingEvent,
)


class Bus:
    def __init__(self, program=b"", ports=None):
        self.mem = bytearray(65536)
        self.mem[: len(program)] = program
        self.ports = ports or {}
        self.writes = []
        self.port_reads = []
        self.port_writes = []

    def read_program(self, address):
        return self.mem[address]

    def peek_program(self, address):
        return self.mem[address]

    def write_program(self, address, value):
        self.mem[address] = value & 0xFF
        self.writes.append((address, value & 0xFF))

    def read_port(self, port):
        port &= 0xFFFF
        self.port_reads.append(port)
        return self.ports.get(port, self.ports.get(port & 0xFF, 0xFF))

    def peek_port(self, port):
        return self.ports.get(port & 0xFF, 0xFF)

    def write_port(self, port, value):
        self.port_writes.append((port & 0xFFFF, value & 0xFF))
        self.ports[port & 0xFF] = value & 0xFF


def run(cpu, count=1):
    for _ in range(count):
        cpu.step()


def test_z80_variant_state_rejects_non_rated_clock():
    cpu = Z80(Bus())
    state = cpu.save_state()
    state["clock_hz"] = 4_000_000
    try:
        cpu.load_state(state)
    except ValueError as exc:
        assert str(exc) == "clock_hz does not match Z80 variant Z80"
    else:
        raise AssertionError("non-rated Z80 clock must not be accepted")


def test_z80_variants_and_register_state():
    b = Bus()
    assert Z80(b).clock_hz == 2_500_000
    assert Z80A(b).clock_hz == 4_000_000
    assert Z80B(b).clock_hz == 6_000_000
    assert Z80H(b).clock_hz == 8_000_000
    cpu = Z80(b)
    cpu.a, cpu.ix, cpu.iff1, cpu.im = 0x42, 0x1234, True, 2
    state = cpu.save_state()
    cpu.reset()
    cpu.load_state(state)
    assert (cpu.a, cpu.ix, cpu.iff1, cpu.im) == (0x42, 0x1234, True, 2)


def test_base_load_alu_call_return_and_halt():
    b = Bus(
        bytes([0x3E, 0x12, 0x06, 0x05, 0x80, 0xCD, 0x0C, 0x00, 0x76, 0x00, 0x00, 0x00, 0x3C, 0xC9])
    )
    cpu = Z80(b)
    cpu.sp = 0x8000
    run(cpu, 7)
    assert cpu.a == 0x18
    assert cpu.halted is True
    cpu.step()  # HALT repeats until interrupt
    assert cpu.pc == 0x0009
    r_before = cpu.r
    cpu.request_nmi()
    cpu.step()  # final HALT M1 samples NMI at T4
    assert cpu.pc == 0x0009 and cpu.halted is False
    assert cpu.r == ((r_before & 0x80) | ((r_before + 1) & 0x7F))
    cpu.step()  # acknowledge on the following clock boundary
    assert cpu.pc == 0x0066


def test_cb_rotate_bit_res_set():
    b = Bus(bytes([0x06, 0x81, 0xCB, 0x00, 0xCB, 0x40, 0xCB, 0xC0, 0x76]))
    cpu = Z80(b)
    run(cpu, 5)
    assert cpu.b == 0x03
    assert cpu.halted


def test_indexed_load_store_and_bit():
    b = Bus(
        bytes(
            [
                0xDD,
                0x21,
                0x00,
                0x20,
                0xDD,
                0x36,
                0x02,
                0xAA,
                0xDD,
                0xCB,
                0x02,
                0xC6,
                0xDD,
                0x7E,
                0x02,
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    run(cpu, 5)
    assert b.mem[0x2002] == 0xAB
    assert cpu.a == 0xAB
    assert cpu.halted


def test_io_and_interrupt_modes():
    b = Bus(bytes([0xDB, 0x10, 0xD3, 0x11, 0xFB, 0x00, 0x76]), {0x10: 0x5A})
    cpu = Z80(b)
    cpu.sp = 0x9000
    run(cpu, 3)
    assert cpu.a == 0x5A and b.ports[0x11] == 0x5A
    cpu.step()
    cpu.step()
    cpu.request_int()
    cpu.step()
    cpu.step()
    assert cpu.pc == 0x0038


def test_alu_groups_and_inc_dec_flags():
    b = Bus(
        bytes(
            [
                0x3E,
                0x0F,
                0x06,
                0x01,
                0x80,  # A=10h
                0xE6,
                0x0F,  # AND -> 00h
                0xF6,
                0x81,  # OR -> 81h
                0xEE,
                0xFF,  # XOR -> 7eh
                0xFE,
                0x7E,  # CP, A unchanged
                0x3C,  # INC -> 7fh, overflow
                0x3D,  # DEC -> 7eh
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(10):
        cpu.step()
    assert cpu.a == 0x7E
    assert cpu.halted


def test_16bit_and_conditionals():
    b = Bus(
        bytes(
            [
                0x01,
                0xFF,
                0x00,  # BC=00ff
                0x03,  # BC=0100
                0x11,
                0x00,
                0x01,  # DE=0100
                0x21,
                0xFF,
                0x00,  # HL=00ff
                0x09,  # HL=01ff
                0x23,  # HL=0200
                0x3E,
                0x01,
                0x20,
                0x02,  # JR NZ
                0x3E,
                0xFF,
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(11):
        cpu.step()
    assert (cpu.b, cpu.c) == (0x01, 0x00)
    assert cpu.ix == 0
    assert cpu.halted


def test_ed_io_and_block_transfer():
    b = Bus(
        bytes(
            [
                0x21,
                0x00,
                0x20,
                0x11,
                0x00,
                0x30,
                0x01,
                0x02,
                0x00,
                0x3E,
                0x55,
                0xED,
                0xA0,
                0xED,
                0xB0,
                0x76,
            ]
        )
    )
    b.mem[0x2000] = 0x55
    b.mem[0x2001] = 0x55
    cpu = Z80(b)
    for _ in range(8):
        cpu.step()
    assert b.mem[0x3000] == 0x55
    assert b.mem[0x3001] == 0x55
    assert cpu.b == 0
    assert cpu.halted


def test_indexed_arithmetic_and_stack_exchange():
    b = Bus(
        bytes(
            [
                0xDD,
                0x21,
                0x00,
                0x20,  # IX=2000
                0xDD,
                0x36,
                0x01,
                0x7F,  # (IX+1)=7f
                0xDD,
                0x34,
                0x01,  # ->80
                0xDD,
                0x35,
                0x01,  # ->7f
                0xDD,
                0xE5,  # push IX
                0xDD,
                0x21,
                0x34,
                0x12,
                0xDD,
                0xE1,  # pop IX
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(8):
        cpu.step()
    assert b.mem[0x2001] == 0x7F
    assert cpu.ix == 0x2000
    assert cpu.halted


def test_z80_extended_interrupt_modes_and_decimal_rotates():
    b = Bus(
        bytes(
            [
                0xED,
                0x46,  # IM 0
                0xED,
                0x56,  # IM 1
                0xED,
                0x5E,  # IM 2
                0x3E,
                0x12,  # A=12
                0x21,
                0x00,
                0x20,  # HL=2000
                0x36,
                0x34,  # (HL)=34
                0xED,
                0x67,  # RRD
                0xED,
                0x6F,  # RLD
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(9):
        cpu.step()
    assert cpu.im == 2
    assert cpu.a == 0x12
    assert b.mem[0x2000] == 0x34
    assert cpu.halted


def test_z80_block_io_and_repeat():
    b = Bus(
        bytes(
            [
                0x21,
                0x00,
                0x20,  # HL=2000
                0x06,
                0x02,  # B=2
                0xED,
                0xB2,  # INIR
                0x76,
            ]
        ),
        {0: 0x5A},
    )
    cpu = Z80(b)
    for _ in range(5):
        cpu.step()
    assert b.mem[0x2000] == 0x5A and b.mem[0x2001] == 0x5A
    assert cpu.b == 0
    assert cpu.halted


def test_z80_cb_register_opcodes_exhaustively():
    for opcode in range(256):
        b = Bus(bytes([0xCB, opcode, 0x76]))
        cpu = Z80(b)
        cpu.b = cpu.c = cpu.d = cpu.e = cpu.h = cpu.l = cpu.a = 0x81
        cpu.step()
        group = opcode >> 6
        bit = (opcode >> 3) & 7
        target = opcode & 7
        values = [cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l, 0, cpu.a]
        if target == 6:
            continue
        if group == 1:
            assert values[target] == 0x81
            assert cpu.f & 0x10
        elif group == 2:
            assert values[target] == (0x81 & ~(1 << bit))
        elif group == 3:
            assert values[target] == (0x81 | (1 << bit))
        else:
            expected = (0x03, 0xC0, 0x02, 0x40, 0x02, 0xC0, 0x03, 0x40)[bit]
            assert values[target] == expected


def test_z80_indexed_cb_memory_and_register_copy():
    cases = ((0x00, 0x03), (0x06, 0x03), (0x10, 0x02), (0x80, 0x80), (0xC0, 0x81), (0xF9, 0x81))
    for opcode, expected in cases:
        b = Bus(
            bytes([0xDD, 0x21, 0x00, 0x20, 0xDD, 0x36, 0x01, 0x81, 0xDD, 0xCB, 0x01, opcode, 0x76])
        )
        cpu = Z80(b)
        for _ in range(4):
            cpu.step()
        assert b.mem[0x2001] == expected
        if (opcode & 7) == 0:
            assert cpu.b == expected


def test_z80_ed_retn_aliases_and_16bit_memory_transfers():
    for opcode in (0x45, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D):
        b = Bus(bytes([0xED, opcode]))
        cpu = Z80(b)
        cpu.sp = 0x8000
        b.mem[0x8000] = 0x34
        b.mem[0x8001] = 0x12
        cpu.iff2 = True
        cpu.step()
        assert cpu.pc == 0x1234
        assert cpu.iff1 is True

    b = Bus(
        bytes(
            [
                0x01,
                0x34,
                0x12,
                0xED,
                0x43,
                0x00,
                0x20,
                0xED,
                0x4B,
                0x00,
                0x20,
                0x11,
                0x78,
                0x56,
                0xED,
                0x53,
                0x02,
                0x20,
                0xED,
                0x5B,
                0x02,
                0x20,
                0x21,
                0xBC,
                0x9A,
                0xED,
                0x63,
                0x04,
                0x20,
                0xED,
                0x6B,
                0x04,
                0x20,
                0x31,
                0xF0,
                0xDE,
                0xED,
                0x73,
                0x06,
                0x20,
                0xED,
                0x7B,
                0x06,
                0x20,
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(13):
        cpu.step()
    assert (cpu.b, cpu.c) == (0x12, 0x34)
    assert (cpu.d, cpu.e) == (0x56, 0x78)
    assert (cpu.h, cpu.l) == (0x9A, 0xBC)
    assert cpu.sp == 0xDEF0
    assert b.mem[0x2000:0x2002] == bytes([0x34, 0x12])
    assert b.mem[0x2002:0x2004] == bytes([0x78, 0x56])
    assert b.mem[0x2004:0x2006] == bytes([0xBC, 0x9A])
    assert b.mem[0x2006:0x2008] == bytes([0xF0, 0xDE])


def test_z80_nmos_bit_hl_xy_flags_come_from_effective_address_high_byte():
    b = Bus(bytes([0xCB, 0x46]))  # BIT 0,(HL)
    cpu = Z80(b)
    cpu.h = 0x28
    cpu.l = 0x10
    b.mem[0x2810] = 0x01
    cpu.step()
    assert cpu.f & 0x28 == 0x28


def test_z80_nmos_bit_hl_xy_flags_change_with_effective_address():
    b = Bus(bytes([0xCB, 0x46]))  # BIT 0,(HL)
    cpu = Z80(b)
    cpu.h = 0x07
    cpu.l = 0x10
    b.mem[0x0710] = 0x01
    cpu.step()
    assert cpu.f & 0x28 == 0x00


def test_z80_cp_uses_operand_xy_flags_on_nmos_core():
    # CP preserves A and sets undocumented X/Y flags from the compared
    # operand, rather than from the subtraction result.
    cases = ((0x00, 0x28), (0x00, 0x08), (0x80, 0x20), (0x7F, 0x00))
    for a, operand in cases:
        b = Bus(bytes([0x3E, a, 0xFE, operand, 0x76]))
        cpu = Z80(b)
        cpu.step()
        cpu.step()
        assert cpu.a == a
        assert (cpu.f & 0x28) == (operand & 0x28)


def test_z80_cp_register_and_indexed_xy_flags_match_operand():
    b = Bus(
        bytes(
            [
                0x3E,
                0x00,
                0x06,
                0x28,
                0xB8,
                0xDD,
                0x21,
                0x00,
                0x20,
                0xDD,
                0x36,
                0x01,
                0x08,
                0xDD,
                0xBE,
                0x01,
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(6):
        cpu.step()
    assert (cpu.f & 0x28) == 0x08


def test_z80_nmos_accumulator_rotate_cpl_scf_ccf_xy_flags():
    cases = (
        (0x07, 0x00),  # RLCA: 28 -> 50
        (0x0F, 0x00),  # RRCA: 28 -> 14
        (0x17, 0x00),  # RLA: 28 -> 50 with C=0
        (0x1F, 0x00),  # RRA: 28 -> 14 with C=0
        (0x2F, 0x00),  # CPL: 28 -> D7
        (0x37, 0x28),  # SCF: A unchanged
        (0x3F, 0x28),  # CCF: A unchanged
    )
    for opcode, expected_xy in cases:
        b = Bus(bytes([0x3E, 0x28, opcode, 0x76]))
        cpu = Z80(b)
        cpu.f = 0x00
        cpu.step()
        cpu.step()
        assert (cpu.f & 0x28) == expected_xy


def test_z80_add_sub_overflow_uses_correct_signed_conditions():
    # Opposite-sign addition must not report signed overflow.
    # Opposite-sign subtraction must report overflow only when the result
    # changes sign relative to the minuend.
    b = Bus(
        bytes(
            [
                0x3E,
                0x80,
                0x06,
                0x01,
                0x80,  # 80 + 01 = 81: no P/V
                0x3E,
                0x7F,
                0x06,
                0x01,
                0x80,  # 7F + 01 = 80: P/V
                0x3E,
                0x80,
                0x06,
                0x01,
                0x90,  # 80 - 01 = 7F: P/V
                0x3E,
                0x7F,
                0x06,
                0x01,
                0x90,  # 7F - 01 = 7E: no P/V
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    cpu.step()
    cpu.step()
    cpu.step()
    assert not (cpu.f & 0x04)
    cpu.step()
    cpu.step()
    cpu.step()
    assert cpu.f & 0x04
    cpu.step()
    cpu.step()
    cpu.step()
    assert cpu.f & 0x04
    cpu.step()
    cpu.step()
    cpu.step()
    assert not (cpu.f & 0x04)


def test_z80_daa_preserves_subtract_semantics_and_sets_bcd_flags():
    cases = (
        (0x09, 0x00, 0x09, 0x00),  # 09 + 00 -> 09
        (0x0A, 0x00, 0x10, 0x00),  # 0A + 00 -> 10
        (0x99, 0x00, 0x99, 0x00),  # 99 + 00 remains 99
        (0x9A, 0x00, 0x00, 0x01),  # 9A + 00 -> 00 with carry
        (0x08, 0x02, 0x08, 0x02),  # result of 10 - 02, then DAA
        (0xFD, 0x13, 0x97, 0x03),  # result of 00 - 03, then DAA
    )
    for a, initial_f, expected_a, expected_n_c in cases:
        b = Bus(bytes([0x27, 0x76]))
        cpu = Z80(b)
        cpu.a = a
        cpu.f = initial_f
        cpu.step()
        assert cpu.a == expected_a
        assert bool(cpu.f & 0x02) == bool(expected_n_c & 0x02)
        assert (cpu.f & 0x01) == (expected_n_c & 0x01)


def test_z80_indexed_alu_group_mapping():
    # DD/FD indexed ALU groups must retain the normal 8-bit ALU encoding.
    b = Bus(
        bytes(
            [
                0xDD,
                0x21,
                0x00,
                0x20,  # IX=2000h
                0xDD,
                0x36,
                0x00,
                0x0F,  # (IX)=0fh
                0x3E,
                0xFF,  # A=ffh
                0xDD,
                0xA6,
                0x00,  # AND (IX) -> 0fh
                0xDD,
                0xEE,
                0x00,  # XOR immediate remains base path
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(6):
        cpu.step()
    assert cpu.a == 0x0F

    b = Bus(
        bytes(
            [
                0xFD,
                0x21,
                0x00,
                0x30,  # IY=3000h
                0xFD,
                0x36,
                0x00,
                0x28,  # (IY)=28h
                0x3E,
                0x28,  # A=28h
                0xFD,
                0xBE,
                0x00,  # CP (IY), leaves A unchanged
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    for _ in range(5):
        cpu.step()
    assert cpu.a == 0x28
    assert cpu.f & 0x40
    assert cpu.f & 0x20
    assert cpu.f & 0x08

    # CP must report signed overflow, not parity, in P/V.
    b = Bus(bytes([0xFD, 0x21, 0x00, 0x30, 0xFD, 0x36, 0x00, 0x01, 0x3E, 0x80, 0xFD, 0xBE, 0x00]))
    cpu = Z80(b)
    for _ in range(4):
        cpu.step()
    assert cpu.a == 0x80
    assert cpu.f & 0x04


def test_z80_block_repeat_uses_full_bc_and_block_flags():
    # LDIR must use the complete 16-bit BC counter; B=1 with C=2 requires
    # three transfers total, not one.  The same applies to CPIR/CPDR.
    b = Bus(
        bytes([0x21, 0x00, 0x20, 0x11, 0x00, 0x30, 0x01, 0x02, 0x01, 0x3E, 0x55, 0xED, 0xB0, 0x76])
    )
    b.mem[0x2000:0x2102] = bytes([0x55]) * 0x102
    cpu = Z80(b)
    for _ in range(270):
        cpu.step()
    # LDIR repeats until the full 16-bit BC counter reaches zero.
    assert cpu.b == 0 and cpu.c == 0
    assert b.mem[0x3000] == 0x55 and b.mem[0x3101] == 0x55


def test_z80_ldir_and_lddr_repeat_when_zero_flag_is_set():
    # LDIR/LDDR repeat solely while BC is nonzero.  Z is preserved by the
    # transfer instruction and must not suppress a repeat.
    for opcode, source_start, destination_start in (
        (0xB0, 0x2000, 0x3000),
        (0xB8, 0x2001, 0x3001),
    ):
        program = bytes(
            [
                0x3E,
                0x5A,  # LD A,5Ah
                0xFE,
                0x5A,  # CP 5Ah; set Z before the block transfer
                0x21,
                source_start & 0xFF,
                source_start >> 8,  # LD HL,source
                0x11,
                destination_start & 0xFF,
                destination_start >> 8,  # LD DE,destination
                0x01,
                0x02,
                0x00,  # LD BC,2
                0xED,
                opcode,  # LDIR or LDDR
                0x76,  # HALT
            ]
        )
        bus = Bus(program)
        bus.mem[0x2000:0x2002] = b"\x11\x22"
        cpu = Z80(bus)

        for _ in range(8):
            cpu.step()

        assert (cpu.b << 8) | cpu.c == 0
        assert bus.mem[0x3000:0x3002] == b"\x11\x22"
        assert cpu.halted
        assert cpu.pc == len(program)


def test_z80_cpir_stops_on_match_with_bc_remaining():
    program = bytes(
        [
            0x3E,
            0x5A,  # LD A,5Ah
            0x21,
            0x00,
            0x20,  # LD HL,2000h
            0x01,
            0x02,
            0x00,  # LD BC,2
            0xED,
            0xB1,  # CPIR
            0x76,  # HALT
        ]
    )
    bus = Bus(program)
    bus.mem[0x2000:0x2002] = b"\x5A\x66"
    cpu = Z80(bus)

    for _ in range(5):
        cpu.step()

    assert (cpu.b << 8) | cpu.c == 1
    assert (cpu.h << 8) | cpu.l == 0x2001
    assert cpu.halted


def test_z80_cpir_uses_full_bc_counter_and_sets_pv_from_remaining_bc():
    b = Bus(bytes([0x21, 0x00, 0x20, 0x01, 0x02, 0x01, 0x3E, 0xAA, 0xED, 0xB1, 0x76]))
    b.mem[0x2000] = 0x11
    b.mem[0x2001] = 0x22
    cpu = Z80(b)
    for _ in range(270):
        cpu.step()
    assert cpu.b == 0 and cpu.c == 0
    assert cpu.f & 0x02
    assert not (cpu.f & 0x40)


def test_z80_block_io_flags_and_16bit_port_addressing():
    b = Bus(
        bytes(
            [
                0x21,
                0xFF,
                0x20,  # HL=20ff
                0x06,
                0x01,  # B=1
                0xED,
                0xA3,  # OUTI: port BC, then B--, HL++
                0x76,
            ]
        )
    )
    b.ports[0xFF] = 0x01
    b.mem[0x20FF] = 0x01
    cpu = Z80(b)
    run(cpu, 4)
    assert cpu.b == 0 and ((cpu.h << 8) | cpu.l) == 0x2100
    assert b.ports[0xFF] == 0x01
    assert cpu.f == 0x40


def test_z80_block_input_uses_post_decrement_bc_and_n_flag():
    b = Bus(
        bytes(
            [
                0x21,
                0x00,
                0x20,  # HL=2000
                0x06,
                0x00,  # B=0 -> decrements to ff
                0x0E,
                0x10,  # C=10
                0xED,
                0xA2,  # INI
                0x76,
            ]
        ),
        {0x0010: 0x80, 0xFF10: 0x80},
    )
    cpu = Z80(b)
    run(cpu, 5)
    assert b.mem[0x2000] == 0x80
    assert b.port_reads == [0xFF10]
    assert cpu.b == 0xFF and ((cpu.h << 8) | cpu.l) == 0x2001
    assert cpu.f == 0xAA


def test_z80_timed_trace_for_memory_and_io_cycles():
    b = Bus(bytes([0x3E, 0x12, 0xD3, 0x10, 0x76]))
    cpu = Z80(b)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 4), ("memory_read", 3)]
    assert trace[0].signals == ("M1", "MREQ", "RD", "RFSH")
    assert cpu.timing_tstates == 7
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("io_write", 4),
    ]
    assert trace[-1].signals == ("IORQ", "WR")
    assert sum(e.tstates for e in trace) == 11


def test_z80_timed_trace_retains_internal_tstates():
    b = Bus(bytes([0x09, 0x76]))
    cpu = Z80(b)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("internal", 4),
        ("internal", 3),
    ]
    assert sum(e.tstates for e in trace) == 11


def test_z80_timed_trace_marks_prefixes_as_m1_fetches():
    b = Bus(bytes([0xCB, 0x00, 0x76]))
    cpu = Z80(b)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 4), ("opcode_fetch", 4)]
    assert all(e.signals == ("M1", "MREQ", "RD", "RFSH") for e in trace)


def test_z80_opcode_fetch_refresh_control_signals_match_t3_t4_waveform():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.step_timed()
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("RFSH",),
        ("MREQ", "RFSH"),
    ]


def test_z80_timed_trace_halt_refresh():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    assert cpu.step_timed()[0].kind == "opcode_fetch"
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("halt_refresh", 4)]
    assert trace[0].address == 1


def test_z80_timed_halt_refresh_is_m1_and_increments_r():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    cpu.r = 0x81
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.signals) for e in trace] == [
        ("halt_refresh", 4, ("M1", "MREQ", "RD", "RFSH", "HALT"))
    ]
    assert cpu.r == 0x82
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("RFSH", "HALT"),
        ("MREQ", "RFSH", "HALT"),
    ]


def test_z80_halt_nmi_has_priority_over_pending_maskable_interrupt():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step_timed()  # execute HALT
    cpu.request_int()
    cpu.request_nmi()

    trace = cpu.step_timed()  # HALT refresh samples both inputs
    assert trace[0].kind == "halt_refresh"
    assert cpu.halted is False
    assert cpu.pending_nmi is True and cpu.pending_int is True

    trace = cpu.step_timed()  # NMI wins at the following boundary
    assert trace[0].kind == "nmi_ack"
    assert cpu.pending_nmi is False
    assert cpu.pending_int is True
    assert cpu.pc == 0x0066


def test_z80_halt_exit_waits_for_next_acknowledge_cycle():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.step_timed()  # execute HALT
    cpu.request_nmi()
    cpu.step_timed()  # final HALT M1 samples NMI at T4
    assert cpu.halted is False and cpu.pc == 0x0001
    assert cpu.last_timing[0].kind == "halt_refresh"
    cpu.step_timed()
    assert cpu.pc == 0x0066
    assert cpu.last_timing[0].kind == "nmi_ack"


def test_z80_halt_exit_int_uses_halt_refresh_then_acknowledge_cycle():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step_timed()
    cpu.r = 0x2A
    cpu.request_int()

    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].address == 0x0001
    assert trace[0].refresh_address == 0x2B
    assert cpu.r == 0x2B
    assert cpu.halted is False and cpu.pending_int is True

    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert trace[0].address == 0x0001
    assert trace[0].refresh_address == 0x2C
    assert cpu.pc == 0x0038 and cpu.pending_int is False


def test_z80_halt_exit_nmi_wins_and_preserves_int_for_following_boundary():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step_timed()
    cpu.r = 0xFF
    cpu.request_int()
    cpu.request_nmi()

    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].refresh_address == 0x0080
    assert cpu.r == 0x80
    assert cpu.halted is False and cpu.pending_nmi is True and cpu.pending_int is True

    trace = cpu.step_timed()
    assert trace[0].kind == "nmi_ack"
    assert cpu.pending_nmi is False and cpu.pending_int is True
    assert cpu.pc == 0x0066


def test_z80_ei_delays_maskable_interrupt_until_following_instruction_completes():
    b = Bus(bytes([0xFB, 0x00, 0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1

    cpu.step_timed()  # EI
    cpu.request_int()
    assert cpu.pc == 0x0001 and cpu.ei_delay == 1 and cpu.pending_int

    trace = cpu.step_timed()  # following NOP must execute before INT is accepted
    assert cpu.pc == 0x0002
    assert trace[0].kind == "opcode_fetch"
    assert all(event.kind != "int_ack" for event in trace)
    assert cpu.ei_delay == 0 and cpu.pending_int

    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert cpu.pc == 0x0038 and not cpu.pending_int


def test_z80_ei_then_halt_allows_pending_interrupt_on_halt_refresh():
    b = Bus(bytes([0xFB, 0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1

    cpu.step_timed()  # EI
    cpu.request_int()
    cpu.step_timed()  # HALT is the instruction immediately following EI
    assert cpu.halted and cpu.pc == 0x0002 and cpu.pending_int

    trace = cpu.step_timed()  # interrupt is sampled by the HALT refresh cycle
    assert trace[0].kind == "halt_refresh"
    assert cpu.halted is False and cpu.pending_int

    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert cpu.pc == 0x0038 and not cpu.pending_int


def test_z80_consecutive_ei_instructions_preserve_interrupt_delay():
    b = Bus(bytes([0xFB, 0xFB, 0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1

    cpu.step_timed()  # first EI
    cpu.step_timed()  # second EI is still protected by the first EI delay
    cpu.request_int()
    assert cpu.ei_delay == 1 and cpu.pending_int and cpu.pc == 0x0002

    cpu.step_timed()  # instruction after the second EI must execute first
    assert cpu.pc == 0x0003 and cpu.ei_delay == 0 and cpu.pending_int

    cpu.step_timed()
    assert cpu.last_timing[0].kind == "int_ack" and cpu.pc == 0x0038


@pytest.mark.parametrize("opcode", (0x45, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D))
def test_z80_retn_after_nmi_restores_iff1_but_defers_int_one_instruction(opcode):
    b = Bus(bytes([0x00, 0x00]))
    b.mem[0x0066] = 0xED
    b.mem[0x0067] = opcode
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_nmi()
    cpu.step()
    assert cpu.iff1 is False and cpu.iff2 is True
    b.mem[0x8000] = 0x00
    b.mem[0x8001] = 0x00
    cpu.request_int()

    cpu.step()  # RETN restores IFF1, but the pre-RETN IFF mismatch inhibits INT.
    assert cpu.pc == 0x0000 and cpu.iff1 is True and cpu.pending_int
    assert cpu.int_delay == 1
    cpu.step()  # One complete instruction must execute before the pending INT.
    assert cpu.pc == 0x0001 and cpu.pending_int and cpu.int_delay == 0
    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert cpu.pc == 0x0038 and not cpu.pending_int


def test_z80_reti_does_not_restore_iff1_from_iff2():
    b = Bus(bytes([0xED, 0x4D, 0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = False
    cpu.iff2 = True
    cpu.im = 1
    b.mem[0x8000] = 0x02
    b.mem[0x8001] = 0x00
    cpu.request_int()

    cpu.step()  # RETI returns but does not re-enable maskable interrupts.
    assert cpu.pc == 0x0002
    assert cpu.iff1 is False and cpu.iff2 is True
    assert cpu.pending_int
    cpu.step()
    assert cpu.pc == 0x0003 and cpu.pending_int


def test_z80_ei_reti_defers_pending_int_only_through_reti():
    b = Bus(bytes([0xFB, 0xED, 0x4D, 0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.im = 1
    b.mem[0x8000] = 0x03
    b.mem[0x8001] = 0x00

    cpu.step()  # EI
    cpu.request_int()
    cpu.step()  # RETI is the one protected instruction after EI.
    assert cpu.pc == 0x0003 and cpu.iff1 and cpu.iff2 and cpu.pending_int
    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert cpu.pc == 0x0038 and not cpu.pending_int


def test_z80_retn_without_nmi_does_not_add_interrupt_delay():
    b = Bus(bytes([0xED, 0x45, 0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    b.mem[0x8000] = 0x02
    b.mem[0x8001] = 0x00
    cpu.step()  # RETN with matching IFF state.
    cpu.request_int()
    cpu.step()
    assert cpu.pc == 0x0038 and not cpu.pending_int


def test_z80_second_nmi_is_deferred_until_one_instruction_completes():
    b = Bus(bytes([0x00, 0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.request_nmi()
    cpu.step()
    assert cpu.pc == 0x0066 and cpu.nmi_delay == 1
    cpu.request_nmi()
    cpu.step()  # one ordinary instruction must execute before a second NMI
    assert cpu.pc == 0x0067 and cpu.pending_nmi and cpu.nmi_delay == 0
    cpu.step()
    assert cpu.pc == 0x0066 and not cpu.pending_nmi and cpu.nmi_delay == 1


def test_z80_interrupt_entry_updates_wz_to_interrupt_target():
    b = Bus(bytes([0x00]))

    nmi = Z80(b)
    nmi.wz = 0x1234
    nmi.sp = 0x8000
    nmi.request_nmi()
    nmi.step()
    assert nmi.wz == 0x0066

    im1 = Z80(b)
    im1.wz = 0x1234
    im1.sp = 0x8000
    im1.iff1 = im1.iff2 = True
    im1.im = 1
    im1.request_int()
    im1.step()
    assert im1.wz == 0x0038

    im2 = Z80(b)
    im2.wz = 0x1234
    im2.sp = 0x8000
    im2.iff1 = im2.iff2 = True
    im2.im = 2
    im2.i = 0x20
    im2.request_int(0x40)
    b.mem[0x2040] = 0x78
    b.mem[0x2041] = 0x56
    im2.step()
    assert im2.pc == 0x5678
    assert im2.wz == 0x5678


def test_z80_interrupt_acknowledges_increment_refresh_register():
    b = Bus(bytes([0x00]))
    nmi = Z80(b)
    nmi.r = 0x7F
    nmi.request_nmi()
    nmi.step_timed()
    assert nmi.r == 0x00

    intr = Z80(b)
    intr.r = 0xFF
    intr.iff1 = intr.iff2 = True
    intr.im = 1
    intr.request_int()
    intr.step_timed()
    assert intr.r == 0x80


def test_z80_im0_step_returns_actual_acknowledge_timing():
    cases = ((0x00, b"\x00", 7), (0x3E, b"\x12", 10), (0xC7, b"\x00", 13), (0xCD, b"\x34\x12", 19))
    for vector, program, expected in cases:
        b = Bus(program)
        cpu = Z80(b)
        cpu.iff1 = cpu.iff2 = True
        cpu.im = 0
        cpu.request_int(vector)
        assert cpu.step() == expected


def test_z80_timed_trace_nmi_acknowledge():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.request_nmi()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("nmi_ack", 5),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert trace[0].signals == ("M1", "MREQ", "RD", "RFSH")
    assert [t.signals for t in cpu.last_tstates[:5]] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("MREQ", "RD", "RFSH"),
        ("MREQ", "RFSH"),
        ("MREQ",),
    ]
    assert cpu.pc == 0x66


def test_z80_interrupt_acknowledge_exposes_pc_and_refresh_phase():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.pc = 0x2345
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    trace = cpu.step_timed()
    assert trace[0].address == 0x2345
    assert trace[0].data is None
    assert cpu.last_tstates[0].address == 0x2345
    assert cpu.last_tstates[6].address == 0x0001
    assert cpu.last_tstates[6].signals == ("M1", "MREQ", "RFSH")


def test_z80_refresh_tstate_uses_i_r_after_each_m1_increment():
    b = Bus(bytes([0xDD, 0xFD, 0x21, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.i = 0xA5
    cpu.r = 0x80
    cpu.step_timed()
    refresh = [t.address for t in cpu.last_tstates if "RFSH" in t.signals]
    assert refresh == [0xA581, 0xA581, 0xA582, 0xA582, 0xA583, 0xA583]
    assert cpu.r == 0x83


def test_z80_ddcb_refresh_tstates_track_each_prefix_m1():
    b = Bus(bytes([0xDD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.i = 0x5A
    cpu.r = 0x7E
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x80
    cpu.step_timed()
    refresh = [t.address for t in cpu.last_tstates if "RFSH" in t.signals]
    assert refresh == [0x5A7F, 0x5A7F, 0x5A00, 0x5A00]
    assert cpu.r == 0x00


def test_z80_interrupt_ack_refresh_uses_incremented_r_without_changing_ack_address():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.i = 0xC3
    cpu.r = 0xFF
    cpu.pc = 0x4567
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    cpu.step_timed()
    assert cpu.last_tstates[0].address == 0x4567
    assert cpu.last_tstates[6].address == 0xC380
    assert cpu.r == 0x80


def test_z80_timed_trace_maskable_interrupt_acknowledge_im1():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("int_ack", 7),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert trace[0].signals == ("M1", "IORQ")
    assert trace[0].wait_states == 0
    assert trace[0].intrinsic_tstates == 2
    assert [t.signals for t in cpu.last_tstates[:7]] == [
        ("M1",),
        ("M1", "IORQ"),
        ("M1", "IORQ"),
        ("M1", "IORQ"),
        ("M1", "IORQ"),
        ("M1", "IORQ"),
        ("M1", "MREQ", "RFSH"),
    ]
    assert cpu.pc == 0x38


def test_z80_interrupt_acknowledge_wait_sampler_extends_mandatory_waits():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate in (4,)
    )
    cpu.request_int()

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace[:1]] == [("int_ack", 8)]
    assert [sample for sample in samples if sample[0] == "int_ack"] == [
        ("int_ack", 1, 2),
        ("int_ack", 1, 3),
        ("int_ack", 1, 4),
        ("int_ack", 1, 5),
    ]
    ack = cpu.last_tstates[:8]
    assert [t.wait for t in ack] == [False, False, False, False, True, False, False, False]
    assert [t.internal for t in ack] == [False, False, True, True, False, False, False, False]
    assert all(t.signals == ("M1", "IORQ") for t in ack[2:7])
    assert ack[-1].signals == ("M1", "MREQ", "RFSH")


def test_z80_io_wait_is_sampled_during_automatic_io_wait_state():
    b = Bus(bytes([0xDB, 0x10]))
    cpu = Z80(b)
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 3
    )
    trace = cpu.step_timed()
    io = [e for e in trace if e.kind == "io_read"]
    assert io[0].tstates == 5
    assert [t.wait for t in cpu.last_tstates[-5:]] == [False, False, True, False, False]
    assert [sample for sample in samples if sample[0] == "io_read"][:2] == [
        ("io_read", 3, 2),
        ("io_read", 3, 3),
    ]


def test_z80_io_wait_asserted_only_at_t2_does_not_extend_automatic_wait():
    b = Bus(bytes([0xD3, 0x10]))
    cpu = Z80(b)
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 2
    )
    trace = cpu.step_timed()
    io = [e for e in trace if e.kind == "io_write"]
    assert io[0].tstates == 4
    assert [t.wait for t in cpu.last_tstates[-4:]] == [False, False, False, False]
    assert [sample for sample in samples if sample[0] == "io_write"] == [
        ("io_write", 3, 2),
        ("io_write", 3, 3),
    ]


def test_z80_interrupt_ack_wait_extends_only_after_automatic_waits():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 4
    )
    cpu.request_int()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace[:1]] == [("int_ack", 8)]
    assert [sample for sample in samples if sample[0] == "int_ack"] == [
        ("int_ack", 1, 2),
        ("int_ack", 1, 3),
        ("int_ack", 1, 4),
        ("int_ack", 1, 5),
    ]
    ack = cpu.last_tstates[:8]
    assert [t.wait for t in ack] == [False, False, False, False, True, False, False, False]


def test_z80_nmi_acknowledge_distinguishes_intrinsic_extra_tstate_from_wait():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.request_nmi()
    cpu.set_wait_states(2)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace[:1]] == [
        ("nmi_ack", 7, 2, 1)
    ]
    nmi_t = [t for t in cpu.last_tstates if t.cycle == trace[0].cycle]
    assert [t.wait for t in nmi_t] == [False, False, True, True, False, False, False]
    assert [t.internal for t in nmi_t] == [False, False, False, False, False, False, True]


def test_z80_nmi_acknowledge_wait_sampler_stretches_like_memory_read():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 2
    )
    cpu.request_nmi()

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace[:1]] == [("nmi_ack", 6)]
    assert [sample for sample in samples if sample[0] == "nmi_ack"] == [
        ("nmi_ack", 1, 2),
        ("nmi_ack", 1, 3),
    ]
    ack = cpu.last_tstates[:6]
    assert [t.wait for t in ack] == [False, False, True, False, False, False]
    assert ack[2].signals == ("M1", "MREQ", "RD")
    assert ack[3].signals == ("MREQ", "RD", "RFSH")
    assert ack[4].signals == ("MREQ", "RFSH")
    assert ack[5].signals == ("MREQ",)


def test_z80_busreq_sampler_does_not_preempt_int_acknowledge():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: samples.append((machine_cycle, final_tstate)) or True
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert trace[0].tstates == 7
    assert trace[-1].kind == "busack"
    assert samples == [(3, 3)]
    assert cpu.pc == 0x38
    assert cpu.busack is True
    assert [(event.kind, event.tstates) for event in trace] == [
        ("int_ack", 7),
        ("memory_write", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]


def test_z80_busreq_sampler_does_not_preempt_nmi_acknowledge():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.request_nmi()
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: samples.append((machine_cycle, final_tstate)) or True
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "nmi_ack"
    assert trace[0].tstates == 5
    assert trace[-1].kind == "busack"
    assert samples == [(3, 3)]
    assert cpu.pc == 0x66
    assert cpu.busack is True
    assert [(event.kind, event.tstates) for event in trace] == [
        ("nmi_ack", 5),
        ("memory_write", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]


def test_z80_im2_uses_supplied_vector_byte_and_wraps_pointer():
    b = Bus(bytes([0x00]))
    b.mem[0xFFFF] = 0x34
    b.mem[0x0000] = 0x56
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.i = 0xFF
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 2
    cpu.request_int(0xFF)
    cpu.step()
    assert cpu.pc == 0x5634


def test_z80_timed_trace_maskable_interrupt_acknowledge_im2():
    b = Bus(bytes([0x00]))
    b.mem[0x12FF] = 0x34
    b.mem[0x1300] = 0x12
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 2
    cpu.i = 0x12
    cpu.request_int()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("int_ack", 7),
        ("memory_write", 3),
        ("memory_write", 3),
        ("memory_read", 3),
        ("memory_read", 3),
    ]
    assert cpu.pc == 0x1234


def test_z80_variant_timing_rates_share_tstates_but_scale_nominal_time():
    expected = {"Z80": 2_500_000, "Z80A": 4_000_000, "Z80B": 6_000_000, "Z80H": 8_000_000}
    for variant, hz in expected.items():
        cpu = Z80(Bus(bytes([0x00])), variant)
        assert cpu.clock_hz == hz
        assert cpu.tstate_period_ns == 1_000_000_000 / hz
        assert cpu.timing_duration_ns(4) == 4 * 1_000_000_000 / hz


def test_z80_variant_timing_conversion_boundaries_and_state_round_trip():
    expected = {
        "Z80": (2_500_000, 400.0),
        "Z80A": (4_000_000, 250.0),
        "Z80B": (6_000_000, 166.66666666666666),
        "Z80H": (8_000_000, 125.0),
    }
    for variant, (hz, period_ns) in expected.items():
        cpu = Z80(Bus(bytes([0x00])), variant)
        assert cpu.clock_hz == hz
        assert abs(cpu.tstate_period_ns - period_ns) < 1e-12
        assert abs(cpu.timing_duration_ns(17) - 17 * period_ns) < 1e-9
        state = cpu.save_state()
        restored = Z80(Bus(bytes([0x00])), variant)
        restored.load_state(state)
        assert restored.clock_hz == hz
        assert abs(restored.tstate_period_ns - period_ns) < 1e-12


def test_z80_timing_duration_rejects_negative_tstates():
    with __import__("pytest").raises(ValueError):
        Z80(Bus()).timing_duration_ns(-1)


def test_z80_variant_timing_trace_is_instruction_identical():
    traces = {}
    for variant in ("Z80", "Z80A", "Z80B", "Z80H"):
        cpu = Z80(Bus(bytes([0x3E, 0x12])), variant)
        traces[variant] = [(e.kind, e.tstates) for e in cpu.step_timed()]
    assert len(set(tuple(v) for v in traces.values())) == 1
    assert traces["Z80"] == [("opcode_fetch", 4), ("memory_read", 3)]


def test_z80_timing_state_serializes():
    b = Bus(bytes([0x00, 0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    state = cpu.save_state()
    restored = Z80(Bus(bytes([0x00, 0x76])))
    restored.load_state(state)
    assert restored.timing_tstates == 4
    assert restored.timing_mcycles == 1


def test_z80_tstate_trace_and_wait_insertion():
    b = Bus(bytes([0x3E, 0x12]))
    cpu = Z80(b)
    cpu.set_wait_states(2)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 6), ("memory_read", 5)]
    mem_t = cpu.last_tstates[6:]
    assert len(mem_t) == 5
    assert [t.signals for t in mem_t] == [
        ("MREQ",),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
    ]
    assert [t.wait for t in mem_t] == [False, False, True, True, False]
    assert cpu.timing_tstates == 11


def test_z80_busreq_busack_holds_cpu_until_release():
    b = Bus(bytes([0x3E, 0x42]))
    cpu = Z80(b)
    cpu.request_bus()
    trace = cpu.step_timed()
    assert cpu.busack is True
    assert cpu.pc == 0
    assert trace == (Z80TimingEvent(1, "busack", 0, None, None, ("BUSACK",)),)
    cpu.release_bus()
    trace = cpu.step_timed()
    assert cpu.busack is False
    assert cpu.pc == 2
    assert sum(e.tstates for e in trace) == 7


def test_z80_busack_release_defers_pending_interrupt_until_bus_is_returned():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.iff1 = True
    cpu.request_bus()
    cpu.request_nmi()

    trace = cpu.step_timed()
    assert trace == (Z80TimingEvent(1, "busack", 0, None, None, ("BUSACK",)),)
    assert cpu.busack is True
    assert cpu.pending_nmi is True
    assert cpu.pc == 0

    cpu.release_bus()
    assert cpu.busack is True
    trace = cpu.step_timed()
    assert trace[0].kind == "nmi_ack"
    assert cpu.busack is False
    assert cpu.pending_nmi is False
    assert cpu.pc == 0x66


def test_z80_busreq_sampler_accepts_request_after_complete_instruction():
    b = Bus(bytes([0x3E, 0x42]))
    cpu = Z80(b)
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: samples.append((machine_cycle, final_tstate)) or True
    )
    trace = cpu.step_timed()
    assert samples == [(2, 3)]
    assert cpu.busreq is True
    assert cpu.busack is True
    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("busack", 0),
    ]
    assert cpu.last_tstates[-1].high_impedance is True
    assert cpu.pc == 2
    assert cpu.a == 0x42


def test_z80_busreq_sampler_does_not_truncate_store_bus_cycles():
    b = Bus(bytes([0x32, 0x00, 0x20]))
    cpu = Z80(b)
    cpu.a = 0x5A
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 4
        )
    )
    trace = cpu.step_timed()
    assert samples == [(1, 4), (2, 3), (3, 3), (4, 3)]
    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]
    assert b.mem[0x2000] == 0x5A
    assert cpu.pc == 3
    assert cpu.busack is True


def test_z80_tstate_phase_signals_match_documented_cycle_shape():
    b = Bus(bytes([0x3E, 0x12, 0x32, 0x00, 0x20, 0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("RFSH",),
        ("MREQ", "RFSH"),
        ("MREQ",),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
    ]
    cpu.step_timed()
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("RFSH",),
        ("MREQ", "RFSH"),
        ("MREQ",),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ",),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ",),
        ("MREQ", "WR"),
        ("MREQ", "WR"),
    ]


def test_z80_tstate_phase_signals_assert_mreq_in_t1_and_refresh_in_t3_t4():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.step_timed()
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("RFSH",),
        ("MREQ", "RFSH"),
    ]


def test_z80_wait_holds_bus_strobes_in_tw_phase():
    b = Bus(bytes([0x3E, 0x12]))
    cpu = Z80(b)
    cpu.set_wait_states(2)
    cpu.step_timed()
    mem = cpu.last_tstates[6:]
    assert [t.signals for t in mem] == [
        ("MREQ",),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
        ("MREQ", "RD"),
    ]
    assert [t.wait for t in mem] == [False, False, True, True, False]


def test_z80_wait_states_are_sampled_between_t2_and_t3():
    b = Bus(bytes([0x3E, 0x12]))
    cpu = Z80(b)
    cpu.set_wait_states(1)
    cpu.step_timed()
    mem = cpu.last_tstates[5:]
    assert [t.tstate for t in mem] == [1, 2, 3, 4]
    assert [t.wait for t in mem] == [False, False, True, False]
    assert all(t.signals == ("MREQ", "RD") for t in mem[1:])


def test_z80_external_wait_sampler_rechecks_after_each_tw():
    b = Bus(bytes([0x3E, 0x12]))
    cpu = Z80(b)
    samples = []

    def sampler(kind, cycle, tstate):
        samples.append((kind, cycle, tstate))
        return tstate == 2 or tstate == 3

    cpu.set_wait_sampler(sampler)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 6), ("memory_read", 5)]
    assert samples == [
        ("opcode_fetch", 1, 2),
        ("opcode_fetch", 1, 3),
        ("opcode_fetch", 1, 4),
        ("memory_read", 2, 2),
        ("memory_read", 2, 3),
        ("memory_read", 2, 4),
    ]
    mem = cpu.last_tstates[6:]
    assert [t.wait for t in mem] == [False, False, True, True, False]


def test_z80_external_wait_sampler_can_release_immediately_at_t2():
    b = Bus(bytes([0x3E, 0x12]))
    cpu = Z80(b)
    samples = []
    cpu.set_wait_sampler(lambda kind, cycle, tstate: samples.append(tstate) or False)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 4), ("memory_read", 3)]
    assert samples == [2, 2]


def test_z80_busack_release_occurs_on_next_cpu_boundary():
    b = Bus(bytes([0x00, 0x00]))
    cpu = Z80(b)
    cpu.request_bus()

    trace = cpu.step_timed()
    assert trace[-1].kind == "busack"
    assert trace[-1].tstates == 0
    assert cpu.busack is True
    assert cpu.last_tstates[-1].high_impedance is True

    cpu.release_bus()
    assert cpu.busack is True
    assert cpu.busreq is False

    trace = cpu.step_timed()
    assert cpu.busack is False
    assert trace[0].kind == "opcode_fetch"
    assert trace[0].tstates == 4
    assert cpu.last_tstates[0].high_impedance is False


def test_z80_busack_reacquisition_requires_a_new_bus_request():
    b = Bus(bytes([0x00, 0x00]))
    cpu = Z80(b)
    cpu.request_bus()
    cpu.step_timed()
    cpu.release_bus()

    trace = cpu.step_timed()
    assert trace[0].kind == "opcode_fetch"
    assert cpu.busack is False

    cpu.request_bus()
    trace = cpu.step_timed()
    assert trace == (Z80TimingEvent(1, "busack", 0, None, None, ("BUSACK",)),)
    assert cpu.busack is True
    assert cpu.pc == 1


def test_z80_busack_releases_cpu_buses():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.request_bus()
    cpu.step_timed()
    t = cpu.last_tstates[0]
    assert t.high_impedance is True
    assert t.address is None and t.data is None and t.signals == ()


def test_z80_word_operand_reads_are_timed():
    b = Bus(bytes([0x2A, 0x04, 0x00, 0x00, 0x34, 0x12]))
    cpu = Z80(b)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.address, e.data) for e in trace] == [
        ("opcode_fetch", 4, 0, 0x2A),
        ("memory_read", 3, 1, 0x04),
        ("memory_read", 3, 2, 0x00),
        ("memory_read", 3, 4, 0x34),
        ("memory_read", 3, 5, 0x12),
    ]
    assert (cpu.h << 8 | cpu.l) == 0x1234


def test_z80_indexed_word_operand_reads_are_timed():
    b = Bus(bytes([0xDD, 0x2A, 0x04, 0x00, 0x34, 0x12]))
    cpu = Z80(b)
    trace = cpu.step_timed()
    reads = [
        (e.kind, e.address, e.data) for e in trace if e.kind in ("opcode_fetch", "memory_read")
    ]
    assert reads == [
        ("opcode_fetch", 0, 0xDD),
        ("opcode_fetch", 1, 0x2A),
        ("memory_read", 2, 0x04),
        ("memory_read", 3, 0x00),
        ("memory_read", 4, 0x34),
        ("memory_read", 5, 0x12),
    ]
    assert cpu.ix == 0x1234


def test_z80_exact_internal_mcycles_for_16bit_arithmetic_and_call():
    b = Bus(bytes([0x09, 0xCD, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.b, cpu.c, cpu.h, cpu.l = 0, 1, 0, 2
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.signals) for e in trace] == [
        ("opcode_fetch", 4, ("M1", "MREQ", "RD", "RFSH")),
        ("internal", 4, ("INTERNAL",)),
        ("internal", 3, ("INTERNAL",)),
    ]
    cpu.sp = 0x8000
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 4),
        ("memory_write", 3),
        ("memory_write", 3),
    ]


def test_z80_internal_tstates_are_explicitly_marked():
    b = Bus(bytes([0x09]))
    cpu = Z80(b)
    cpu.b, cpu.c, cpu.h, cpu.l = 0, 1, 0, 2
    cpu.step_timed()
    internal = [t for t in cpu.last_tstates if t.signals == ("INTERNAL",)]
    assert len(internal) == 7
    assert [(t.cycle, t.tstate) for t in internal] == [
        (2, 1),
        (2, 2),
        (2, 3),
        (2, 4),
        (3, 1),
        (3, 2),
        (3, 3),
    ]


def test_z80_exact_stack_and_exchange_mcycles():
    b = Bus(bytes([0xC5, 0xC1, 0xE3]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    assert [(e.kind, e.tstates) for e in cpu.step_timed()] == [
        ("opcode_fetch", 5),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert [(e.kind, e.tstates) for e in cpu.step_timed()] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
    ]
    assert [(e.kind, e.tstates) for e in cpu.step_timed()] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 4),
        ("memory_write", 3),
        ("memory_write", 5),
    ]


def test_z80_exact_indexed_address_calculation_mcycle():
    b = Bus(bytes([0xDD, 0x7E, 0x01, 0x76]))
    cpu = Z80(b)
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x42
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("internal", 5),
        ("memory_read", 3),
    ]
    assert sum(e.tstates for e in trace) == 19


def test_z80_push_pop_execute_real_stack_accesses():
    b = Bus(bytes([0xC5, 0xC1]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.b, cpu.c = 0x12, 0x34
    cpu.step()
    assert cpu.sp == 0x7FFE and b.mem[0x7FFF] == 0x12 and b.mem[0x7FFE] == 0x34
    cpu.b = cpu.c = 0
    cpu.step()
    assert (cpu.b, cpu.c, cpu.sp) == (0x12, 0x34, 0x8000)


def test_z80_control_flow_timing_matrix_all_conditions():
    # Taken conditional forms use the documented extended machine cycles;
    # not-taken forms terminate after the operand/offset fetch as appropriate.
    conditions = (0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8)
    true_flags = {
        0xC0: 0x00,
        0xC8: 0x40,
        0xD0: 0x00,
        0xD8: 0x01,
        0xE0: 0x00,
        0xE8: 0x04,
        0xF0: 0x00,
        0xF8: 0x80,
    }
    for opcode in conditions:
        b = Bus(bytes([opcode, 0x00, 0x76]))
        cpu = Z80(b)
        cpu.sp = 0x8000
        cpu.f = true_flags[opcode]
        taken = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in taken] == [
            ("opcode_fetch", 4),
            ("internal", 1),
            ("memory_read", 3),
            ("memory_read", 3),
        ]
        b = Bus(bytes([opcode, 0x00, 0x76]))
        cpu = Z80(b)
        cpu.f = (
            true_flags[opcode]
            ^ {
                0xC0: 0x40,
                0xC8: 0x40,
                0xD0: 0x01,
                0xD8: 0x01,
                0xE0: 0x04,
                0xE8: 0x04,
                0xF0: 0x80,
                0xF8: 0x80,
            }[opcode]
        )
        not_taken = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in not_taken] == [("opcode_fetch", 4), ("internal", 1)]


def test_z80_call_jump_return_and_rst_timing_matrix():
    cases = (
        (
            [0xCD, 0x34, 0x12],
            [
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 4),
                ("memory_write", 3),
                ("memory_write", 3),
            ],
        ),
        ([0xC3, 0x34, 0x12], [("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3)]),
        ([0xC9], [("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3)]),
        ([0xC7], [("opcode_fetch", 5), ("memory_write", 3), ("memory_write", 3)]),
    )
    for program, expected in cases:
        b = Bus(bytes(program))
        cpu = Z80(b)
        cpu.sp = 0x8000
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in trace] == expected


def test_z80_special_five_t_m1_profiles_stretch_with_wait():
    for opcode in (0x10, 0xC5, 0xC7):
        b = Bus(bytes([opcode, 0x00, 0x76]))
        cpu = Z80(b)
        cpu.sp = 0x8000
        cpu.b = 1
        cpu.set_wait_states(1)
        trace = cpu.step_timed()
        assert trace[0].tstates == 6
        assert [t.signals for t in cpu.last_tstates[:6]] == [
            ("M1", "MREQ"),
            ("M1", "MREQ", "RD"),
            ("M1", "MREQ", "RD"),
            ("RFSH",),
            ("MREQ", "RFSH"),
            ("MREQ",),
        ]
        assert [t.wait for t in cpu.last_tstates[:6]] == [False, False, True, False, False, False]


def test_z80_special_five_t_m1_profiles():
    for opcode, operand in ((0xC5, 0x00), (0xC7, 0x00), (0x10, 0x02)):
        b = Bus(bytes([opcode, operand]))
        cpu = Z80(b)
        cpu.sp = 0x8000
        if opcode == 0x10:
            cpu.b = 1
        trace = cpu.step_timed()
        assert trace[0].kind == "opcode_fetch"
        assert trace[0].tstates == 5
        assert cpu.last_tstates[0].signals == ("M1", "MREQ")
        assert cpu.last_tstates[1].signals == ("M1", "MREQ", "RD")


def test_z80_intrinsic_extended_tstates_are_not_wait_states():
    for opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B, 0xF9):
        b = Bus(bytes([opcode, 0x00]))
        cpu = Z80(b)
        trace = cpu.step_timed()
        assert trace[0].kind == "opcode_fetch"
        assert trace[0].tstates == 6
        assert trace[0].wait_states == 0
        assert trace[0].intrinsic_tstates == 2
        assert [t.wait for t in cpu.last_tstates] == [False] * 6
        assert [t.internal for t in cpu.last_tstates] == [False, False, False, False, True, True]


def test_z80_intrinsic_six_t_m1_preserves_external_wait_distinction():
    b = Bus(bytes([0xF9]))
    cpu = Z80(b)
    cpu.set_wait_states(2)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
        ("opcode_fetch", 8, 2, 2)
    ]
    assert [t.wait for t in cpu.last_tstates] == [
        False,
        False,
        True,
        True,
        False,
        False,
        False,
        False,
    ]
    assert [t.internal for t in cpu.last_tstates] == [
        False,
        False,
        False,
        False,
        False,
        False,
        True,
        True,
    ]


def test_z80_block_io_intrinsic_clock_stays_separate_from_io_wait():
    b = Bus(bytes([0xED, 0xA2]))
    cpu = Z80(b)
    cpu.b, cpu.c = 1, 0x10
    cpu.set_wait_states(1)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
        ("opcode_fetch", 5, 1, 0),
        ("opcode_fetch", 5, 1, 0),
        ("internal", 1, 0, 1),
        ("io_read", 5, 1, 0),
        ("memory_write", 4, 1, 0),
    ]


def test_z80_block_io_intrinsic_clock_stays_separate_from_memory_wait():
    b = Bus(bytes([0xED, 0xA3]))
    cpu = Z80(b)
    cpu.b, cpu.c = 1, 0x10
    cpu.set_wait_states(1)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
        ("opcode_fetch", 5, 1, 0),
        ("opcode_fetch", 5, 1, 0),
        ("internal", 1, 0, 1),
        ("memory_read", 4, 1, 0),
        ("io_write", 5, 1, 0),
    ]


def test_z80_indexed_ld_indirect_immediate_separates_internal_five_t_cycle():
    # LD (IX+d),n / LD (IY+d),n is 19T: 4T prefix fetch, 4T opcode
    # fetch, 3T displacement read, a 5T read of n (the last two clocks are
    # CPU-intrinsic address calculation), and a 3T operand write.  External
    # WAIT must extend only the first three clocks of the bus cycles.
    for prefix, index, address in ((0xDD, "ix", 0x2101), (0xFD, "iy", 0x3101)):
        b = Bus(bytes([prefix, 0x36, 0x01, 0xAA]))
        cpu = Z80(b)
        setattr(cpu, index, address - 1)
        cpu.set_wait_states(1)
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
            ("opcode_fetch", 5, 1, 0),
            ("opcode_fetch", 5, 1, 0),
            ("memory_read", 4, 1, 0),
            ("memory_read", 6, 1, 2),
            ("memory_write", 4, 1, 0),
        ]
        # The n read is a real bus cycle at PC+3; its last two clocks are
        # internal and must not be reported as WAIT states.
        assert [(e.kind, e.address) for e in trace][3] == ("memory_read", 3)
        internal = [t for t in cpu.last_tstates if t.cycle == 4 and t.internal]
        assert len(internal) == 2 and not any(t.wait for t in internal)
        assert b.mem[address] == 0xAA


def test_z80_indexed_five_t_internal_cycle_does_not_absorb_wait_states():
    # Indexed memory operations contain a 5T CPU-internal address/decode
    # cycle between the displacement read and the final operand access.
    # External WAIT can extend the actual bus cycles, but must not turn the
    # internal 5T interval into WAIT states.
    for opcode in (0x46, 0x70, 0x86):
        b = Bus(bytes([0xDD, opcode, 0x01, 0x00]))
        cpu = Z80(b)
        cpu.ix = 0x2000
        b.mem[0x2001] = 0x80
        cpu.set_wait_states(1)
        trace = cpu.step_timed()
        internal = [e for e in trace if e.kind == "internal"]
        assert len(internal) == 1
        assert internal[0].tstates == 5
        assert internal[0].wait_states == 0
        assert internal[0].intrinsic_tstates == 5
        internal_t = [t for t in cpu.last_tstates if t.cycle == internal[0].cycle]
        assert all(t.internal and not t.wait for t in internal_t)


def test_z80_all_seven_t_instruction_two_cycle_forms_keep_waits_external():
    # The complete ordinary 7T set is made from a 4T M1 plus one 3T
    # operand/data cycle.  No part of the second M-cycle is CPU-internal.
    cases = []
    cases.extend((opcode, "memory_read") for opcode in (0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x3E))
    cases.extend(
        (opcode, "memory_read") for opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE)
    )
    cases.extend(
        (
            (0x0A, "memory_read"),
            (0x1A, "memory_read"),
            (0x02, "memory_write"),
            (0x12, "memory_write"),
        )
    )
    for opcode, bus_kind in cases:
        b = Bus(bytes([opcode, 0x12, 0x00]))
        cpu = Z80(b)
        cpu.set_wait_states(2)
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
            ("opcode_fetch", 6, 2, 0),
            (bus_kind, 5, 2, 0),
        ]
        assert all(not t.internal for t in cpu.last_tstates)
        assert [t.wait for t in cpu.last_tstates].count(True) == 4


def test_z80_djnz_updates_wz_only_when_branch_is_taken():
    b = Bus()
    b.mem[0x1000:0x1002] = bytes([0x10, 0x02])
    cpu = Z80(b)
    cpu.pc = 0x1000
    cpu.b = 2
    cpu.wz = 0xA55A
    cpu.wz_valid = True

    cpu.step()

    assert cpu.b == 1
    assert cpu.pc == 0x1004
    assert cpu.wz_valid
    assert cpu.wz == 0x1004

    b = Bus()
    b.mem[0x1000:0x1002] = bytes([0x10, 0x02])
    cpu = Z80(b)
    cpu.pc = 0x1000
    cpu.b = 1
    cpu.wz = 0xA55A
    cpu.wz_valid = True

    cpu.step()

    assert cpu.b == 0
    assert cpu.pc == 0x1002
    assert cpu.wz == 0xA55A


def test_z80_jr_and_djnz_taken_not_taken_timing():
    b = Bus(bytes([0x20, 0x02]))
    cpu = Z80(b)
    cpu.f = 0x00
    assert [e.tstates for e in cpu.step_timed()] == [4, 3, 5]
    b = Bus(bytes([0x20, 0x02]))
    cpu = Z80(b)
    cpu.f = 0x40
    assert [e.tstates for e in cpu.step_timed()] == [4, 3]

    b = Bus(bytes([0x10, 0x02]))
    cpu = Z80(b)
    cpu.b = 2
    assert [e.tstates for e in cpu.step_timed()] == [5, 3, 5]
    b = Bus(bytes([0x10, 0x02]))
    cpu = Z80(b)
    cpu.b = 1
    assert [e.tstates for e in cpu.step_timed()] == [5, 3]


def test_z80_timing_matrix_covers_common_register_memory_families():
    for opcode, expected in (
        (0x70, [("opcode_fetch", 4), ("memory_write", 3)]),
        (0x46, [("opcode_fetch", 4), ("memory_read", 3)]),
        (0x86, [("opcode_fetch", 4), ("memory_read", 3)]),
        (0x34, [("opcode_fetch", 4), ("memory_read", 3), ("internal", 1), ("memory_write", 3)]),
        (0x03, [("opcode_fetch", 6)]),
    ):
        b = Bus(bytes([opcode, 0x00]))
        cpu = Z80(b)
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in trace] == expected


def test_z80_timing_matrix_covers_cb_hl_variants():
    for opcode, expected_total in ((0x46, 12), (0x06, 15), (0x86, 15)):
        b = Bus(bytes([0xCB, opcode]))
        cpu = Z80(b)
        trace = cpu.step_timed()
        assert sum(e.tstates for e in trace) == expected_total
        assert [(e.kind, e.tstates) for e in trace][:3] == [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
        ]


def test_z80_timing_matrix_covers_ed_extended_memory_and_block_io():
    cases = {
        0x4B: [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
            ("memory_read", 3),
            ("memory_read", 3),
            ("memory_read", 3),
        ],
        0x43: [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
            ("memory_read", 3),
            ("memory_write", 3),
            ("memory_write", 3),
        ],
        0xA2: [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("internal", 1),
            ("io_read", 4),
            ("memory_write", 3),
        ],
        0xA3: [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("internal", 1),
            ("memory_read", 3),
            ("io_write", 4),
        ],
    }
    for opcode, expected in cases.items():
        b = Bus(bytes([0xED, opcode, 0x00, 0x00]))
        cpu = Z80(b)
        cpu.b = 1
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in trace] == expected


def test_z80_timing_matrix_covers_dd_fd_register_pair_and_absolute_forms():
    cases = {
        0x21: [4, 4, 3, 3],
        0x22: [4, 4, 3, 3, 3, 3],
        0x2A: [4, 4, 3, 3, 3, 3],
        0x23: [4, 4, 2],
        0xE9: [4, 4],
    }
    for prefix in (0xDD, 0xFD):
        for opcode, expected in cases.items():
            b = Bus(bytes([prefix, opcode, 0x00, 0x00]))
            cpu = Z80(b)
            cpu.step_timed()
            assert [e.tstates for e in cpu.last_timing] == expected


def test_z80_timing_matrix_covers_ddcb_fdcb():
    # BIT b,(IX+d)/(IY+d): 20T; RLC/RES/SET indexed memory forms: 23T.
    # The final CB sub-opcode is a normal 3T memory read, not an M1 fetch.
    for prefix in (0xDD, 0xFD):
        for opcode, total in ((0x46, 20), (0x06, 23), (0x86, 23), (0xC6, 23)):
            b = Bus(bytes([prefix, 0xCB, 0x01, opcode]))
            cpu = Z80(b)
            trace = cpu.step_timed()
            assert sum(e.tstates for e in trace) == total
            expected = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 3),
                ("internal", 2),
                ("memory_read", 3),
                ("internal", 1),
            ]
            if (opcode >> 6) != 1:
                expected.append(("memory_write", 3))
            assert [(e.kind, e.tstates) for e in trace] == expected
            assert cpu.r == 2


def test_z80_repeated_dd_fd_cb_prefixes_keep_all_m1_cycles_and_last_index():
    for prefixes, index_value, expected_r in (
        ([0xDD, 0xDD], 0x2000, 3),
        ([0xDD, 0xFD], 0x3000, 3),
        ([0xFD, 0xDD], 0x2000, 3),
    ):
        b = Bus(bytes(prefixes + [0xCB, 0x01, 0x06]))
        cpu = Z80(b)
        cpu.ix = 0x2000
        cpu.iy = 0x3000
        cpu.r = 0
        b.mem[index_value + 1] = 0x80
        trace = cpu.step_timed()
        assert sum(e.tstates for e in trace) == 27
        assert [(e.kind, e.tstates) for e in trace] == [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
            ("memory_read", 3),
            ("internal", 2),
            ("memory_read", 3),
            ("internal", 1),
            ("memory_write", 3),
        ]
        assert cpu.r == expected_r
        assert b.mem[index_value + 1] == 0x01


def test_z80_ddcb_memory_only_form_does_not_write_twice():
    b = Bus(bytes([0xDD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x80
    cpu.step()
    assert b.writes == [(0x2001, 0x01)]
    assert b.mem[0x2000] == 0x00


def test_z80_im0_flag_modifying_opcode_updates_q_from_resulting_flags():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.a = 0x00
    cpu.f = 0x00
    cpu.request_int(0x37)  # SCF supplied directly by the interrupting device.
    cpu.step()
    assert cpu.f & 0x01
    assert cpu.q == cpu.f


def test_z80_im0_interrupt_acknowledges_use_pre_interrupt_pc_on_bus():
    b = Bus(bytes([0x34, 0x12]))
    cpu = Z80(b)
    cpu.pc = 0x4567
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.request_int(0xC3)
    trace = cpu.step_timed()
    assert trace[0].address == 0x4567
    assert cpu.last_tstates[6].signals == ("M1", "MREQ", "RFSH")


def test_z80_im0_executes_interrupt_vector_opcode_and_reads_following_bytes_from_pc():
    b = Bus(bytes([0x34, 0x12]))
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.request_int(0xC3)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace[:2]] == [("int_ack", 7), ("memory_read", 3)]
    assert trace[0].data == 0xC3
    assert cpu.pc == 0x1234
    assert cpu.sp == 0


def test_z80_im0_rst_uses_interrupted_pc_as_return_address():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.pc = 0x2345
    cpu.sp = 0x8000
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.request_int(0xCF)
    trace = cpu.step_timed()
    assert trace[0] == Z80TimingEvent(1, "int_ack", 7, 0x2345, 0xCF, ("M1", "IORQ"), 0x0001, 0, 2)
    assert cpu.pc == 0x0008
    assert cpu.sp == 0x7FFE
    assert b.mem[0x7FFE] == 0x45 and b.mem[0x7FFF] == 0x23


def test_z80_im0_additional_vector_bytes_serialize():
    cpu = Z80(Bus())
    cpu.request_int(0xDD, [0xCB, 0x06])
    state = cpu.save_state()
    restored = Z80(Bus())
    restored.load_state(state)
    assert restored.int_vector == 0xDD
    assert restored.int_vector_bytes == [0xCB, 0x06]


def test_z80_interrupt_vector_state_serializes():
    cpu = Z80(Bus(bytes([0x00])))
    cpu.request_int(0xCF)
    state = cpu.save_state()
    restored = Z80(Bus(bytes([0x00])))
    restored.load_state(state)
    assert restored.pending_int is True
    assert restored.int_vector == 0xCF


def test_z80_call_uses_documented_17t_machine_cycle_decomposition():
    b = Bus(bytes([0xCD, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 4),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert sum(e.tstates for e in trace) == 17


def test_z80_index_prefix_before_call_adds_prefix_cycle_without_changing_call_timing():
    b = Bus(bytes([0xDD, 0xCD, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 4),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert sum(e.tstates for e in trace) == 21


def test_z80_index_prefix_before_conditional_call_preserves_taken_and_not_taken_timing():
    conditions = (
        (0xC4, 0x00),
        (0xCC, 0x40),
        (0xD4, 0x00),
        (0xDC, 0x01),
        (0xE4, 0x00),
        (0xEC, 0x04),
        (0xF4, 0x00),
        (0xFC, 0x80),
    )
    for opcode, true_flags in conditions:
        b = Bus(bytes([0xDD, opcode, 0x34, 0x12]))
        cpu = Z80(b)
        cpu.sp = 0x8000
        cpu.f = true_flags
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in trace] == [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
            ("memory_read", 4),
            ("memory_write", 3),
            ("memory_write", 3),
        ]
        assert sum(e.tstates for e in trace) == 21

        b = Bus(bytes([0xDD, opcode, 0x34, 0x12]))
        cpu = Z80(b)
        cpu.f = (
            true_flags
            ^ {
                0xC4: 0x40,
                0xCC: 0x40,
                0xD4: 0x01,
                0xDC: 0x01,
                0xE4: 0x04,
                0xEC: 0x04,
                0xF4: 0x80,
                0xFC: 0x80,
            }[opcode]
        )
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates) for e in trace] == [
            ("opcode_fetch", 4),
            ("opcode_fetch", 4),
            ("memory_read", 3),
            ("memory_read", 3),
        ]
        assert sum(e.tstates for e in trace) == 14


def test_z80_index_prefix_before_ret_condition_preserves_prefixed_timing():
    b = Bus(bytes([0xDD, 0xC0]))
    cpu = Z80(b)
    cpu.f = 0x40
    cpu.sp = 0x8000
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("internal", 1),
    ]
    assert sum(e.tstates for e in trace) == 9


def test_z80_index_stack_and_sp_timing_matches_manual():
    cases = {
        0xE1: [4, 4, 3, 3],
        0xE3: [4, 4, 3, 4, 3, 5],
        0xF9: [4, 6],
    }
    for prefix in (0xDD, 0xFD):
        for opcode, expected in cases.items():
            b = Bus(bytes([prefix, opcode, 0x00, 0x00]))
            cpu = Z80(b)
            cpu.sp = 0x8000
            b.mem[0x8000] = 0x34
            b.mem[0x8001] = 0x12
            trace = cpu.step_timed()
            assert [e.tstates for e in trace] == expected


def test_z80_ex_sp_hl_timing_matches_manual():
    b = Bus(bytes([0xE3]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    b.mem[0x8000] = 0x34
    b.mem[0x8001] = 0x12
    assert [e.tstates for e in cpu.step_timed()] == [4, 3, 4, 3, 5]


def test_z80_im0_prefix_uses_additional_interrupt_acknowledge_cycle():
    b = Bus()
    b.mem[0x4000:0x4002] = bytes([0x34, 0x12])
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.pc = 0x4000
    cpu.request_int(0xDD, [0xC3])
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.data) for e in trace[:3]] == [
        ("int_ack", 7, 0xDD),
        ("int_ack", 7, 0xC3),
        ("memory_read", 3, 0x34),
    ]
    assert cpu.pc == 0x1234


def test_z80_im0_ld_immediate_leaves_pc_at_pre_interrupt_address():
    b = Bus()
    b.mem[0x5000] = 0x5A
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.pc = 0x5000
    cpu.request_int(0x3E)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.data) for e in trace] == [
        ("int_ack", 7, 0x3E),
        ("memory_read", 3, 0x5A),
    ]
    assert cpu.a == 0x5A
    assert cpu.pc == 0x5000


def test_z80_im0_ddcb_uses_acknowledge_cycles_for_prefix_and_final_opcode():
    b = Bus()
    b.mem[0x4000] = 0x01
    b.mem[0x4001] = 0x06
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.pc = 0x4000
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x80
    cpu.request_int(0xDD, [0xCB, 0x06])
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("int_ack", 7),
        ("int_ack", 7),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
    ]
    assert b.mem[0x2001] == 0x01
    assert cpu.pc == 0x4000


def test_z80_im0_ed_prefix_uses_interrupt_ack_for_final_opcode():
    b = Bus()
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.r = 0
    cpu.request_int(0xED, [0x44])
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.data) for e in trace] == [
        ("int_ack", 7, 0xED),
        ("int_ack", 7, 0x44),
    ]
    assert cpu.a == 0x00
    assert cpu.pc == 0x0000
    assert cpu.r == 0x02


def test_z80_im0_repeated_dd_fd_ed_prefixes_all_acknowledge_and_last_prefix_is_consumed():
    b = Bus()
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.r = 0
    cpu.request_int(0xDD, [0xFD, 0xED, 0x44])
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.data) for e in trace] == [
        ("int_ack", 7, 0xDD),
        ("int_ack", 7, 0xFD),
        ("int_ack", 7, 0xED),
        ("int_ack", 7, 0x44),
    ]
    assert cpu.a == 0x00
    assert cpu.r == 0x04


def test_z80_im0_prefix_acknowledge_waits_apply_to_each_prefix_cycle():
    b = Bus()
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.wait_states = 1
    cpu.request_int(0xDD, [0xED, 0x44])
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.data) for e in trace] == [
        ("int_ack", 8, 0xDD),
        ("int_ack", 8, 0xED),
        ("int_ack", 8, 0x44),
    ]
    assert cpu.r == 0x03


def test_z80_im0_call_uses_pre_interrupt_pc_as_return_address():
    b = Bus()
    b.mem[0x6000:0x6002] = bytes([0x34, 0x12])
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.pc = 0x6000
    cpu.sp = 0x8000
    cpu.request_int(0xCD)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("int_ack", 7),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert cpu.pc == 0x1234
    assert cpu.sp == 0x7FFE
    assert b.mem[0x7FFE] == 0x00 and b.mem[0x7FFF] == 0x60


def test_z80_busreq_sampler_uses_last_external_cycle_at_instruction_boundary():
    b = Bus(bytes([0x01, 0x34, 0x12]))
    cpu = Z80(b)
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: samples.append((machine_cycle, final_tstate)) or True
    )
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("busack", 0),
    ]
    assert samples == [(3, 3)]
    assert cpu.busack is True
    assert cpu.pc == 3
    assert (cpu.b, cpu.c) == (0x12, 0x34)


def test_z80_busreq_sampler_accepts_after_halt_refresh_and_defers_interrupt():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    cpu.iff1 = True
    cpu.request_nmi()
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or len(samples) == 1
        )
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[-1].kind == "busack"
    assert samples == [(1, 4)]
    assert cpu.busack is True
    assert cpu.pending_nmi is True
    assert cpu.pc == 1
    cpu.release_bus()
    trace = cpu.step_timed()
    assert trace[0].kind == "nmi_ack"
    assert cpu.busack is False
    assert cpu.pending_nmi is False
    assert cpu.pc == 0x66


def test_z80_busreq_while_halted_completes_refresh_before_busack():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()  # execute HALT
    cpu.request_bus()

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("halt_refresh", 4), ("busack", 0)]
    assert cpu.halted is True
    assert cpu.busack is True
    assert cpu.r == 0x02
    assert cpu.last_tstates[-1].high_impedance is True


def test_z80_busreq_during_halt_defers_pending_interrupt_until_bus_release():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step_timed()  # execute HALT
    cpu.request_int()
    cpu.request_bus()

    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[-1].kind == "busack"
    assert cpu.halted is True
    assert cpu.busack is True
    assert cpu.pending_int is True

    cpu.release_bus()
    trace = cpu.step_timed()  # bus returns; HALT refresh samples the pending INT
    assert trace[0].kind == "halt_refresh"
    assert cpu.halted is False
    assert cpu.pending_int is True

    trace = cpu.step_timed()  # acknowledge begins on the following boundary
    assert trace[0].kind == "int_ack"
    assert cpu.pending_int is False
    assert cpu.pc == 0x0038


def test_z80_block_transfer_search_and_io_use_exact_m_cycle_sequences():
    cases = {
        0xA0: [4, 4, 3, 5],  # LDI
        0xA8: [4, 4, 3, 5],  # LDD
        0xB0: [4, 4, 3, 5, 5],  # LDIR, repeat
        0xB8: [4, 4, 3, 5, 5],  # LDDR, repeat
        0xA1: [4, 4, 3, 5],  # CPI
        0xA9: [4, 4, 3, 5],  # CPD
        0xB1: [4, 4, 3, 5, 5],  # CPIR, repeat
        0xB9: [4, 4, 3, 5, 5],  # CPDR, repeat
        0xA2: [4, 4, 1, 4, 3],  # INI
        0xAA: [4, 4, 1, 4, 3],  # IND
        0xB2: [4, 4, 1, 4, 3, 5],  # INIR, repeat
        0xBA: [4, 4, 1, 4, 3, 5],  # INDR, repeat
        0xA3: [4, 4, 1, 3, 4],  # OUTI
        0xAB: [4, 4, 1, 3, 4],  # OUTD
        0xB3: [4, 4, 1, 3, 4, 5],  # OTIR, repeat
        0xBB: [4, 4, 1, 3, 4, 5],  # OTDR, repeat
    }
    for opcode, expected in cases.items():
        b = Bus(bytes([0xED, opcode]))
        cpu = Z80(b)
        cpu.b = 2
        cpu.c = 1
        cpu.a = 0xFF
        cpu.hl = 0x1000
        cpu.de = 0x2000
        b.mem[0x1000] = 0x01
        trace = cpu.step_timed()
        assert [e.tstates for e in trace] == expected


def test_z80_ed_rrd_rld_exact_machine_cycle_timing():
    b = Bus(bytes([0xED, 0x67, 0xED, 0x6F, 0x76]))
    b.mem[0x2000] = 0x34
    cpu = Z80(b)
    cpu.hl = 0x2000
    cpu.a = 0x12

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("internal", 4),
        ("memory_write", 3),
    ]
    assert sum(e.tstates for e in trace) == 18

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("internal", 4),
        ("memory_write", 3),
    ]
    assert sum(e.tstates for e in trace) == 18


def test_z80_ed_absolute_register_pair_load_store_exact_timing():
    b = Bus(
        bytes(
            [
                0xED,
                0x43,
                0x00,
                0x20,  # LD (2000h),BC
                0xED,
                0x4B,
                0x00,
                0x20,  # LD BC,(2000h)
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    cpu.b, cpu.c = 0x12, 0x34

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert sum(e.tstates for e in trace) == 20
    assert b.mem[0x2000] == 0x34 and b.mem[0x2001] == 0x12

    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_read", 3),
    ]
    assert sum(e.tstates for e in trace) == 20
    assert (cpu.b, cpu.c) == (0x12, 0x34)


def test_z80_repeated_index_prefixes_last_prefix_wins_and_keep_timing():
    cases = [
        ([0xDD, 0xFD, 0x21, 0x34, 0x12], 18, 0x1234, "iy"),
        ([0xFD, 0xDD, 0x21, 0x78, 0x56], 18, 0x5678, "ix"),
    ]
    for program, total, value, selected in cases:
        b = Bus(bytes(program))
        cpu = Z80(b)
        trace = cpu.step_timed()
        assert sum(e.tstates for e in trace) == total
        assert [e.tstates for e in trace] == [4, 4, 4, 3, 3]
        if selected == "ix":
            assert cpu.ix == value and cpu.iy == 0
        else:
            assert cpu.iy == value and cpu.ix == 0


def test_z80_multiple_index_prefixes_before_e9_use_last_prefix():
    b = Bus(bytes([0xDD, 0xFD, 0xE9]))
    cpu = Z80(b)
    cpu.iy = 0x3456
    cpu.ix = 0x789A
    trace = cpu.step_timed()
    assert [e.tstates for e in trace] == [4, 4, 4]
    assert cpu.pc == 0x3456


def test_z80_exhaustive_repeated_dd_fd_prefix_matrix_last_prefix_and_r():
    # Every DD/FD byte is an M1 refresh, but only the final prefix selects IX/IY.
    from itertools import product

    for count in range(1, 5):
        for prefixes in product((0xDD, 0xFD), repeat=count):
            b = Bus(bytes(prefixes + (0x21, 0x34, 0x12)))
            cpu = Z80(b)
            cpu.r = 0
            cpu.step()
            assert cpu.r == count + 1
            if prefixes[-1] == 0xDD:
                assert cpu.ix == 0x1234 and cpu.iy == 0
            else:
                assert cpu.iy == 0x1234 and cpu.ix == 0


def test_z80_ddcb_fdcb_intrinsic_cycles_stay_separate_from_wait_states():
    # DDCB/FDCB has a normal 3T displacement read, a normal 3T
    # sub-opcode memory read, a CPU-internal 2T address/decode interval,
    # a 3T operand access, and a CPU-internal 1T execution interval.
    # External WAIT must extend only the actual memory cycles.
    cases = (
        (0xDD, 0x06, 0x2001),  # RLC (IX+d),r
        (0xFD, 0x46, 0x3001),  # BIT 0,(IY+d)
    )
    for prefix, opcode, address in cases:
        b = Bus(bytes([prefix, 0xCB, 0x01, opcode]))
        cpu = Z80(b)
        if prefix == 0xDD:
            cpu.ix = address - 1
        else:
            cpu.iy = address - 1
        b.mem[address] = 0x80
        cpu.set_wait_states(1)
        trace = cpu.step_timed()
        assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == (
            [
                ("opcode_fetch", 5, 1, 0),
                ("opcode_fetch", 5, 1, 0),
                ("memory_read", 4, 1, 0),
                ("memory_read", 4, 1, 0),
                ("internal", 2, 0, 2),
                ("memory_read", 4, 1, 0),
                ("internal", 1, 0, 1),
            ]
            if (opcode >> 6) == 1
            else [
                ("opcode_fetch", 5, 1, 0),
                ("opcode_fetch", 5, 1, 0),
                ("memory_read", 4, 1, 0),
                ("memory_read", 4, 1, 0),
                ("internal", 2, 0, 2),
                ("memory_read", 4, 1, 0),
                ("internal", 1, 0, 1),
                ("memory_write", 4, 1, 0),
            ]
        )
        internal = [t for t in cpu.last_tstates if t.internal]
        assert len(internal) == (3 if (opcode >> 6) == 1 else 3)
        assert all(not t.wait for t in internal)


def test_z80_repeated_dd_fd_cb_timing_preserves_ddcb_internal_cycles():
    # Repeated DD/FD prefixes add one 4T M1 each; the underlying DDCB/FDCB
    # instruction keeps its normal displacement/final-opcode/operand timing.
    for count in range(1, 5):
        prefixes = [0xDD if count % 2 else 0xFD] * count
        b = Bus(bytes(prefixes + [0xCB, 0x01, 0x06]))
        cpu = Z80(b)
        cpu.ix = 0x2000
        cpu.iy = 0x3000
        address = cpu.ix if prefixes[-1] == 0xDD else cpu.iy
        b.mem[address + 1] = 0x80
        trace = cpu.step_timed()
        expected = [("opcode_fetch", 4)] * (count + 1) + [
            ("memory_read", 3),
            ("memory_read", 3),
            ("internal", 2),
            ("memory_read", 3),
            ("internal", 1),
            ("memory_write", 3),
        ]
        assert [(event.kind, event.tstates) for event in trace] == expected
        assert sum(event.tstates for event in trace) == 23 + ((count - 1) * 4)


def test_z80_exhaustive_repeated_dd_fd_cb_matrix_last_prefix_and_r():
    from itertools import product

    for count in range(1, 5):
        for prefixes in product((0xDD, 0xFD), repeat=count):
            b = Bus(bytes(prefixes + (0xCB, 0x01, 0x06)))
            cpu = Z80(b)
            cpu.r = 0
            cpu.ix = 0x2000
            cpu.iy = 0x3000
            address = cpu.ix if prefixes[-1] == 0xDD else cpu.iy
            b.mem[address + 1] = 0x80
            cpu.step()
            assert cpu.r == count + 1
            assert b.mem[address + 1] == 0x01


class _InterruptAtAddressBus(Bus):
    def __init__(self, data, trigger_address, trigger_nmi=False):
        super().__init__(data)
        self.cpu = None
        self.trigger_address = trigger_address
        self.trigger_nmi = trigger_nmi
        self.triggered = False

    def read_program(self, address):
        value = super().read_program(address)
        if self.cpu is not None and address == self.trigger_address and not self.triggered:
            self.triggered = True
            if self.trigger_nmi:
                self.cpu.request_nmi()
            else:
                self.cpu.request_int(0xFF)
        return value


def test_z80_int_and_nmi_are_not_accepted_between_repeated_dd_fd_prefixes():
    from itertools import product

    for count in range(1, 5):
        for prefixes in product((0xDD, 0xFD), repeat=count):
            for trigger_nmi in (False, True):
                b = _InterruptAtAddressBus(
                    bytes(prefixes + (0x21, 0x34, 0x12, 0x00)), count - 1, trigger_nmi
                )
                cpu = Z80(b)
                b.cpu = cpu
                cpu.iff1 = cpu.iff2 = True
                cpu.r = 0
                cpu.step()
                assert b.triggered
                assert cpu.pc == count + 3
                assert cpu.r == count + 1
                if trigger_nmi:
                    assert cpu.pending_nmi and cpu.pending_int is False
                else:
                    assert cpu.pending_int and cpu.pending_nmi is False
                assert not cpu.halted


def test_z80_int_and_nmi_are_not_accepted_inside_ddcb_prefix_sequence():
    for trigger_nmi in (False, True):
        b = _InterruptAtAddressBus(bytes([0xDD, 0xCB, 0x01, 0x06, 0x00]), 1, trigger_nmi)
        cpu = Z80(b)
        b.cpu = cpu
        cpu.iff1 = cpu.iff2 = True
        cpu.ix = 0x2000
        cpu.r = 0
        b.mem[0x2001] = 0x80
        cpu.step()
        assert b.triggered
        assert cpu.pc == 0x0004
        assert cpu.r == 2
        if trigger_nmi:
            assert cpu.pending_nmi and cpu.pending_int is False
        else:
            assert cpu.pending_int and cpu.pending_nmi is False
        assert b.mem[0x2001] == 0x01


def test_z80_im0_repeated_prefix_refresh_count_matches_supplied_m1_cycles():
    from itertools import product

    for count in range(1, 5):
        for prefixes in product((0xDD, 0xFD), repeat=count):
            b = Bus()
            cpu = Z80(b)
            cpu.im = 0
            cpu.iff1 = cpu.iff2 = True
            cpu.r = 0
            cpu.request_int(prefixes[0], list(prefixes[1:]) + [0x00])
            cpu.step()
            assert cpu.r == count + 1
            assert cpu.pc == 0


def test_z80_dd_fd_prefixes_are_canceled_by_ed_and_keep_their_m1_cycles():
    for prefixes, expected_total in [([0xDD], 12), ([0xFD], 12), ([0xDD, 0xFD], 16)]:
        b = Bus(
            bytes(prefixes + [0xED, 0x44, 0x76])
        )  # NEG; DD/FD must not turn it into an IX/IY operation.
        cpu = Z80(b)
        cpu.a = 0x03
        trace = cpu.step_timed()
        assert [e.tstates for e in trace] == [4] * len(prefixes) + [4, 4]
        assert sum(e.tstates for e in trace) == expected_total
        assert cpu.a == 0xFD


def test_z80_dd_prefix_before_ed_absolute_load_does_not_retarget_hl():
    b = Bus(bytes([0xDD, 0xED, 0x4B, 0x00, 0x20]))
    b.mem[0x2000] = 0x34
    b.mem[0x2001] = 0x12
    cpu = Z80(b)
    trace = cpu.step_timed()
    # The ignored DD is its own 4T M1, then ED (4T M1), the 4B sub-opcode
    # (4T M1), two operand reads and two data reads: 24T, like DD ED 44.
    assert [e.tstates for e in trace] == [4, 4, 4, 3, 3, 3, 3]
    assert [e.address for e in trace][:3] == [0, 1, 2]
    assert sum(e.tstates for e in trace) == 24
    assert (cpu.b, cpu.c) == (0x12, 0x34)
    assert (cpu.h, cpu.l) == (0, 0)


def test_z80_q_controls_scf_ccf_undocumented_xy_flags():
    # A prior flag-modifying instruction makes Q equal to the resulting F.
    # SCF/CCF then source X/Y from A when Q is nonzero; a flag-neutral
    # instruction clears Q, making the source A | F instead.
    b = Bus(
        bytes(
            [
                0x3E,
                0x08,  # A = 08h
                0xA0,  # AND B (B=00): F=54h, Q=54h
                0x3E,
                0x00,  # LD A,00h: Q remains 54h
                0x37,  # SCF: X/Y come from A => 00h
                0x3E,
                0x08,  # LD A,08h, Q remains SCF result
                0x3F,  # CCF: X/Y come from A => 08h
                0x76,
            ]
        )
    )
    cpu = Z80(b)
    cpu.b = 0x00
    for _ in range(6):
        cpu.step()
    assert cpu.f & 0x28 == 0x08


def test_z80_q_clears_after_flag_neutral_instruction():
    cpu = Z80(Bus(bytes([0x3E, 0x00, 0x37, 0x76])))
    cpu.f = 0x20
    cpu.q = 0x20
    cpu.step()  # LD A,00: flag-neutral instructions clear Q at completion.
    assert cpu.q == 0
    cpu.step()  # SCF: Q=0 means X/Y come from A | F => 28h.
    assert cpu.f & 0x28 == 0x20


def test_z80_q_is_serialized_with_cpu_state():
    cpu = Z80(Bus(bytes([0x37])))
    cpu.f = 0x20
    cpu.q = 0x20
    state = cpu.save_state()
    restored = Z80(Bus(bytes([0x37])))
    restored.load_state(state)
    assert restored.q == 0x20


def test_z80_dd_fd_prefix_before_scf_ccf_clears_q_dependency():
    for prefix, scf_ccf in ((0xDD, 0x37), (0xFD, 0x3F)):
        b = Bus(
            bytes(
                [
                    0x3E,
                    0x00,  # A=00h
                    0x06,
                    0x27,  # B=27h
                    0x04,  # INC B -> 28h, setting Q/F X/Y
                    prefix,
                    scf_ccf,  # DD/FD is the flag-neutral predecessor
                    0x76,
                ]
            )
        )
        cpu = Z80(b)
        cpu.step()
        cpu.step()
        cpu.step()
        assert cpu.q == cpu.f and cpu.q != 0
        cpu.step()
        assert cpu.f & 0x28 == 0x28


def test_z80_wz_updates_for_indirect_and_absolute_memory_forms():
    cases = (
        (bytes([0x01, 0x34, 0x12, 0x0A, 0x21, 0x00, 0x40, 0xCB, 0x46]), 0x1235),  # LD A,(BC)
        (bytes([0x11, 0x34, 0x12, 0x1A, 0x21, 0x00, 0x40, 0xCB, 0x46]), 0x1235),  # LD A,(DE)
        (bytes([0x3E, 0x28, 0x32, 0x34, 0x12, 0x21, 0x00, 0x40, 0xCB, 0x46]), 0x2835),  # LD (nn),A
        (bytes([0x2A, 0x34, 0x12, 0x21, 0x00, 0x40, 0xCB, 0x46]), 0x1235),  # LD HL,(nn)
        (bytes([0x22, 0x34, 0x12, 0x21, 0x00, 0x40, 0xCB, 0x46]), 0x1235),  # LD (nn),HL
    )
    for program, expected_wz in cases:
        b = Bus(program)
        b.mem[0x1234] = 0x78
        b.mem[0x1235] = 0x56
        cpu = Z80(b)
        for _ in range(len(program) - 1):
            cpu.step()
            if cpu.pc == len(program) - 1:
                break
        assert cpu.wz_valid
        assert cpu.wz == expected_wz
        assert cpu.f & 0x28 == (expected_wz >> 8) & 0x28


def test_z80_wz_updates_for_control_transfer_targets():
    cases = (
        (bytes([0xC3, 0x34, 0x12]), 0x1234),
        (bytes([0xCD, 0x34, 0x12]), 0x1234),
        (bytes([0xCA, 0x34, 0x12]), 0x1234),
    )
    for program, expected_wz in cases:
        b = Bus(program)
        cpu = Z80(b)
        if program[0] == 0xCA:
            cpu.f = 0x00
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected_wz


def test_z80_ed_absolute_load_store_forms_update_wz():
    cases = (
        (bytes([0x01, 0x34, 0x12, 0xED, 0x4B, 0x00, 0x20]), 0x2001),  # LD BC,(nn)
        (bytes([0x11, 0x34, 0x12, 0xED, 0x5B, 0x00, 0x20]), 0x2001),  # LD DE,(nn)
        (bytes([0x21, 0x34, 0x12, 0xED, 0x6B, 0x00, 0x20]), 0x2001),  # LD HL,(nn)
        (bytes([0xED, 0x43, 0x00, 0x20]), 0x2001),  # LD (nn),BC
        (bytes([0xED, 0x53, 0x00, 0x20]), 0x2001),  # LD (nn),DE
        (bytes([0xED, 0x63, 0x00, 0x20]), 0x2001),  # LD (nn),HL
        (bytes([0xED, 0x73, 0x00, 0x20]), 0x2001),  # LD (nn),SP
    )
    for program, expected_wz in cases:
        b = Bus(program)
        b.mem[0x2000:0x2002] = bytes([0x78, 0x56])
        cpu = Z80(b)
        cpu.step()
        if len(program) > 4:
            cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected_wz


def test_z80_jp_indexed_does_not_update_wz():
    for prefix, attr in ((0xDD, "ix"), (0xFD, "iy")):
        b = Bus(bytes([prefix, 0xE9]))
        cpu = Z80(b)
        setattr(cpu, attr, 0x4567)
        cpu.wz = 0xA5C3
        cpu.wz_valid = True
        cpu.step()
        assert cpu.pc == 0x4567
        assert cpu.wz == 0xA5C3


def test_z80_memptr_bit_hl_uses_pre_add_high_byte():
    b = Bus(
        bytes(
            [
                0x21,
                0xFF,
                0x28,  # HL = 28FFh
                0x01,
                0x01,
                0x00,  # BC = 0001h
                0x09,  # ADD HL,BC -> 2900h; WZ retains 28FFh
                0xCB,
                0x46,  # BIT 0,(HL), memory is zero
            ]
        )
    )
    cpu = Z80(b)
    b.mem[0x2900] = 0x00
    for _ in range(4):
        cpu.step()
    assert cpu.wz == 0x2900
    assert cpu.f & 0x28 == 0x28


def test_z80_wz_for_16bit_arithmetic_is_old_destination_plus_one():
    cases = (
        (bytes([0x21, 0xFF, 0x28, 0x01, 0x01, 0x00, 0x09]), 0x2900),
        (bytes([0x21, 0xFF, 0x28, 0xED, 0x4A]), 0x2900),
        (bytes([0x21, 0xFF, 0x28, 0xED, 0x42]), 0x2900),
    )
    for program, expected in cases:
        cpu = Z80(Bus(program))
        cpu.f = 1 if program[-1] in (0x4A, 0x42) else 0
        cpu.step()
        cpu.step()
        if program[3] == 0x01:
            cpu.step()
            cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected


def test_z80_cpi_cpd_and_terminal_cpir_cpdr_update_wz_incrementally():
    for opcode, expected_delta in ((0xA1, 1), (0xA9, -1), (0xB1, 1), (0xB9, -1)):
        b = Bus(
            bytes([0x3E, 0x10, 0x3A, 0x00, 0x20, 0x21, 0x00, 0x30, 0x01, 0x01, 0x00, 0xED, opcode])
        )
        b.mem[0x2000] = 0x10
        cpu = Z80(b)
        for _ in range(4):
            cpu.step()
        prior = cpu.wz
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == ((prior + expected_delta) & 0xFFFF)


def test_z80_terminal_block_io_sets_wz_from_documented_bc_phase():
    # INI/IND use BC before B is decremented; OUTI/OUTD use BC after it.
    cases = ((0xA2, 0x1201), (0xAA, 0x11FF), (0xA3, 0x1101), (0xAB, 0x10FF))
    for opcode, expected in cases:
        b = Bus(bytes([0xED, opcode]))
        cpu = Z80(b)
        cpu.b, cpu.c = 0x12, 0x00
        cpu.h, cpu.l = 0x30, 0x00
        b.mem[0x3000] = 0x20
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected


def test_z80_memptr_bit_hl_uses_taken_jr_target():
    b = Bus()
    b.mem[0x27FE:0x2800] = bytes([0x18, 0x00])
    b.mem[0x2800:0x2802] = bytes([0xCB, 0x46])
    cpu = Z80(b)
    cpu.pc = 0x27FE
    b.mem[0x1000] = 0x00
    cpu.h, cpu.l = 0x10, 0x00
    cpu.step()
    cpu.step()
    assert cpu.wz == 0x2800
    assert cpu.f & 0x28 == 0x28


def test_z80_memptr_is_serialized_with_cpu_state():
    cpu = Z80(Bus())
    cpu.wz = 0xA5C3
    state = cpu.save_state()
    restored = Z80(Bus())
    restored.load_state(state)
    assert restored.wz == 0xA5C3


def test_z80_repeating_block_io_sets_wz_to_second_opcode_byte():
    b = Bus(
        bytes(
            [
                0x06,
                0x02,  # B=2
                0x0E,
                0x10,  # C=10h
                0x21,
                0x00,
                0x20,  # HL=2000h
                0xED,
                0xB2,  # INIR
                0x76,
            ]
        ),
        {0x0210: 0x00, 0x0110: 0x00},
    )
    cpu = Z80(b)
    run(cpu, 5)
    assert cpu.b == 0
    assert cpu.pc == 0x0009
    assert cpu.wz_valid
    assert cpu.wz == 0x0111


def test_z80_repeating_block_transfer_sets_wz_to_second_opcode_byte():
    b = Bus(
        bytes(
            [
                0x21,
                0x00,
                0x20,  # HL=2000h
                0x11,
                0x00,
                0x30,  # DE=3000h
                0x01,
                0x02,
                0x00,  # BC=2
                0xED,
                0xB0,  # LDIR
                0x76,
            ]
        )
    )
    b.mem[0x2000] = 0x55
    b.mem[0x2001] = 0xAA
    cpu = Z80(b)
    run(cpu, 5)
    assert cpu.b == 0 and cpu.c == 0
    assert cpu.wz_valid
    assert cpu.wz == 0x000A


def test_z80_index_prefix_immediate_load_targets_ixh_ixl_and_iyh_iyl():
    for prefix, attr in ((0xDD, "ix"), (0xFD, "iy")):
        b = Bus(bytes((prefix, 0x26, 0xA5, prefix, 0x2E, 0x5A)))
        cpu = Z80(b)
        cpu.step()
        assert getattr(cpu, attr) == 0xA500
        cpu.step()
        assert getattr(cpu, attr) == 0xA55A


def test_z80_flag_modifying_operations_update_q_for_scf_ccf():
    cases = (
        (bytes((0xAF, 0x37)), 1),  # XOR A
        (bytes((0x3E, 0x28, 0x2F, 0x37)), 2),  # CPL
        (bytes((0x3E, 0x28, 0x27, 0x37)), 2),  # DAA
        (bytes((0xED, 0x57, 0x37)), 1),  # LD A,I
        (bytes((0xED, 0x5F, 0x37)), 1),  # LD A,R
    )
    for program, modifier_steps in cases:
        b = Bus(program)
        cpu = Z80(b)
        cpu.i = 0x28
        cpu.r = 0x28
        for _ in range(modifier_steps):
            cpu.step()
        assert cpu.q == cpu.f
        cpu.step()
        assert cpu.q == cpu.f


def test_z80_pop_af_does_not_set_q_dependency():
    b = Bus(bytes((0xF1, 0x37)))
    cpu = Z80(b)
    cpu.sp = 0x8000
    b.mem[0x8000] = 0x28
    b.mem[0x8001] = 0x12
    cpu.q = 0x01
    cpu.step()
    assert cpu.f == 0x28
    assert cpu.q == 0
    cpu.step()
    assert cpu.f & 0x28 == 0x28


def test_z80_indexed_memory_operations_update_memptr_to_effective_address():
    cases = [
        (bytes([0xDD, 0x34, 0x05]), 0x2005),
        (bytes([0xFD, 0x36, 0xF0, 0xAA]), 0x20F0),
        (bytes([0xDD, 0x86, 0x05]), 0x2005),
        (bytes([0xFD, 0x46, 0x05]), 0x2105),
        (bytes([0xDD, 0xCB, 0x05, 0x46]), 0x2005),
    ]
    for program, expected in cases:
        b = Bus(program)
        cpu = Z80(b)
        cpu.ix = 0x2000
        cpu.iy = 0x2100
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected


def test_z80_ed_memptr_edges_for_io_rrd_rld_and_exchange():
    cases = [
        (bytes([0xED, 0x40]), 0x1201, 0x12, 0x00),  # IN B,(C)
        (bytes([0xED, 0x41]), 0x1201, 0x12, 0x00),  # OUT (C),B
        (bytes([0xED, 0x67]), 0x3001, 0x12, 0x34),  # RRD
        (bytes([0xED, 0x6F]), 0x3001, 0x12, 0x34),  # RLD
        (bytes([0xE3]), 0x0000, 0x00, 0x00),  # EX (SP),HL
    ]
    for program, expected_wz, a, mem in cases:
        b = Bus(program)
        cpu = Z80(b)
        cpu.b, cpu.c = 0x12, 0x00
        cpu.h, cpu.l = 0x30, 0x00
        cpu.sp = 0x4000
        cpu.a = a
        b.mem[0x3000] = mem
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected_wz


def test_z80_memptr_absolute_store_a_uses_a_high_byte_and_incremented_low_byte():
    b = Bus(bytes([0x3E, 0x28, 0x32, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.step()
    cpu.step()
    assert cpu.wz_valid
    assert cpu.wz == 0x2835


@pytest.mark.parametrize("opcode", (0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8))
def test_z80_conditional_return_memptr_updates_only_when_taken(opcode):
    condition = (opcode >> 3) & 7
    masks = (0x40, 0x40, 0x01, 0x01, 0x04, 0x04, 0x80, 0x80)
    mask = masks[condition]
    true_flags = 0 if condition % 2 == 0 else mask
    for taken in (False, True):
        b = Bus(bytes([opcode]))
        cpu = Z80(b)
        cpu.sp = 0x4000
        cpu.f = true_flags if taken else true_flags ^ mask
        cpu.wz = 0xA55A
        cpu.wz_valid = True
        b.mem[0x4000:0x4002] = bytes([0x34, 0x12])
        cpu.step()
        assert cpu.pc == (0x1234 if taken else 0x0001)
        assert cpu.wz == (0x1234 if taken else 0xA55A)


@pytest.mark.parametrize("opcode", (0x4D, 0x45, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D))
def test_z80_reti_retn_aliases_set_memptr_to_popped_target(opcode):
    b = Bus(bytes([0xED, opcode]))
    cpu = Z80(b)
    cpu.sp = 0x4000
    cpu.wz = 0xA55A
    cpu.wz_valid = True
    b.mem[0x4000:0x4002] = bytes([0x78, 0x56])
    cpu.step()
    assert cpu.pc == 0x5678
    assert cpu.wz_valid and cpu.wz == 0x5678


def test_z80_memptr_ret_is_popped_target():
    b = Bus(bytes([0xC9]))
    cpu = Z80(b)
    cpu.sp = 0x4000
    b.mem[0x4000] = 0x34
    b.mem[0x4001] = 0x12
    cpu.step()
    assert cpu.pc == 0x1234
    assert cpu.wz == 0x1234


def test_z80_memptr_ex_sp_hl_uses_new_hl():
    b = Bus(bytes([0xE3]))
    cpu = Z80(b)
    cpu.h, cpu.l = 0x12, 0x34
    cpu.sp = 0x4000
    b.mem[0x4000] = 0x78
    b.mem[0x4001] = 0x56
    cpu.step()
    assert cpu._hl() == 0x5678
    assert cpu.wz == 0x5678


def test_z80_immediate_io_memptr_uses_pre_instruction_a():
    b = Bus(bytes([0x3E, 0x12, 0xDB, 0x34, 0x3E, 0x56, 0xD3, 0x78]))
    cpu = Z80(b)
    cpu.step()
    b.ports[0x1234] = 0x56
    cpu.step()
    assert cpu.a == 0x56
    assert cpu.wz == 0x1235
    cpu.step()
    cpu.step()
    assert cpu.wz == 0x5679


def test_z80_memptr_ex_sp_uses_original_stack_word_for_hl_and_indexed_forms():
    cases = (
        (bytes([0xE3]), 0x5678, "hl"),
        (bytes([0xDD, 0xE3]), 0x5678, "ix"),
        (bytes([0xFD, 0xE3]), 0x5678, "iy"),
    )
    for program, expected_wz, register in cases:
        b = Bus(program)
        b.mem[0x4000] = 0x78
        b.mem[0x4001] = 0x56
        cpu = Z80(b)
        cpu.sp = 0x4000
        if register == "hl":
            cpu.h, cpu.l = 0x12, 0x34
        else:
            setattr(cpu, register, 0x1234)
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected_wz
        if register == "hl":
            assert cpu.h == 0x56 and cpu.l == 0x78
        else:
            assert getattr(cpu, register) == 0x5678


def test_z80_memptr_rst_uses_pre_rst_pc():
    for opcode, vector in ((0xC7, 0x0000), (0xCF, 0x0008), (0xD7, 0x0010), (0xFF, 0x0038)):
        cpu = Z80(Bus(bytes([opcode])))
        cpu.pc = 0x0000
        cpu.sp = 0x5000
        cpu.step()
        assert cpu.pc == vector
        assert cpu.wz_valid
        assert cpu.wz == 0x0001


def test_z80_repeating_block_transfer_repeat_cycle_folds_pc_xy_into_flags():
    b = Bus()
    b.mem[0x2800:0x2802] = bytes([0xED, 0xB0])
    b.mem[0x3000] = 0x2E
    cpu = Z80(b)
    cpu.pc = 0x2800
    cpu.a = 0xDE
    cpu.h, cpu.l = 0x30, 0x00
    cpu.d, cpu.e = 0x40, 0x00
    cpu.b, cpu.c = 0x00, 0x02
    cpu.step()
    assert cpu.pc == 0x2800
    assert cpu.wz == 0x2801
    assert cpu.f & 0x28 == 0x28
    assert cpu.q == cpu.f


def test_z80_repeating_cpir_repeat_cycle_folds_pc_xy_into_flags():
    b = Bus()
    b.mem[0x2800:0x2802] = bytes([0xED, 0xB1])
    b.mem[0x3000] = 0x20
    cpu = Z80(b)
    cpu.pc = 0x2800
    cpu.a = 0xDE
    cpu.h, cpu.l = 0x30, 0x00
    cpu.b, cpu.c = 0x00, 0x02
    cpu.step()
    assert cpu.pc == 0x2800
    assert cpu.wz == 0x2801
    assert cpu.f & 0x28 == 0x28
    assert cpu.q == cpu.f


def test_z80_repeating_block_io_repeat_cycle_folds_pc_xy_into_flags():
    b = Bus()
    b.mem[0x2800:0x2802] = bytes([0xED, 0xB2])
    b.ports[0x0210] = 0x80
    cpu = Z80(b)
    cpu.pc = 0x2800
    cpu.b, cpu.c = 0x02, 0x10
    cpu.h, cpu.l = 0x30, 0x00
    cpu.step()
    assert cpu.pc == 0x2800
    assert cpu.wz == 0x2801
    assert cpu.f & 0x28 == 0x28
    assert cpu.q == cpu.f


def test_z80_dd_fd_prefix_cancellation_before_ed_preserves_ed_semantics_and_q():
    for prefix in (0xDD, 0xFD):
        b = Bus(bytes([prefix, 0xED, 0x44]))
        cpu = Z80(b)
        cpu.a = 0x01
        cpu.f = 0x00
        cpu.q = 0x00
        cpu.step()
        assert cpu.a == 0xFF
        assert cpu.f & 0xFF == 0xBB
        assert cpu.q == cpu.f
        assert cpu.r == 0x03


def test_z80_multiple_dd_fd_prefixes_last_index_prefix_wins_before_main_opcode():
    b = Bus(bytes([0xDD, 0xFD, 0x21, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.step()
    assert cpu.iy == 0x1234
    assert cpu.ix == 0x0000
    assert cpu.r == 0x03


def test_z80_dd_fd_prefixes_before_ed_do_not_modify_ed_hl_operation():
    b = Bus(bytes([0xDD, 0xFD, 0xED, 0x6A]))
    cpu = Z80(b)
    cpu.h, cpu.l = 0x12, 0x34
    cpu.b, cpu.c = 0x00, 0x01
    cpu.f = 0x00
    cpu.step()
    assert cpu.h == 0x24 and cpu.l == 0x68
    assert cpu.ix == 0x0000 and cpu.iy == 0x0000
    assert cpu.r == 0x04


def test_z80_dd_fd_prefix_sequence_before_cb_is_not_treated_as_indexed_cb():
    b = Bus(bytes([0xDD, 0xFD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.ix = 0x2000
    cpu.iy = 0x3000
    b.mem[0x3001] = 0x80
    b.mem[0x2001] = 0x40
    cpu.step()
    assert b.mem[0x3001] == 0x01
    assert b.mem[0x2001] == 0x40
    assert cpu.r == 0x03


def test_z80_nmi_preempts_ei_delay_but_maskable_int_does_not():
    b = Bus(bytes([0xFB, 0x00, 0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step()  # EI
    cpu.request_int()
    cpu.request_nmi()
    trace = cpu.step_timed()  # NMI is independent of the EI maskable delay.
    assert trace[0].kind == "nmi_ack"
    assert cpu.pc == 0x0066 and not cpu.pending_nmi and cpu.pending_int
    assert cpu.iff1 is False and cpu.iff2 is True


def test_z80_im0_supplied_prefix_sequence_uses_pre_interrupt_operand_pc():
    b = Bus(bytes([0x34, 0x12]))
    cpu = Z80(b)
    cpu.pc = 0x0000
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 0
    cpu.request_int(0xDD, [0x21])
    cpu.step_timed()
    assert cpu.pc == 0x0000
    assert cpu.ix == 0x1234
    assert cpu.sp == 0x8000
    assert cpu.r == 0x02


def test_z80_indexed_8bit_register_substitution_matrix():
    cases = ((0xDD, "ix", 0x12, 0x34), (0xFD, "iy", 0x56, 0x78))
    for prefix, name, hi, lo in cases:
        b = Bus(bytes([prefix, 0x26, hi, prefix, 0x2E, lo]))
        cpu = Z80(b)
        cpu.step()
        cpu.step()
        value = cpu.ix if name == "ix" else cpu.iy
        assert value == ((hi << 8) | lo)


def test_z80_indexed_8bit_alu_uses_index_half_registers():
    b = Bus(bytes([0xDD, 0x44, 0xDD, 0x84]))
    cpu = Z80(b)
    cpu.ix = 0x1234
    cpu.b = 0x20
    cpu.step()
    assert cpu.b == 0x12
    cpu.step()
    assert cpu.a == 0x12


def test_z80_dd_fd_ed_cancellation_preserves_ed_instruction_and_consumes_prefixes():
    for prefixes in ((0xDD,), (0xFD,), (0xDD, 0xFD), (0xFD, 0xDD)):
        b = Bus(bytes(list(prefixes) + [0xED, 0x44]))
        cpu = Z80(b)
        cpu.a = 0x01
        cpu.f = 0x01
        cpu.step()
        assert cpu.a == 0xFF
        assert cpu.pc == len(prefixes) + 2


def test_z80_dd_fd_cb_sequence_uses_last_index_prefix():
    b = Bus(bytes([0xDD, 0xFD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.ix = 0x2000
    cpu.iy = 0x3000
    b.mem[0x3001] = 0x80
    b.mem[0x2001] = 0x40
    cpu.step()
    assert b.mem[0x3001] == 0x01
    assert b.mem[0x2001] == 0x40


def test_z80_indexed_memory_hl_pairs_keep_h_and_l_as_base_registers():
    for prefix, index_name in ((0xDD, "ix"), (0xFD, "iy")):
        # LD H,(IX/IY+d) and LD L,(IX/IY+d) must write H/L, not IXH/IXL.
        b = Bus(
            bytes([prefix, 0x66, 0x01, prefix, 0x6E, 0x02, prefix, 0x74, 0x03, prefix, 0x75, 0x04])
        )
        cpu = Z80(b)
        setattr(cpu, index_name, 0x2000)
        cpu.h, cpu.l = 0xAA, 0xBB
        b.mem[0x2001] = 0x11
        b.mem[0x2002] = 0x22
        cpu.step()
        assert cpu.h == 0x11
        cpu.step()
        assert cpu.l == 0x22
        cpu.step()
        assert b.mem[0x2003] == 0x11
        cpu.step()
        assert b.mem[0x2004] == 0x22
        assert getattr(cpu, index_name) == 0x2000


def test_z80_ed_io_uses_full_bc_port_address():
    b = Bus(bytes([0xED, 0x40, 0xED, 0x79]))
    b.ports[0x1234] = 0xA5
    cpu = Z80(b)
    cpu.b = 0x12
    cpu.c = 0x34
    cpu.step()
    assert cpu.b == 0xA5
    assert b.port_reads[-1] == 0x1234
    cpu.b = 0x12
    cpu.a = 0x5A
    cpu.step()
    assert b.ports[0x34] == 0x5A
    assert b.port_writes[-1] == (0x1234, 0x5A)


def test_z80_undocumented_ed70_in_c_updates_flags_wz_and_uses_full_bc_port():
    b = Bus(bytes([0xED, 0x70]), {0x1234: 0x00})
    cpu = Z80(b)
    cpu.b = 0x12
    cpu.c = 0x34
    cpu.f = 0x01
    cpu.step()
    assert cpu.f == 0x45
    assert cpu.wz == 0x1235
    assert cpu.pc == 0x0002


def test_z80_undocumented_ed71_out_c_zero_wz_and_uses_full_bc_port():
    b = Bus(bytes([0xED, 0x71]))
    cpu = Z80(b)
    cpu.b = 0x12
    cpu.c = 0x34
    cpu.step()
    assert b.ports[0x34] == 0x00
    assert cpu.wz == 0x1235
    assert cpu.pc == 0x0002


class _InterruptOnReadBus(Bus):
    def __init__(self, data, trigger_address):
        super().__init__(data)
        self.cpu = None
        self.trigger_address = trigger_address

    def read_program(self, address):
        value = super().read_program(address)
        if self.cpu is not None and address == self.trigger_address:
            self.cpu.request_int()
        return value


def test_z80_ld_a_i_clears_pv_when_int_arrives_during_instruction():
    b = _InterruptOnReadBus(bytes([0xED, 0x57, 0x00]), 1)
    cpu = Z80(b)
    b.cpu = cpu
    cpu.i = 0x80
    cpu.iff1 = cpu.iff2 = True
    cpu.step()
    assert cpu.a == 0x80
    assert not (cpu.f & 0x04)
    assert cpu.pending_int
    cpu.step()
    assert cpu.pc == 0x0038


def test_z80_ld_a_r_clears_pv_when_int_arrives_during_instruction():
    b = _InterruptOnReadBus(bytes([0xED, 0x5F, 0x00]), 1)
    cpu = Z80(b)
    b.cpu = cpu
    cpu.r = 0x80
    cpu.iff1 = cpu.iff2 = True
    cpu.step()
    assert cpu.a == 0x82
    assert not (cpu.f & 0x04)
    assert cpu.pending_int
    cpu.step()
    assert cpu.pc == 0x0038


def test_z80_invalid_ed_opcode_inhibits_immediate_maskable_interrupt():
    b = Bus(bytes([0xED, 0x00, 0x00, 0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    assert cpu.step() == 8
    assert cpu.pc == 0x0002
    assert cpu.int_delay == 1
    cpu.request_int(0xFF)
    assert cpu.step() == 4
    assert cpu.pc == 0x0003
    assert cpu.pending_int
    assert cpu.int_delay == 0
    cpu.step()
    assert cpu.pc == 0x0038
    assert not cpu.pending_int


def test_z80_invalid_ed_opcode_does_not_inhibit_nmi():
    b = Bus(bytes([0xED, 0x00, 0x00]))
    cpu = Z80(b)
    assert cpu.step() == 8
    assert cpu.pc == 0x0002
    assert cpu.int_delay == 1
    cpu.request_nmi()
    cpu.step()
    assert cpu.pc == 0x0066
    assert not cpu.pending_nmi


def test_z80_dd_ed_valid_opcode_does_not_add_extra_interrupt_delay():
    b = _InterruptOnReadBus(bytes([0xDD, 0xED, 0x4A, 0x00]), 0)
    cpu = Z80(b)
    b.cpu = cpu
    cpu.iff1 = cpu.iff2 = True
    assert cpu.step() == 19
    assert cpu.pending_int
    assert cpu.int_delay == 0
    cpu.step()
    assert cpu.pc == 0x0038
    assert not cpu.pending_int


def test_z80_dd_ed_invalid_opcode_retains_noni_interrupt_delay():
    b = Bus(bytes([0xDD, 0xED, 0x00, 0x00, 0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    assert cpu.step() == 12
    assert cpu.pc == 0x0003
    assert cpu.int_delay == 1
    cpu.request_int(0xFF)
    cpu.step()
    assert cpu.pc == 0x0004
    assert cpu.pending_int
    assert cpu.int_delay == 0


def test_z80_interrupt_acknowledge_preserves_r7_and_wraps_low_seven_bits():
    for request, mode in (("nmi", None), ("int", 1)):
        for initial, expected in ((0x7F, 0x00), (0xFF, 0x80)):
            b = Bus(bytes([0x00]))
            cpu = Z80(b)
            cpu.r = initial
            cpu.sp = 0x8000
            if mode is not None:
                cpu.im = mode
                cpu.iff1 = cpu.iff2 = True
                cpu.request_int()
            else:
                cpu.request_nmi()
            cpu.step()
            assert cpu.r == expected


def test_z80_nmi_acknowledge_refresh_uses_post_increment_ir_address():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.i = 0xA5
    cpu.r = 0xFF
    cpu.iff1 = cpu.iff2 = True
    cpu.request_nmi()

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates, event.refresh_address) for event in trace[:1]] == [
        ("nmi_ack", 5, 0xA580)
    ]
    refresh_tstates = [state for state in cpu.last_tstates if "RFSH" in state.signals]
    assert [state.address for state in refresh_tstates] == [0xA580, 0xA580]
    assert [state.signals for state in refresh_tstates] == [
        ("MREQ", "RD", "RFSH"),
        ("MREQ", "RFSH"),
    ]
    assert cpu.r == 0x80
    assert cpu.iff1 is False and cpu.iff2 is True


def test_z80_im0_supplied_prefix_acknowledges_each_m1_without_changing_r7():
    b = Bus(bytes([0x34, 0x12]))
    cpu = Z80(b)
    cpu.im = 0
    cpu.iff1 = cpu.iff2 = True
    cpu.r = 0xFE
    cpu.request_int(0xDD, [0xFD, 0x21])
    trace = cpu.step_timed()
    assert [event.tstates for event in trace[:3]] == [7, 7, 7]
    assert cpu.r == 0x81
    assert cpu.iy == 0x1234 and cpu.ix == 0


def test_z80_int_requested_during_ldir_repeat_is_accepted_at_repeat_boundary():
    class InterruptOnWriteBus(Bus):
        def __init__(self, program, cpu_ref=None):
            super().__init__(program)
            self.cpu_ref = cpu_ref

        def write_program(self, address, value):
            super().write_program(address, value)
            if self.cpu_ref is not None and address == 0x2000:
                self.cpu_ref.request_int()

    b = InterruptOnWriteBus(bytes([0xED, 0xB0]))
    b.mem[0x1000] = 0x5A
    cpu = Z80(b)
    b.cpu_ref = cpu
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.hl = 0x1000
    cpu.d, cpu.e = 0x20, 0x00
    cpu.b, cpu.c = 0x00, 0x02

    cpu.step()
    assert cpu.pending_int is True
    assert cpu.pc == 0x0000
    assert (cpu.b << 8 | cpu.c) == 0x0001
    assert cpu.wz == 0x0001

    cpu.step()
    assert cpu.pending_int is False
    assert cpu.pc == 0x0038
    assert b.mem[0x7FFE] == 0x00
    assert b.mem[0x7FFF] == 0x00


def test_z80_nmi_requested_during_ldir_repeat_is_accepted_at_repeat_boundary():
    class NmiOnWriteBus(Bus):
        def __init__(self, program):
            super().__init__(program)
            self.cpu_ref = None

        def write_program(self, address, value):
            super().write_program(address, value)
            if self.cpu_ref is not None and address == 0x2000:
                self.cpu_ref.request_nmi()

    b = NmiOnWriteBus(bytes([0xED, 0xB0]))
    b.mem[0x1000] = 0xA5
    cpu = Z80(b)
    b.cpu_ref = cpu
    cpu.sp = 0x8000
    cpu.hl = 0x1000
    cpu.d, cpu.e = 0x20, 0x00
    cpu.b, cpu.c = 0x00, 0x02

    cpu.step()
    assert cpu.pending_nmi is True
    assert cpu.pc == 0x0000
    assert (cpu.b << 8 | cpu.c) == 0x0001

    cpu.step()
    assert cpu.pending_nmi is False
    assert cpu.pc == 0x0066
    assert cpu.iff1 is False
    assert b.mem[0x7FFE] == 0x00
    assert b.mem[0x7FFF] == 0x00


def test_z80_refresh_address_uses_post_m1_r_for_each_prefix():
    b = Bus(bytes([0xDD, 0xFD, 0x21, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.i = 0xA5
    cpu.r = 0x7E
    trace = cpu.step_timed()
    fetches = [event for event in trace if event.kind == "opcode_fetch"]
    assert [event.address for event in fetches] == [0, 1, 2]
    assert [event.refresh_address for event in fetches] == [0xA57F, 0xA500, 0xA501]


def test_z80_ddcb_refresh_address_tracks_only_dd_and_cb_m1_cycles():
    b = Bus(bytes([0xDD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.i = 0x5A
    cpu.r = 0xFE
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x80
    trace = cpu.step_timed()
    fetches = [event for event in trace if event.kind == "opcode_fetch"]
    assert [event.refresh_address for event in fetches] == [0x5AFF, 0x5A80]
    assert cpu.r == 0x80


def test_z80_halt_refresh_address_tracks_incremented_r_and_preserves_r7():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.i = 0xC3
    cpu.r = 0xFF
    cpu.step()
    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].refresh_address == 0xC381
    assert cpu.r == 0x81


def test_z80_each_prefix_m1_refresh_tstate_uses_its_captured_ir_address():
    b = Bus(bytes([0xDD, 0xFD, 0x21, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.i = 0xA5
    cpu.r = 0x7E
    cpu.step_timed()
    tstates = cpu.last_tstates
    assert [t.address for t in tstates if "RFSH" in t.signals] == [
        0xA57F,
        0xA57F,
        0xA500,
        0xA500,
        0xA501,
        0xA501,
    ]


def test_z80_ddcb_refresh_tstate_uses_post_m1_ir_addresses_only():
    b = Bus(bytes([0xDD, 0xCB, 0x01, 0x06]))
    cpu = Z80(b)
    cpu.i = 0x5A
    cpu.r = 0xFE
    cpu.ix = 0x2000
    b.mem[0x2001] = 0x80
    cpu.step_timed()
    tstates = cpu.last_tstates
    assert [t.address for t in tstates if "RFSH" in t.signals] == [0x5AFF, 0x5AFF, 0x5A80, 0x5A80]


def test_z80_halt_rfs_h_tstate_uses_captured_refresh_address():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.i = 0xC3
    cpu.r = 0xFF
    cpu.step_timed()
    cpu.step_timed()
    assert [t.address for t in cpu.last_tstates if "RFSH" in t.signals] == [0xC381, 0xC381]


def test_z80_int_ack_refresh_tstate_switches_from_pc_to_ir_address():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.pc = 0x2345
    cpu.i = 0xA5
    cpu.r = 0x00
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    cpu.step_timed()
    assert cpu.last_tstates[0].address == 0x2345
    refresh_tstates = [t for t in cpu.last_tstates if "RFSH" in t.signals]
    assert refresh_tstates[0].signals == ("M1", "MREQ", "RFSH")
    assert refresh_tstates[0].address == 0xA501


def test_z80_halt_exit_int_trace_has_refresh_then_separate_ack_cycle():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.step_timed()
    cpu.request_int()
    halt_trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in halt_trace] == [("halt_refresh", 4)]
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("RFSH", "HALT"),
        ("MREQ", "RFSH", "HALT"),
    ]
    ack_trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in ack_trace] == [
        ("int_ack", 7),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert cpu.last_tstates[0].signals == ("M1",)
    assert cpu.last_tstates[6].signals == ("M1", "MREQ", "RFSH")


def test_z80_halt_exit_nmi_trace_has_refresh_then_separate_ack_cycle():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.sp = 0x8000
    cpu.step_timed()
    cpu.request_nmi()
    halt_trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in halt_trace] == [("halt_refresh", 4)]
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("RFSH", "HALT"),
        ("MREQ", "RFSH", "HALT"),
    ]
    ack_trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in ack_trace] == [
        ("nmi_ack", 5),
        ("memory_write", 3),
        ("memory_write", 3),
    ]
    assert [t.signals for t in cpu.last_tstates[:5]] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("MREQ", "RD", "RFSH"),
        ("MREQ", "RFSH"),
        ("MREQ",),
    ]


def test_z80_wait_stretches_opcode_fetch_m1_before_refresh():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.set_wait_states(2)
    cpu.step_timed()
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ"),
        ("M1", "MREQ", "RD"),
        ("M1", "MREQ", "RD"),
        ("M1", "MREQ", "RD"),
        ("RFSH",),
        ("MREQ", "RFSH"),
    ]
    assert [t.wait for t in cpu.last_tstates] == [False, False, True, True, False, False]
    assert cpu.timing_tstates == 6


def test_z80_wait_sampler_can_extend_opcode_fetch_until_release():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate in (2, 3)
    )
    cpu.step_timed()
    assert samples == [("opcode_fetch", 1, 2), ("opcode_fetch", 1, 3), ("opcode_fetch", 1, 4)]
    assert [t.wait for t in cpu.last_tstates] == [False, False, True, True, False, False]
    assert [t.signals for t in cpu.last_tstates][-2:] == [("RFSH",), ("MREQ", "RFSH")]


def test_z80_halt_refresh_wait_sampler_stretches_before_refresh():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 2
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].tstates == 5
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("RFSH", "HALT"),
        ("MREQ", "RFSH", "HALT"),
    ]
    assert [t.wait for t in cpu.last_tstates] == [False, False, True, False, False]
    assert [s for s in samples if s[0] == "halt_refresh"] == [
        ("halt_refresh", 1, 2),
        ("halt_refresh", 1, 3),
    ]


def test_z80_busreq_sampler_uses_final_wait_extended_halt_refresh_boundary():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 2
    )
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append(("busreq", machine_cycle, final_tstate)) or True
        )
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].tstates == 5
    assert trace[-1].kind == "busack"
    assert ("busreq", 1, 5) in samples
    assert cpu.busack is True
    assert cpu.halted is True


def test_z80_busreq_sampler_accepts_after_interrupt_acknowledge_boundary():
    b = Bus(bytes([0x00]))
    cpu = Z80(b)
    cpu.iff1 = cpu.iff2 = True
    cpu.im = 1
    cpu.request_int()
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: samples.append((machine_cycle, final_tstate)) or True
    )
    trace = cpu.step_timed()
    assert trace[0].kind == "int_ack"
    assert trace[0].tstates == 7
    assert trace[-1].kind == "busack"
    assert samples == [(3, 3)]
    assert [(event.kind, event.tstates) for event in trace] == [
        ("int_ack", 7),
        ("memory_write", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]
    assert cpu.busack is True
    assert cpu.pending_int is False
    assert cpu.pc == 0x0038


def test_z80_halt_refresh_fixed_wait_states_preserve_halt_signal():
    b = Bus(bytes([0x76]))
    cpu = Z80(b)
    cpu.step_timed()
    cpu.wait_states = 2
    trace = cpu.step_timed()
    assert trace[0].kind == "halt_refresh"
    assert trace[0].tstates == 6
    assert [t.signals for t in cpu.last_tstates] == [
        ("M1", "MREQ", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("M1", "MREQ", "RD", "HALT"),
        ("RFSH", "HALT"),
        ("MREQ", "RFSH", "HALT"),
    ]


def test_z80_all_ed_block_families_have_distinct_terminal_and_repeat_timing():
    # Each block family has a 16T terminal iteration and a 21T repeating
    # iteration.  The repeat interval is CPU-internal; the external bus
    # portion remains separately stretchable by WAIT.
    families = (
        (0xA0, 0xB0, 2, ("memory_read", "memory_write"), ()),
        (0xA1, 0xB1, 2, ("memory_read",), (5,)),
        (0xA2, 0xB2, 2, ("io_read", "memory_write"), (1,)),
        (0xA3, 0xB3, 2, ("memory_read", "io_write"), (1,)),
        (0xA8, 0xB8, 2, ("memory_read", "memory_write"), ()),
        (0xA9, 0xB9, 2, ("memory_read",), (5,)),
        (0xAA, 0xBA, 2, ("io_read", "memory_write"), (1,)),
        (0xAB, 0xBB, 2, ("memory_read", "io_write"), (1,)),
    )
    for terminal, repeat, fetch_count, external_kinds, terminal_internal in families:
        for opcode, repeating in ((terminal, False), (repeat, True)):
            b = Bus(bytes([0xED, opcode]))
            cpu = Z80(b)
            cpu.b, cpu.c = (2, 0x10) if repeating else (1, 0x10)
            cpu.hl, cpu.de = 0x1000, 0x2000
            b.mem[0x1000] = 0x01
            cpu.set_wait_states(1)
            trace = cpu.step_timed()
            expected_fetches = fetch_count
            assert [e.kind for e in trace if e.kind != "internal"] == [
                "opcode_fetch"
            ] * expected_fetches + list(external_kinds)
            assert sum(e.tstates for e in trace) == (21 if repeating else 16) + (
                expected_fetches + len(external_kinds)
            )
            internal = [e for e in trace if e.kind == "internal"]
            assert [e.tstates for e in internal] == (
                [*terminal_internal, 5] if repeating else list(terminal_internal)
            )
            assert all(e.wait_states == 0 and e.intrinsic_tstates == e.tstates for e in internal)
            assert all(e.wait_states == 1 for e in trace if e.kind != "internal")
            assert all(not t.wait for e in internal for t in cpu.last_tstates if t.cycle == e.cycle)


def test_z80_block_repeat_wait_sampler_does_not_sample_internal_repeat_cycle():
    # The 5T repeat interval is not a bus machine cycle and therefore must not
    # acquire WAIT samples of its own.  Only the external cycles participate.
    b = Bus(bytes([0xED, 0xB0]))
    cpu = Z80(b)
    cpu.b, cpu.c = 2, 0
    cpu.hl, cpu.de = 0x1000, 0x2000
    b.mem[0x1000] = 0x55
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: samples.append((kind, cycle, tstate)) or tstate == 2
    )
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 5),
        ("opcode_fetch", 5),
        ("memory_read", 4),
        ("memory_write", 6),
        ("internal", 5),
    ]
    assert {kind for kind, _, _ in samples} == {"opcode_fetch", "memory_read", "memory_write"}
    assert all(kind != "internal" for kind, _, _ in samples)
    repeat = trace[-1]
    assert repeat.kind == "internal"
    assert all(t.internal and not t.wait for t in cpu.last_tstates if t.cycle == repeat.cycle)


def test_z80_block_io_keeps_both_m1_fetches_in_the_16t_profile():
    # ED and the block-I/O opcode are separate M1 cycles.  The 16T total is
    # 4T + 4T + 1T internal + 4T I/O + 3T memory (or 4T memory + 4T I/O),
    # so collapsing the second M1 into a 5T bus cycle loses its refresh and
    # WAIT behavior even though the aggregate timing happens to remain 16T.
    for opcode in (0xA2, 0xAA, 0xB2, 0xBA, 0xA3, 0xAB, 0xB3, 0xBB):
        b = Bus(bytes([0xED, opcode]))
        cpu = Z80(b)
        cpu.b, cpu.c = 1, 0x10
        cpu.hl = 0x1000
        b.mem[0x1000] = 0x55
        cpu.r = 0x40
        raw_r = cpu.step()
        assert raw_r in (16, 21)
        assert cpu.r == 0x42


def test_z80_block_io_wait_stretches_both_m1_fetches_and_preserves_internal_clock():
    b = Bus(bytes([0xED, 0xA2]))
    cpu = Z80(b)
    cpu.b, cpu.c = 1, 0x10
    cpu.hl = 0x1000
    b.mem[0x1000] = 0x55
    cpu.set_wait_states(1)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states, e.intrinsic_tstates) for e in trace] == [
        ("opcode_fetch", 5, 1, 0),
        ("opcode_fetch", 5, 1, 0),
        ("internal", 1, 0, 1),
        ("io_read", 5, 1, 0),
        ("memory_write", 4, 1, 0),
    ]
    refresh = [e.refresh_address for e in trace if e.kind == "opcode_fetch"]
    assert refresh == [0x01, 0x02]
    assert [t.address for t in cpu.last_tstates if "RFSH" in t.signals] == [0x01, 0x01, 0x02, 0x02]
    internal = [t for t in cpu.last_tstates if t.internal]
    assert len(internal) == 1 and not internal[0].wait


def test_z80_repeated_index_prefixes_clear_q_before_scf_ccf():
    cases = (
        ((0xDD,), 0x37),
        ((0xFD,), 0x3F),
        ((0xDD, 0xFD), 0x37),
        ((0xFD, 0xDD), 0x3F),
        ((0xDD, 0xFD, 0xDD), 0x3F),
        ((0xFD, 0xDD, 0xFD), 0x37),
    )
    for prefixes, opcode in cases:
        b = Bus(bytes([0x04, *prefixes, opcode]))
        cpu = Z80(b)
        cpu.b = 0x27
        cpu.a = 0x00
        cpu.step()  # INC B writes F and establishes a nonzero Q.
        assert cpu.q == cpu.f and cpu.q & 0x28 == 0x28
        cpu.step()  # Every DD/FD prefix is flag-neutral before SCF/CCF.
        assert cpu.f & 0x28 == 0x28
        assert cpu.q == cpu.f


def test_z80_repeated_index_prefixes_preserve_ed_flag_writer_q():
    for prefixes in ((0xDD, 0xFD), (0xFD, 0xDD, 0xFD)):
        b = Bus(bytes([*prefixes, 0xED, 0x44]))
        cpu = Z80(b)
        cpu.a = 0x01
        cpu.f = 0x00
        cpu.step()
        assert cpu.a == 0xFF
        assert cpu.q == cpu.f


def test_z80_repeated_index_prefixes_before_ex_af_af_clear_q():
    b = Bus(bytes([0xDD, 0xFD, 0x08]))
    cpu = Z80(b)
    cpu.f, cpu.f2 = 0x28, 0x44
    cpu.q = 0x28
    cpu.step()
    assert cpu.f == 0x44
    assert cpu.f2 == 0x28
    assert cpu.q == 0


def test_z80_indirect_accumulator_store_memptr_wraps_low_byte_without_carrying_a():
    cases = (
        (0x02, 0x12, 0xFF, 0xA500),  # LD (BC),A
        (0x12, 0x34, 0xFF, 0xA500),  # LD (DE),A
    )
    for opcode, high, low, expected in cases:
        cpu = Z80(Bus(bytes([opcode])))
        cpu.a = 0xA5
        if opcode == 0x02:
            cpu.b, cpu.c = high, low
        else:
            cpu.d, cpu.e = high, low
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == expected


def test_z80_absolute_accumulator_load_memptr_wraps_at_ffff():
    b = Bus(bytes([0x3A, 0xFF, 0xFF]))
    b.mem[0xFFFF] = 0x5A
    cpu = Z80(b)
    cpu.step()
    assert cpu.a == 0x5A
    assert cpu.wz_valid
    assert cpu.wz == 0x0000


def test_z80_dd_fd_register_transfer_matrix_matches_hl_substitution_rules():
    for prefix, index_name in ((0xDD, "ix"), (0xFD, "iy")):
        for opcode in range(0x40, 0x80):
            if opcode == 0x76:
                continue
            b = Bus(bytes([prefix, opcode, 0x01]))
            cpu = Z80(b)
            index_value = 0xA5C6
            setattr(cpu, index_name, index_value)
            cpu.b, cpu.c, cpu.d, cpu.e = 0x01, 0x02, 0x03, 0x04
            cpu.h, cpu.l, cpu.a = 0x12, 0x34, 0x05
            address = (index_value + 1) & 0xFFFF
            b.mem[address] = 0x77
            before = {name: getattr(cpu, name) for name in ("b", "c", "d", "e", "h", "l", "a")}
            destination, source = (opcode >> 3) & 7, opcode & 7
            memory_operand = destination == 6 or source == 6
            registers = [
                before["b"], before["c"], before["d"], before["e"],
                before["h"], before["l"], 0, before["a"],
            ]
            index_high, index_low = index_value >> 8, index_value & 0xFF
            if source == 6:
                value = 0x77
            elif source == 4 and not memory_operand:
                value = index_high
            elif source == 5 and not memory_operand:
                value = index_low
            else:
                value = registers[source]
            cpu.step()
            if destination == 6:
                assert b.mem[address] == value, (prefix, opcode)
            elif destination == 4 and not memory_operand:
                assert getattr(cpu, index_name) >> 8 == value, (prefix, opcode)
            elif destination == 5 and not memory_operand:
                assert getattr(cpu, index_name) & 0xFF == value, (prefix, opcode)
            else:
                target = ("b", "c", "d", "e", "h", "l", None, "a")[destination]
                assert getattr(cpu, target) == value, (prefix, opcode)
            if memory_operand:
                assert getattr(cpu, index_name) == index_value, (prefix, opcode)
            else:
                assert cpu.h == before["h"] and cpu.l == before["l"], (prefix, opcode)


def test_z80_absolute_accumulator_store_memptr_wraps_at_ffff():
    b = Bus(bytes([0x32, 0xFF, 0xFF]))
    cpu = Z80(b)
    cpu.a = 0x5A
    cpu.step()
    assert b.mem[0xFFFF] == 0x5A
    assert cpu.wz_valid
    assert cpu.wz == 0x5A00


def test_z80_indirect_accumulator_load_memptr_wraps_at_ffff():
    for opcode, pair in ((0x0A, "bc"), (0x1A, "de")):
        cpu = Z80(Bus(bytes([opcode])))
        cpu.a = 0
        cpu.b = cpu.d = 0xFF
        cpu.c = cpu.e = 0xFF
        cpu.bus.mem[0xFFFF] = 0xA5
        cpu.step()
        assert cpu.a == 0xA5
        assert cpu.wz_valid
        assert cpu.wz == 0x0000, pair


def test_z80_immediate_io_memptr_wraps_at_ffff():
    for opcode in (0xDB, 0xD3):
        b = Bus(bytes([opcode, 0xFF]))
        cpu = Z80(b)
        cpu.a = 0xFF
        cpu.step()
        assert cpu.wz_valid
        assert cpu.wz == 0x0000


def test_z80_not_taken_conditional_call_still_updates_wz_target():
    cpu = Z80(Bus(bytes([0xC4, 0x34, 0x12])))
    cpu.f = 0x40  # Z set: CALL NZ is not taken.
    cpu.sp = 0x8000
    cpu.step()
    assert cpu.pc == 0x0003
    assert cpu.sp == 0x8000
    assert cpu.wz_valid
    assert cpu.wz == 0x1234


def test_z80_exhaustive_indexed_cb_undocumented_register_copy_flags_and_memptr():
    """Sweep all DDCB/FDCB opcodes, including undocumented register copies."""
    for prefix, index_name in ((0xDD, "ix"), (0xFD, "iy")):
        for opcode in range(0x100):
            b = Bus(bytes((prefix, 0xCB, 0x03, opcode)))
            cpu = Z80(b)
            index_value = 0xA120
            address = index_value + 3
            setattr(cpu, index_name, index_value)
            cpu.a, cpu.b, cpu.c = 0x5A, 0x11, 0x22
            cpu.d, cpu.e, cpu.h, cpu.l = 0x33, 0x44, 0x55, 0x66
            cpu.f = 0x01
            b.mem[address] = 0x96

            group, bit, target = opcode >> 6, (opcode >> 3) & 7, opcode & 7
            old_value = b.mem[address]
            expected_value = old_value
            expected_flags = cpu.f
            writes_memory = group != 1

            if group == 0:
                carry = 0
                if bit == 0:
                    carry = old_value >> 7
                    expected_value = ((old_value << 1) & 0xFF) | carry
                elif bit == 1:
                    carry = old_value & 1
                    expected_value = (old_value >> 1) | (carry << 7)
                elif bit == 2:
                    carry = old_value >> 7
                    expected_value = ((old_value << 1) & 0xFF) | (cpu.f & 1)
                elif bit == 3:
                    carry = old_value & 1
                    expected_value = (old_value >> 1) | ((cpu.f & 1) << 7)
                elif bit == 4:
                    carry = old_value >> 7
                    expected_value = (old_value << 1) & 0xFF
                elif bit == 5:
                    carry = old_value & 1
                    expected_value = (old_value >> 1) | (old_value & 0x80)
                elif bit == 6:
                    carry = old_value >> 7
                    expected_value = ((old_value << 1) & 0xFF) | 1
                else:
                    carry = old_value & 1
                    expected_value = old_value >> 1
                expected_flags = (
                    (expected_value & 0xA8)
                    | (0x40 if expected_value == 0 else 0)
                    | (0x04 if bin(expected_value).count("1") % 2 == 0 else 0)
                    | carry
                )
            elif group == 1:
                tested = old_value & (1 << bit)
                expected_flags = (
                    0x01
                    | 0x10
                    | (0x40 if not tested else 0)
                    | (0x04 if not tested else 0)
                    | ((address >> 8) & 0x28)
                    | (0x80 if bit == 7 and tested else 0)
                )
            elif group == 2:
                expected_value = old_value & ~(1 << bit)
            else:
                expected_value = old_value | (1 << bit)

            cpu.step()

            assert cpu.wz_valid and cpu.wz == address, (prefix, opcode)
            assert cpu.f == expected_flags, (prefix, opcode)
            assert cpu.q == (expected_flags if group in (0, 1) else 0), (prefix, opcode)
            if writes_memory:
                assert b.mem[address] == expected_value, (prefix, opcode)
                if target != 6:
                    target_register = ("b", "c", "d", "e", "h", "l", None, "a")[target]
                    assert getattr(cpu, target_register) == expected_value, (prefix, opcode)
            else:
                assert b.mem[address] == old_value, (prefix, opcode)
                assert (cpu.a, cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l) == (
                    0x5A, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66
                ), (prefix, opcode)


def test_z80_repeating_block_io_memptr_all_directions_and_terminal_paths():
    # Repeat paths expose PC+1.  The terminating iteration instead exposes
    # the ordinary INI/IND/OUTI/OUTD BC-derived value.
    cases = (
        (0xB2, 0x0234, 0x0001),  # INIR repeat
        (0xBA, 0x0234, 0x0001),  # INDR repeat
        (0xB3, 0x0234, 0x0001),  # OTIR repeat
        (0xBB, 0x0234, 0x0001),  # OTDR repeat
        (0xB2, 0x0134, 0x0135),  # INIR terminal: pre-decrement BC + 1
        (0xBA, 0x0134, 0x0133),  # INDR terminal: pre-decrement BC - 1
        (0xB3, 0x0134, 0x0035),  # OTIR terminal: post-decrement BC + 1
        (0xBB, 0x0134, 0x0033),  # OTDR terminal: post-decrement BC - 1
    )
    for opcode, initial_bc, expected_wz in cases:
        b = Bus(bytes((0xED, opcode)))
        cpu = Z80(b)
        cpu.b, cpu.c = initial_bc >> 8, initial_bc & 0xFF
        cpu.h, cpu.l = 0x30, 0x00
        b.mem[0x3000] = 0x20
        cpu.step()
        assert cpu.wz_valid and cpu.wz == expected_wz, (opcode, initial_bc)
        if initial_bc >> 8 == 2:
            assert cpu.pc == 0x0000, (opcode, initial_bc)
            assert cpu.b == 1
        else:
            assert cpu.pc == 0x0002, (opcode, initial_bc)
            assert cpu.b == 0



@pytest.mark.parametrize(
    ("opcode", "address", "low_register"),
    ((0x02, 0x1234, 0x34), (0x12, 0x5678, 0x78)),
)
def test_z80_busreq_suspends_indirect_a_store_after_opcode_fetch_and_resumes_once(
    opcode, address, low_register
):
    b = Bus(bytes([opcode]))
    cpu = Z80(b)
    cpu.a = 0xA6
    if opcode == 0x02:
        cpu.b, cpu.c = address >> 8, address & 0xFF
    else:
        cpu.d, cpu.e = address >> 8, address & 0xFF
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 1
        )
    )

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("busack", 0),
    ]
    assert samples == [(1, 4)]
    assert cpu.pc == 1
    assert b.mem[address] == 0
    assert b.writes == []
    assert cpu._resumable_instruction == {
        "prefix": 0,
        "opcode": opcode,
        "stage": 1,
        "cycle": 1,
        "low": 0,
        "high": 0,
        "target": address,
        "data": 0xA6,
    }

    cpu.release_bus()
    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert samples == [(1, 4), (2, 3)]
    assert b.mem[address] == 0xA6
    assert b.writes == [(address, 0xA6)]
    assert cpu.wz == (0xA600 | ((low_register + 1) & 0xFF))
    assert cpu.busack is False
    assert cpu._resumable_instruction is None
    assert cpu.timing_tstates == 7


@pytest.mark.parametrize(("opcode", "address"), ((0x02, 0x1234), (0x12, 0x5678)))
def test_z80_busreq_suspended_indirect_a_store_state_round_trip(opcode, address):
    b = Bus(bytes([opcode]))
    cpu = Z80(b)
    cpu.a = 0x5C
    if opcode == 0x02:
        cpu.b, cpu.c = address >> 8, address & 0xFF
    else:
        cpu.d, cpu.e = address >> 8, address & 0xFF
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 1)
    cpu.step_timed()

    restored = Z80(b)
    restored.load_state(cpu.save_state())
    restored.set_busreq_sampler(lambda machine_cycle, final_tstate: False)
    restored.release_bus()
    trace = restored.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[address] == 0x5C
    assert b.writes == [(address, 0x5C)]
    assert restored.pc == 1
    assert restored._resumable_instruction is None


def test_z80_busreq_suspends_ld_indirect_a_before_memory_write_and_resumes_once():
    b = Bus(bytes([0x32, 0x00, 0x20]))
    cpu = Z80(b)
    cpu.a = 0x5A
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 3
        )
    )

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("busack", 0),
    ]
    assert samples == [(1, 4), (2, 3), (3, 3)]
    assert cpu.pc == 3
    assert b.mem[0x2000] == 0
    assert b.writes == []
    assert cpu.busack is True
    assert cpu._resumable_instruction == {
        "prefix": 0,
        "opcode": 0x32,
        "stage": 3,
        "cycle": 3,
        "low": 0,
        "high": 0x20,
        "target": 0x2000,
        "data": 0x5A,
    }

    cpu.release_bus()
    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert samples == [(1, 4), (2, 3), (3, 3), (4, 3)]
    assert b.mem[0x2000] == 0x5A
    assert b.writes == [(0x2000, 0x5A)]
    assert cpu.busack is False
    assert cpu._resumable_instruction is None
    assert cpu.wz == 0x5A01
    assert cpu.timing_tstates == 13


def test_z80_busreq_suspended_ld_indirect_a_state_round_trip():
    b = Bus(bytes([0x32, 0x34, 0x12]))
    cpu = Z80(b)
    cpu.a = 0xA5
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 3)
    cpu.step_timed()

    saved = cpu.save_state()
    restored = Z80(b)
    restored.load_state(saved)
    restored.set_busreq_sampler(lambda machine_cycle, final_tstate: False)
    restored.release_bus()
    trace = restored.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[0x1234] == 0xA5
    assert b.writes == [(0x1234, 0xA5)]
    assert restored.pc == 3
    assert restored._resumable_instruction is None


def test_z80_busreq_resumable_ld_indirect_a_reports_fixed_wait_extension():
    b = Bus(bytes([0x32, 0x00, 0x20]))
    cpu = Z80(b)
    cpu.a = 0x6C
    cpu.set_wait_states(2)
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 3
        )
    )

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates, event.wait_states) for event in trace] == [
        ("opcode_fetch", 6, 2),
        ("memory_read", 5, 2),
        ("memory_read", 5, 2),
        ("busack", 0, 0),
    ]
    assert samples == [(1, 6), (2, 5), (3, 5)]
    assert b.mem[0x2000] == 0
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(event.kind, event.tstates, event.wait_states) for event in trace] == [
        ("memory_write", 5, 2)
    ]
    assert b.mem[0x2000] == 0x6C


def test_z80_busreq_suspends_ld_indirect_hl_between_byte_writes_and_resumes_once():
    b = Bus(bytes([0x22, 0x00, 0x20]))
    cpu = Z80(b)
    cpu.h, cpu.l = 0xA5, 0x5A
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 4
        )
    )

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]
    assert samples == [(1, 4), (2, 3), (3, 3), (4, 3)]
    assert cpu.pc == 3
    assert b.mem[0x2000] == 0x5A
    assert b.mem[0x2001] == 0
    assert b.writes == [(0x2000, 0x5A)]
    assert cpu.busack is True
    assert cpu._resumable_instruction == {
        "prefix": 0,
        "opcode": 0x22,
        "stage": 4,
        "cycle": 4,
        "low": 0,
        "high": 0x20,
        "target": 0x2000,
        "data_low": 0x5A,
        "data_high": 0xA5,
    }

    cpu.release_bus()
    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert samples == [(1, 4), (2, 3), (3, 3), (4, 3), (5, 3)]
    assert b.mem[0x2001] == 0xA5
    assert b.writes == [(0x2000, 0x5A), (0x2001, 0xA5)]
    assert cpu.busack is False
    assert cpu._resumable_instruction is None
    assert cpu.wz == 0x2001
    assert cpu.timing_tstates == 16


def test_z80_busreq_suspended_ld_indirect_hl_state_round_trip():
    b = Bus(bytes([0x22, 0xFF, 0xFF]))
    cpu = Z80(b)
    cpu.h, cpu.l = 0x12, 0x34
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 4)
    cpu.step_timed()

    restored = Z80(b)
    restored.load_state(cpu.save_state())
    restored.set_busreq_sampler(lambda machine_cycle, final_tstate: False)
    restored.release_bus()
    trace = restored.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[0xFFFF] == 0x34
    assert b.mem[0x0000] == 0x12
    assert b.writes == [(0xFFFF, 0x34), (0x0000, 0x12)]
    assert restored.wz == 0x0000
    assert restored._resumable_instruction is None


@pytest.mark.parametrize(
    ("opcode", "pair_value"),
    ((0x43, 0x1234), (0x53, 0x5678), (0x63, 0x9ABC), (0x73, 0xDEF0)),
)
def test_z80_busreq_suspends_ed_absolute_pair_store_between_byte_writes(opcode, pair_value):
    b = Bus(bytes([0xED, opcode, 0x00, 0x30]))
    cpu = Z80(b)
    if opcode == 0x43:
        cpu.b, cpu.c = pair_value >> 8, pair_value & 0xFF
    elif opcode == 0x53:
        cpu.d, cpu.e = pair_value >> 8, pair_value & 0xFF
    elif opcode == 0x63:
        cpu.h, cpu.l = pair_value >> 8, pair_value & 0xFF
    else:
        cpu.sp = pair_value
    samples = []
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append((machine_cycle, final_tstate)) or machine_cycle == 5
        )
    )

    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]
    assert samples == [(1, 4), (2, 4), (3, 3), (4, 3), (5, 3)]
    assert b.mem[0x3000] == (pair_value & 0xFF)
    assert b.mem[0x3001] == 0
    assert b.writes == [(0x3000, pair_value & 0xFF)]
    assert cpu.busack is True

    cpu.release_bus()
    trace = cpu.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[0x3001] == (pair_value >> 8)
    assert b.writes == [
        (0x3000, pair_value & 0xFF),
        (0x3001, pair_value >> 8),
    ]
    assert cpu.wz == 0x3001
    assert cpu.busack is False
    assert cpu._resumable_instruction is None
    assert cpu.timing_tstates == 20


def test_z80_busreq_suspended_ed_absolute_pair_store_state_round_trip():
    b = Bus(bytes([0xED, 0x43, 0xFF, 0xFF]))
    cpu = Z80(b)
    cpu.b, cpu.c = 0x12, 0x34
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 5)
    cpu.step_timed()

    restored = Z80(b)
    restored.load_state(cpu.save_state())
    restored.set_busreq_sampler(lambda machine_cycle, final_tstate: False)
    restored.release_bus()
    trace = restored.step_timed()

    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[0xFFFF] == 0x34
    assert b.mem[0x0000] == 0x12
    assert b.writes == [(0xFFFF, 0x34), (0x0000, 0x12)]
    assert restored.wz == 0x0000
    assert restored._resumable_instruction is None


def test_z84c00_cmos_variants_and_ed71_output():
    nmos = Z80(Bus([0xED, 0x71]))
    nmos.b = 0x12
    nmos.c = 0x34
    assert not nmos.is_cmos
    assert nmos.min_clock_hz == 500_000
    nmos.step()
    assert nmos.bus.port_writes == [(0x1234, 0x00)]

    cmos = Z84C00(Bus([0xED, 0x71]))
    cmos.b = 0x12
    cmos.c = 0x34
    assert cmos.is_cmos
    assert cmos.min_clock_hz == 0
    assert cmos.clock_hz == 4_000_000
    cmos.step()
    assert cmos.bus.port_writes == [(0x1234, 0xFF)]

    b = Bus()
    assert Z84C0006(b).clock_hz == 6_000_000
    assert Z84C0008(b).clock_hz == 8_000_000
    assert Z84C0010(b).clock_hz == 10_000_000
    assert Z84C0020(b).clock_hz == 20_000_000


@pytest.mark.parametrize("prefix,attr,value", [(0xDD, "ix", 0xABCD), (0xFD, "iy", 0x5678)])
def test_z80_busreq_resumable_indexed_indirect_store_suspends_and_resumes(prefix, attr, value):
    b = Bus(bytes([prefix, 0x22, 0x00, 0x30]))
    cpu = Z80(b)
    setattr(cpu, attr, value)
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 5)
    trace = cpu.step_timed()
    assert [(event.kind, event.tstates) for event in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_write", 3),
        ("busack", 0),
    ]
    assert b.mem[0x3000] == (value & 0xFF)
    assert b.mem[0x3001] == 0
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(event.kind, event.tstates) for event in trace] == [("memory_write", 3)]
    assert b.mem[0x3001] == (value >> 8)
    assert cpu.wz == 0x3001
    assert cpu._resumable_instruction is None


def test_z80_busreq_resumable_ld_hl_imm_and_reg_stores():
    b = Bus(bytes([0x36, 0x99, 0x77]))
    cpu = Z80(b)
    cpu.h, cpu.l = 0x20, 0x00
    cpu.a = 0x44
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 2)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("busack", 0),
    ]
    assert b.mem[0x2000] == 0
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_write", 3)]
    assert b.mem[0x2000] == 0x99
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 1)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 4), ("busack", 0)]
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_write", 3)]
    assert b.mem[0x2000] == 0x44


def test_z80_busreq_resumable_store_integrates_wait_sampler():
    b = Bus(bytes([0x32, 0x00, 0x20]))
    cpu = Z80(b)
    cpu.a = 0x5A
    samples = []
    cpu.set_wait_sampler(
        lambda kind, cycle, tstate: (
            samples.append(("wait", kind, cycle, tstate))
            or (cycle == 2 and tstate == 2)
        )
    )
    cpu.set_busreq_sampler(
        lambda machine_cycle, final_tstate: (
            samples.append(("busreq", machine_cycle, final_tstate))
            or machine_cycle == 2
        )
    )
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states) for e in trace] == [
        ("opcode_fetch", 4, 0),
        ("memory_read", 4, 1),
        ("busack", 0, 0),
    ]
    assert ("busreq", 2, 4) in samples
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates, e.wait_states) for e in trace] == [
        ("memory_read", 3, 0),
        ("memory_write", 3, 0),
    ]
    assert b.mem[0x2000] == 0x5A
    assert cpu._resumable_instruction is None


def test_z80_ldi_ldd_and_cpi_cpd_xy_and_pv_flags():
    for op in (0xA0, 0xA8):
        b = Bus([0xED, op])
        b.mem[0x2000] = 0x0A  # A + (HL) = 0x0A -> bit 3=1 (X), bit 1=1 (Y)
        cpu = Z80(b)
        cpu.a = 0x00
        cpu.h, cpu.l = 0x20, 0x00
        cpu.d, cpu.e = 0x30, 0x00
        cpu.b, cpu.c = 0x00, 0x02
        cpu.step()
        assert (cpu.f & 0x28) == 0x28
        assert cpu.f & 0x04
    for op in (0xA1, 0xA9):
        b = Bus([0xED, op])
        b.mem[0x2000] = 0x01  # A - (HL) = 0x02 -> bit 3=0 (X), bit 1=1 (Y)
        cpu = Z80(b)
        cpu.a = 0x03
        cpu.h, cpu.l = 0x20, 0x00
        cpu.b, cpu.c = 0x00, 0x01
        cpu.step()
        assert (cpu.f & 0x28) == 0x20
        assert not (cpu.f & 0x04)


def test_z80_undocumented_ed_aliases_and_wz_producers():
    for op in (0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C):
        cpu = Z80(Bus([0xED, op]))
        cpu.a = 0x01
        cpu.step()
        assert cpu.a == 0xFF
    for op, expected_im in ((0x4E, 0), (0x66, 0), (0x6E, 0), (0x76, 1), (0x7E, 2)):
        cpu = Z80(Bus([0xED, op]))
        cpu.im = 1 if expected_im != 1 else 0
        cpu.step()
        assert cpu.im == expected_im
    for prefix, attr in ((0xDD, "ix"), (0xFD, "iy")):
        b = Bus([prefix, 0xE3])
        b.mem[0x4000], b.mem[0x4001] = 0x78, 0x56
        cpu = Z80(b)
        cpu.sp = 0x4000
        setattr(cpu, attr, 0x1234)
        cpu.step()
        assert getattr(cpu, attr) == 0x5678
        assert cpu.wz_valid and cpu.wz == 0x5678


def test_z80_busreq_resumable_direct_and_indexed_loads_suspend_and_resume():
    b = Bus(bytes([0x3A, 0x00, 0x20, 0xDD, 0x2A, 0x01, 0x20]))
    b.mem[0x2000] = 0x77
    b.mem[0x2001] = 0x34
    b.mem[0x2002] = 0x12
    cpu = Z80(b)
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 3)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("busack", 0),
    ]
    assert cpu.a == 0
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_read", 3)]
    assert cpu.a == 0x77
    assert cpu.wz == 0x2001
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 5)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4),
        ("opcode_fetch", 4),
        ("memory_read", 3),
        ("memory_read", 3),
        ("memory_read", 3),
        ("busack", 0),
    ]
    restored = Z80(b)
    restored.load_state(cpu.save_state())
    restored.set_busreq_sampler(lambda machine_cycle, final_tstate: False)
    restored.release_bus()
    trace = restored.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_read", 3)]
    assert restored.ix == 0x1234
    assert restored.wz == 0x2002
    assert restored._resumable_instruction is None


def test_z80_busreq_resumable_pop_and_ld_r_hl_suspend_and_resume():
    b = Bus(bytes([0xC1, 0xDD, 0xE1, 0x7E]))
    b.mem[0x4000:0x4004] = bytes([0x34, 0x12, 0x78, 0x56])
    b.mem[0x9000] = 0xAB
    cpu = Z80(b)
    cpu.sp = 0x4000
    cpu.h, cpu.l = 0x90, 0x00
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 2)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4), ("memory_read", 3), ("busack", 0)
    ]
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_read", 3)]
    assert (cpu.b << 8) | cpu.c == 0x1234
    assert cpu.sp == 0x4002
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 3)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [
        ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3), ("busack", 0)
    ]
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_read", 3)]
    assert cpu.ix == 0x5678
    assert cpu.sp == 0x4004
    cpu.set_busreq_sampler(lambda machine_cycle, final_tstate: machine_cycle == 1)
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("opcode_fetch", 4), ("busack", 0)]
    cpu.release_bus()
    trace = cpu.step_timed()
    assert [(e.kind, e.tstates) for e in trace] == [("memory_read", 3)]
    assert cpu.a == 0xAB
