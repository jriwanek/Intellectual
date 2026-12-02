# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import random

import pytest

from emulator.cpu.intel4004 import INSTRUCTIONS, Intel4004
from emulator.devices.mcs4 import MCS4Bus

LEGAL = set(INSTRUCTIONS)
UNUSED = {op for op in range(256) if op not in LEGAL}


def make_cpu(program: bytes = b"", *, pc: int = 0) -> Intel4004:
    cpu = Intel4004(MCS4Bus(program))
    cpu.pc = pc
    return cpu


def snapshot(cpu: Intel4004) -> tuple:
    s = cpu.state
    return (
        cpu.pc,
        cpu.accumulator,
        cpu.carry,
        tuple(s.registers),
        tuple(s.stack),
        s.stack_depth,
        s.dcl,
        s.src,
        s.test,
    )


def test_exact_opcode_coverage() -> None:
    # Intel documents 46 instructions including NOP. The 256-byte opcode
    # space therefore has 46 defined opcode families/encodings, with the
    # parameterized forms expanding to 239 legal first bytes.
    assert len(LEGAL) == 239
    assert UNUSED == set(range(1, 0x10)) | {0xFE, 0xFF}
    assert INSTRUCTIONS[0x00].mnemonic == "NOP"
    assert INSTRUCTIONS[0xFD].mnemonic == "DCL"


@pytest.mark.parametrize("opcode", sorted(UNUSED))
def test_unused_opcodes_trap(opcode: int) -> None:
    cpu = make_cpu(bytes([opcode]))
    with pytest.raises(ValueError, match="unimplemented 4004 opcode"):
        cpu.step()


@pytest.mark.parametrize("opcode", sorted(LEGAL))
def test_every_legal_opcode_is_executable(opcode: int) -> None:
    # Give every two-byte instruction a harmless operand. The I/O instructions
    # are backed by a real MCS-4 bus, so this is also a smoke test for the full
    # decoder path.
    operand = 0x00
    if opcode == 0xE3:  # WPM belongs to the 4008/4009 programmable-memory path.
        return
    cpu = make_cpu(bytes([opcode, operand]))
    cpu.accumulator = 5
    cpu.carry = 1
    cpu.state.src = 0x12
    cpu.state.dcl = 0
    cpu.state.test = 0
    cpu.register_values[:] = [i & 0xF for i in range(16)]
    cpu.step()


def test_randomized_index_register_and_accumulator_instructions_against_reference() -> None:
    """Independent reference semantics for the pure register/ALU families."""
    rng = random.Random(0x4004)
    opcodes = [*range(0x60, 0xE0), *range(0xF0, 0xFD)]
    opcodes = [op for op in opcodes if op not in (0xE0,)]

    for _ in range(2000):
        opcode = rng.choice(opcodes)
        if opcode in range(0x70, 0x80):
            program = bytes([opcode, rng.randrange(256)])
        elif opcode in range(0x40, 0x60):
            continue
        else:
            program = bytes([opcode])

        cpu = make_cpu(program)
        cpu.accumulator = rng.randrange(16)
        cpu.carry = rng.randrange(2)
        cpu.register_values[:] = [rng.randrange(16) for _ in range(16)]
        before = snapshot(cpu)
        cpu.step()
        actual = snapshot(cpu)
        expected = reference_step(before, opcode, program[1] if len(program) > 1 else 0)
        assert actual == expected, f"opcode {opcode:02X}"


def reference_step(state: tuple, opcode: int, operand: int) -> tuple:
    pc, a, cy, regs, stack, depth, dcl, src, test = state
    regs = list(regs)
    stack = list(stack)
    old_pc = pc

    if 0x60 <= opcode <= 0x6F:
        regs[opcode & 0xF] = (regs[opcode & 0xF] + 1) & 0xF
        pc = (pc + 1) & 0xFFF
    elif 0x70 <= opcode <= 0x7F:
        pc = (pc + 2) & 0xFFF
        r = opcode & 0xF
        regs[r] = (regs[r] + 1) & 0xF
        if regs[r] != 0:
            pc = (old_pc & 0xF00) | operand
    elif 0x80 <= opcode <= 0x8F:
        x = a + regs[opcode & 0xF] + cy
        a, cy = x & 0xF, int(x > 15)
        pc = (pc + 1) & 0xFFF
    elif 0x90 <= opcode <= 0x9F:
        x = a - regs[opcode & 0xF] - (1 - cy)
        a, cy = x & 0xF, int(x >= 0)
        pc = (pc + 1) & 0xFFF
    elif 0xA0 <= opcode <= 0xAF:
        a = regs[opcode & 0xF]
        pc = (pc + 1) & 0xFFF
    elif 0xB0 <= opcode <= 0xBF:
        r = opcode & 0xF
        a, regs[r] = regs[r], a
        pc = (pc + 1) & 0xFFF
    elif 0xC0 <= opcode <= 0xCF:
        a = opcode & 0xF
        a, cy = a, cy
        pc = stack[0] if depth else 0
        if depth:
            stack[0], stack[1], stack[2] = stack[1], stack[2], 0
            depth -= 1
    elif 0xD0 <= opcode <= 0xDF:
        a = opcode & 0xF
        pc = (pc + 1) & 0xFFF
    elif 0xF0 <= opcode <= 0xFC:
        n = opcode & 0xF
        if n == 0:
            a, cy = 0, 0
        elif n == 1:
            cy = 0
        elif n == 2:
            x = a + 1
            a, cy = x & 15, int(x > 15)
        elif n == 3:
            cy ^= 1
        elif n == 4:
            a ^= 15
        elif n == 5:
            old_a = a
            a = ((old_a << 1) | cy) & 15
            cy = (old_a >> 3) & 1
        elif n == 6:
            old_a = a
            a = ((cy << 3) | (old_a >> 1)) & 15
            cy = old_a & 1
        elif n == 7:
            a, cy = cy, 0
        elif n == 8:
            old_a = a
            a = (old_a - 1) & 15
            cy = int(old_a != 0)
        elif n == 9:
            a, cy = (10 if cy else 9), 0
        elif n == 10:
            cy = 1
        elif n == 11:
            if a > 9 or cy:
                x = a + 6
                a = x & 15
                if x > 15:
                    cy = 1
        elif n == 12:
            a = {0: 0, 1: 1, 2: 2, 4: 3, 8: 4}.get(a, 15)
        pc = (pc + 1) & 0xFFF
    else:
        raise AssertionError(f"reference missing opcode {opcode:02X}")

    return (pc, a, cy, tuple(regs), tuple(stack), depth, dcl, src, test)


def test_all_register_indices() -> None:
    for r in range(16):
        cpu = make_cpu(bytes([0x60 | r]))
        cpu.register_values[r] = 0xF
        cpu.step()
        assert cpu.register_values[r] == 0


def test_dcl_decoder_bank_mapping() -> None:
    expected = {0: 0, 1: 1, 2: 2, 4: 3, 3: 4, 5: 5, 6: 6, 7: 7}
    for code, bank in expected.items():
        cpu = make_cpu(bytes([0xFD]))
        cpu.accumulator = code
        cpu.step()
        assert cpu._ram_bank() == bank


def test_src_addresses_all_register_pairs() -> None:
    for pair in range(8):
        cpu = make_cpu(bytes([0x20 | (pair << 1), 0xAB]))
        cpu.step()
        assert cpu.register_values[pair * 2 : pair * 2 + 2] == [0xA, 0xB]

        cpu = make_cpu(bytes([0x21 | (pair << 1)]))
        cpu.register_values[pair * 2 : pair * 2 + 2] = [0xA, 0xB]
        cpu.step()
        assert cpu.state.src == 0xAB


def test_ram_register_decode_is_not_stuck_on_register_zero() -> None:
    # SRC high nibble: chip=1, register=2; low nibble=3.
    cpu = Intel4004(MCS4Bus())
    bus = cpu.bus
    cpu.state.src = 0x63
    cpu.accumulator = 0xD
    cpu._io(0)  # WRM
    assert bus.ram[0][1].read(2, 3) == 0xD
    assert bus.ram[0][1].read(0, 3) == 0
