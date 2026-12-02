# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel8008 import INSTRUCTIONS, Intel8008, instruction
from emulator.cpu.intel8008.timing import Intel8008CycleType, Intel8008State
from emulator.devices.mcs8 import MCS8Bus


def cpu_with(*program):
    bus = MCS8Bus()
    bus.program[: len(program)] = bytes(program)
    return Intel8008(bus), bus


def test_reset_and_registers():
    cpu, _ = cpu_with()
    assert cpu.pc == 0
    assert cpu.registers_values == [0] * 7
    assert cpu.parity == 1
    assert cpu.stack_depth == 0


def test_immediate_load_and_register_transfer():
    cpu, _ = cpu_with(0x06, 0xA5, 0xC8)  # LAI A5; LBA
    cpu.step()
    cpu.step()
    assert cpu.accumulator == 0xA5
    assert cpu.registers_values[1] == 0xA5


def test_arithmetic_flags():
    cpu, _ = cpu_with(0x06, 1, 0x04, 1)  # LAI 1; ADI 1
    cpu.step()
    cpu.step()
    assert cpu.accumulator == 2
    assert cpu.zero == 0 and cpu.sign == 0 and cpu.parity == 0


def test_memory_load_store():
    cpu, bus = cpu_with(0x3E, 0x5A)  # LMI 5A
    cpu.registers_values[5] = 0x20
    cpu.registers_values[6] = 0x20
    cpu.step()
    assert bus.program[0x2020] == 0x5A


def test_call_and_return():
    cpu, bus = cpu_with(0x46, 0x05, 0x00)  # CAL 0005
    bus.program[5:8] = bytes([0x06, 0x2A, 0x07])
    cpu.step()
    assert cpu.pc == 5 and cpu.stack_depth == 1
    cpu.step()
    cpu.step()
    assert cpu.accumulator == 0x2A and cpu.pc == 3


def test_restart():
    cpu, bus = cpu_with(0x05)
    bus.program[8] = 0x06
    bus.program[9] = 0x33
    cpu.step()
    assert cpu.pc == 0
    cpu.pc = 8
    cpu.step()
    assert cpu.accumulator == 0x33


def test_io():
    cpu, bus = cpu_with(0x06, 0x7C, 0x51, 0x41)
    cpu.step()
    cpu.step()
    assert bus.ports[8] == 0x7C
    bus.ports[0] = 0x39
    cpu.pc = 3
    cpu.step()  # INP 0
    assert cpu.accumulator == 0x39


def test_halt_and_interrupt():
    cpu, _ = cpu_with(0x00)
    cpu.step()
    assert cpu.halted
    cpu.request_interrupt()
    cpu.step()
    assert cpu.stack_depth == 1
    assert not cpu.interrupt_pending


def test_state_round_trip():
    cpu, _ = cpu_with(0x06, 0x91)
    cpu.step()
    state = cpu.save_state()
    other, _ = cpu_with()
    other.load_state(state)
    assert other.save_state() == state


def test_negative_tick_rejected():
    cpu, _ = cpu_with()
    with pytest.raises(ValueError):
        cpu.tick(-1)


def test_all_register_transfer_encodings_except_lmm():
    for dst in range(7):
        for src in range(7):
            cpu, _ = cpu_with(0xC0 | (dst << 3) | src)
            cpu.registers_values[src] = 0x5A
            cpu.step()
            assert cpu.registers_values[dst] == 0x5A


def test_all_register_alu_encodings():
    for op in range(0x80, 0xC0):
        r = op & 7
        cpu, bus = cpu_with(op)
        cpu.accumulator = 0x55
        if r != 7:
            cpu.registers_values[r] = 0x0F
        else:
            cpu.registers_values[5] = 0
            cpu.registers_values[6] = 0x20
            bus.program[0x20] = 0x0F
        cpu.step()


def test_all_restart_encodings():
    for n in range(8):
        cpu, bus = cpu_with(0x05 | (n << 3))
        bus.program[0x123] = 0x05 | (n << 3)
        cpu.pc = 0x123
        cpu.step()
        assert cpu.pc == n * 8
        assert cpu.stack[0] == 0x124


def test_instruction_metadata_covers_all_256_opcodes():
    assert len(INSTRUCTIONS) == 256
    assert all(info.opcode == i for i, info in enumerate(INSTRUCTIONS))
    assert all(instruction(i) is INSTRUCTIONS[i] for i in range(256))
    assert [i for i, info in enumerate(INSTRUCTIONS) if info.mnemonic == "RESERVED"] == [
        0x22,
        0x2A,
        0x32,
        0x38,
        0x39,
        0x3A,
    ]


def test_instruction_metadata_key_encodings():
    assert instruction(0x00).mnemonic == "HLT" and instruction(0x00).states == (4,)
    assert instruction(0x02).mnemonic == "RLC" and instruction(0x02).states == (5,)
    assert instruction(0x3E).length == 2 and instruction(0x3E).states == (9,)
    assert instruction(0x41).mnemonic == "INP 0" and instruction(0x41).states == (8,)
    assert instruction(0x51).mnemonic == "OUT 8" and instruction(0x51).states == (6,)
    assert instruction(0x80).mnemonic == "ADA" and instruction(0x80).states == (5,)
    assert instruction(0x87).mnemonic == "ADM" and instruction(0x87).states == (8,)
    assert instruction(0xC0).mnemonic == "LAA" and instruction(0xC0).states == (5,)
    assert instruction(0xC7).mnemonic == "LAM" and instruction(0xC7).states == (8,)
    assert instruction(0xFF).mnemonic == "HLT"


def test_reserved_opcodes_trap():
    for op in (0x22, 0x2A, 0x32, 0x38, 0x39, 0x3A):
        cpu, _ = cpu_with(op)
        with pytest.raises(ValueError, match="reserved"):
            cpu.step()


def test_metadata_timing_matches_execution_for_representative_families():
    cases = [
        (0x00, 4),
        (0x02, 5),
        (0x04, 8),
        (0x05, 5),
        (0x06, 8),
        (0x10, 5),
        (0x3E, 9),
        (0x41, 8),
        (0x51, 6),
        (0x80, 5),
        (0x87, 8),
        (0xC0, 5),
        (0xC7, 8),
        (0xF8, 7),
    ]
    for op, states in cases:
        cpu, bus = cpu_with(op, 0)
        if op in (0xC7, 0x87):
            cpu.registers_values[5] = 0
            cpu.registers_values[6] = 0x20
            bus.program[0x20] = 0x12
        if op == 0xF8:
            cpu.registers_values[5] = 0
            cpu.registers_values[6] = 0x20
        assert cpu.step() == states


def test_all_return_aliases_are_executable():
    for op in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
        cpu, _ = cpu_with(op)
        cpu.stack[0] = 0x123
        cpu.stack_depth = 1
        assert cpu.step() == 5
        assert cpu.pc == 0x123


# Phase 4b-2: exhaustive data-path conformance.
def test_exhaustive_register_transfers_preserve_flags():
    for dst in range(7):
        for src in range(7):
            for value in (0x00, 0x01, 0x55, 0x80, 0xFF):
                cpu, _ = cpu_with(0xC0 | (dst << 3) | src)
                cpu.registers_values[src] = value
                cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
                assert cpu.step() == 5
                assert cpu.registers_values[dst] == value
                assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)


def test_exhaustive_memory_register_transfers():
    for reg in range(7):
        for value in (0x00, 0x01, 0x5A, 0x80, 0xFF):
            cpu, bus = cpu_with(0xF8 | reg)  # LMr
            cpu.registers_values[5] = 0x01
            cpu.registers_values[6] = 0x23
            cpu.registers_values[reg] = value
            address = ((cpu.registers_values[5] << 8) | cpu.registers_values[6]) & 0x3FFF
            cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
            assert cpu.step() == 7
            assert bus.program[address] == value
            assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)

            cpu, bus = cpu_with(0xC7 | (reg << 3))  # LrM
            cpu.registers_values[5] = 0x01
            cpu.registers_values[6] = 0x23
            bus.program[0x123] = value
            cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
            assert cpu.step() == 8
            assert cpu.registers_values[reg] == value
            assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)


def test_exhaustive_immediate_register_loads_and_lmi():
    for reg in range(7):
        for value in (0x00, 0x01, 0x55, 0x80, 0xFF):
            cpu, _ = cpu_with(0x06 | (reg << 3), value)
            cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
            assert cpu.step() == 8
            assert cpu.registers_values[reg] == value
            assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)

    for value in range(256):
        cpu, bus = cpu_with(0x3E, value)
        cpu.registers_values[5] = 0x02
        cpu.registers_values[6] = 0x34
        cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
        assert cpu.step() == 9
        assert bus.program[0x234] == value
        assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)


def test_exhaustive_inc_dec_data_path_and_flags():
    for reg in range(1, 7):
        for value in range(256):
            for decrement in (False, True):
                op = (reg << 3) | int(decrement)
                cpu, _ = cpu_with(op)
                cpu.registers_values[reg] = value
                cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
                assert cpu.step() == 5
                expected = (value - 1 if decrement else value + 1) & 0xFF
                assert cpu.registers_values[reg] == expected
                assert cpu.carry == 1
                assert cpu.zero == int(expected == 0)
                assert cpu.sign == ((expected >> 7) & 1)
                assert cpu.parity == int(expected.bit_count() % 2 == 0)


def test_exhaustive_rotates():
    for value in range(256):
        for carry in (0, 1):
            # RLC/RRC do not consume the incoming carry.
            cpu, _ = cpu_with(0x02)
            cpu.accumulator = value
            cpu.carry = carry
            old_flags = (cpu.zero, cpu.sign, cpu.parity)
            assert cpu.step() == 5
            assert cpu.accumulator == ((value << 1) | (value >> 7)) & 0xFF
            assert cpu.carry == (value >> 7)
            assert (cpu.zero, cpu.sign, cpu.parity) == old_flags

            cpu, _ = cpu_with(0x0A)
            cpu.accumulator = value
            cpu.carry = carry
            old_flags = (cpu.zero, cpu.sign, cpu.parity)
            assert cpu.step() == 5
            assert cpu.accumulator == ((value >> 1) | ((value & 1) << 7)) & 0xFF
            assert cpu.carry == (value & 1)
            assert (cpu.zero, cpu.sign, cpu.parity) == old_flags

            cpu, _ = cpu_with(0x12)
            cpu.accumulator = value
            cpu.carry = carry
            old_flags = (cpu.zero, cpu.sign, cpu.parity)
            assert cpu.step() == 5
            assert cpu.accumulator == ((value << 1) | carry) & 0xFF
            assert cpu.carry == (value >> 7)
            assert (cpu.zero, cpu.sign, cpu.parity) == old_flags

            cpu, _ = cpu_with(0x1A)
            cpu.accumulator = value
            cpu.carry = carry
            old_flags = (cpu.zero, cpu.sign, cpu.parity)
            assert cpu.step() == 5
            assert cpu.accumulator == ((value >> 1) | (carry << 7)) & 0xFF
            assert cpu.carry == (value & 1)
            assert (cpu.zero, cpu.sign, cpu.parity) == old_flags


# Phase 4b-3: exhaustive ALU and flag conformance.
def _reference_alu(family, a, value, carry):
    a &= 0xFF
    value &= 0xFF
    carry &= 1
    if family == "add":
        total = a + value
        result = total & 0xFF
        cy = int(total > 0xFF)
    elif family == "adc":
        total = a + value + carry
        result = total & 0xFF
        cy = int(total > 0xFF)
    elif family == "sub":
        total = a - value
        result = total & 0xFF
        cy = int(total < 0)
    elif family == "sbb":
        total = a - value - carry
        result = total & 0xFF
        cy = int(total < 0)
    elif family == "and":
        result = a & value
        cy = 0
    elif family == "xor":
        result = a ^ value
        cy = 0
    elif family == "or":
        result = a | value
        cy = 0
    elif family == "cmp":
        total = a - value
        result = total & 0xFF
        cy = int(total < 0)
        result_a = a
        return result_a, cy, int(result == 0), (result >> 7) & 1, int(result.bit_count() % 2 == 0)
    else:
        raise AssertionError(family)
    return result, cy, int(result == 0), (result >> 7) & 1, int(result.bit_count() % 2 == 0)


def test_exhaustive_alu_register_reference_model():
    opcodes = {
        "add": 0x80,
        "adc": 0x88,
        "sub": 0x90,
        "sbb": 0x98,
        "and": 0xA0,
        "xor": 0xA8,
        "or": 0xB0,
        "cmp": 0xB8,
    }
    for family, base in opcodes.items():
        for a in range(256):
            for value in range(256):
                carries = (0, 1) if family in ("adc", "sbb") else (1,)
                for carry in carries:
                    cpu, _ = cpu_with(base | 1)
                    cpu.accumulator = a
                    cpu.registers_values[1] = value
                    cpu.carry = carry
                    cpu.zero, cpu.sign, cpu.parity = 1, 0, 0
                    expected = _reference_alu(family, a, value, carry)
                    assert cpu.step() == 5
                    assert (cpu.accumulator, cpu.carry, cpu.zero, cpu.sign, cpu.parity) == expected


def test_exhaustive_alu_immediate_reference_model():
    opcodes = {
        "add": 0x04,
        "adc": 0x0C,
        "sub": 0x14,
        "sbb": 0x1C,
        "and": 0x24,
        "xor": 0x2C,
        "or": 0x34,
        "cmp": 0x3C,
    }
    for family, opcode in opcodes.items():
        for a in range(256):
            for value in range(256):
                carries = (0, 1) if family in ("adc", "sbb") else (1,)
                for carry in carries:
                    cpu, _ = cpu_with(opcode, value)
                    cpu.accumulator = a
                    cpu.carry = carry
                    cpu.zero, cpu.sign, cpu.parity = 1, 0, 0
                    expected = _reference_alu(family, a, value, carry)
                    assert cpu.step() == 8
                    assert (cpu.accumulator, cpu.carry, cpu.zero, cpu.sign, cpu.parity) == expected


def test_exhaustive_alu_memory_reference_model():
    opcodes = {
        "add": 0x87,
        "adc": 0x8F,
        "sub": 0x97,
        "sbb": 0x9F,
        "and": 0xA7,
        "xor": 0xAF,
        "or": 0xB7,
        "cmp": 0xBF,
    }
    for family, opcode in opcodes.items():
        for a in range(256):
            for value in range(256):
                carries = (0, 1) if family in ("adc", "sbb") else (1,)
                for carry in carries:
                    cpu, bus = cpu_with(opcode)
                    cpu.accumulator = a
                    cpu.registers_values[5] = 0
                    cpu.registers_values[6] = 0x20
                    bus.program[0x20] = value
                    cpu.carry = carry
                    cpu.zero, cpu.sign, cpu.parity = 1, 0, 0
                    expected = _reference_alu(family, a, value, carry)
                    assert cpu.step() == 8
                    assert (cpu.accumulator, cpu.carry, cpu.zero, cpu.sign, cpu.parity) == expected


# Phase 4b-4: exhaustive control-flow conformance.
CONTROL_CASES = [
    (0x40, 0, False, False),
    (0x42, 0, True, False),
    (0x48, 2, False, False),
    (0x4A, 2, True, False),
    (0x50, 4, False, False),
    (0x52, 4, True, False),
    (0x58, 6, False, False),
    (0x5A, 6, True, False),
    (0x60, 1, False, True),
    (0x62, 1, True, True),
    (0x68, 3, False, True),
    (0x6A, 3, True, True),
    (0x70, 5, False, True),
    (0x72, 5, True, True),
    (0x78, 7, False, True),
    (0x7A, 7, True, True),
]


def _set_condition(cpu, code, satisfied):
    # Set exactly the flag needed by the condition; leave the other flags distinct.
    cpu.carry, cpu.zero, cpu.sign, cpu.parity = 0, 0, 0, 1
    if code == 0:
        cpu.carry = 0 if satisfied else 1
    elif code == 1:
        cpu.carry = 1 if satisfied else 0
    elif code == 2:
        cpu.zero = 0 if satisfied else 1
    elif code == 3:
        cpu.zero = 1 if satisfied else 0
    elif code == 4:
        cpu.sign = 0 if satisfied else 1
    elif code == 5:
        cpu.sign = 1 if satisfied else 0
    elif code == 6:
        cpu.parity = 0 if satisfied else 1
    elif code == 7:
        cpu.parity = 1 if satisfied else 0


def test_all_conditional_jumps_both_outcomes_and_targets():
    target = 0x2A55
    for opcode, code, call, _ in CONTROL_CASES:
        for satisfied in (False, True):
            cpu, bus = cpu_with(opcode, target & 0xFF, (target >> 8) & 0x3F)
            cpu.pc = 0
            cpu.accumulator = 0xA5
            _set_condition(cpu, code, satisfied)
            flags_before = (cpu.carry, cpu.zero, cpu.sign, cpu.parity)
            assert cpu.step() == (11 if satisfied else 9)
            assert cpu.pc == (target if satisfied else 3)
            assert cpu.stack_depth == (0 if not call or not satisfied else 1)
            assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == flags_before
            assert cpu.accumulator == 0xA5
            if call and satisfied:
                assert cpu.stack[0] == 3


def test_all_unconditional_jump_and_call_encodings():
    for opcode, is_call in (
        (0x44, False),
        (0x46, True),
        (0x4C, False),
        (0x4E, True),
        (0x54, False),
        (0x56, True),
        (0x5C, False),
        (0x5E, True),
        (0x64, False),
        (0x66, True),
        (0x6C, False),
        (0x6E, True),
        (0x74, False),
        (0x76, True),
        (0x7C, False),
        (0x7E, True),
    ):
        for target in (0x0000, 0x0001, 0x00FF, 0x0100, 0x3FFE, 0x3FFF):
            cpu, _ = cpu_with(opcode, target & 0xFF, (target >> 8) & 0x3F)
            assert cpu.step() == 11
            assert cpu.pc == target
            assert cpu.stack_depth == (1 if is_call else 0)
            if is_call:
                assert cpu.stack[0] == 3


def test_conditional_returns_all_conditions_both_outcomes():
    return_ops = [
        (0x03, 0),
        (0x0B, 2),
        (0x13, 4),
        (0x1B, 6),
        (0x23, 1),
        (0x2B, 3),
        (0x33, 5),
        (0x3B, 7),
    ]
    for opcode, code in return_ops:
        for satisfied in (False, True):
            cpu, bus = cpu_with()
            cpu.pc = 0x1234
            bus.program[cpu.pc] = opcode
            cpu.stack[0] = 0x2BCD
            cpu.stack_depth = 1
            _set_condition(cpu, code, satisfied)
            assert cpu.step() == (5 if satisfied else 3)
            assert cpu.pc == (0x2BCD if satisfied else 0x1235)
            assert cpu.stack_depth == (0 if satisfied else 1)


def test_all_unconditional_return_aliases():
    for opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
        cpu, bus = cpu_with()
        cpu.pc = 0x1000
        bus.program[cpu.pc] = opcode
        cpu.stack[0] = 0x3ABC
        cpu.stack_depth = 1
        assert cpu.step() == 5
        assert cpu.pc == 0x3ABC
        assert cpu.stack_depth == 0


def test_restart_pushes_next_pc_and_jumps_to_all_vectors():
    for n in range(8):
        opcode = 0x05 | (n << 3)
        cpu, bus = cpu_with()
        cpu.pc = 0x2345
        bus.program[cpu.pc] = opcode
        assert cpu.step() == 5
        assert cpu.pc == n * 8
        assert cpu.stack_depth == 1
        assert cpu.stack[0] == 0x2346


def test_stack_is_lifo_and_wraps_after_eight_levels():
    cpu, _ = cpu_with()
    for value in range(8):
        cpu._push(value * 0x111)
    assert cpu.stack_depth == 8
    assert cpu.stack[0] == 0x777
    assert cpu.stack[7] == 0x000

    # The ninth push overwrites the oldest saved PC, matching the rotating
    # eight-entry hardware stack rather than growing beyond eight entries.
    cpu._push(0x3FFF)
    assert cpu.stack_depth == 8
    assert cpu.stack[0] == 0x3FFF
    assert cpu.stack[7] == 0x111
    values = [cpu._pop() for _ in range(8)]
    assert values == [0x3FFF, 0x777, 0x666, 0x555, 0x444, 0x333, 0x222, 0x111]
    assert cpu.stack_depth == 0


def test_control_flow_address_fetch_wraps_pc_at_14_bits():
    target = 0x3FFF
    cpu, bus = cpu_with()
    cpu.pc = 0x3FFE
    bus.program[0x3FFE] = 0x44
    bus.program[0x3FFF] = target & 0xFF
    bus.program[0x0000] = (target >> 8) & 0x3F
    assert cpu.step() == 11
    assert cpu.pc == target


def test_conditional_not_taken_still_consumes_both_address_bytes():
    cpu, bus = cpu_with(0x40, 0xAA, 0x15, 0x06, 0x55)
    cpu.carry = 1
    assert cpu.step() == 9
    assert cpu.pc == 3
    assert bus.program[3] == 0x06
    assert cpu.accumulator == 0


def test_call_return_round_trip_uses_address_after_three_byte_call():
    target = 0x0120
    cpu, bus = cpu_with(0x46, target & 0xFF, target >> 8)
    bus.program[target] = 0x3F
    assert cpu.step() == 11
    assert cpu.pc == target
    assert cpu.stack[0] == 3
    assert cpu.stack_depth == 1
    assert cpu.step() == 5
    assert cpu.pc == 3
    assert cpu.stack_depth == 0


def test_control_flow_does_not_modify_flags_or_general_registers():
    cpu, _ = cpu_with(0x46, 0x00, 0x20)
    cpu.registers_values[:] = [0x11, 0x22, 0x33, 0x44, 0x55, 0x00, 0x10]
    cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
    regs_before = list(cpu.registers_values)
    flags_before = (cpu.carry, cpu.zero, cpu.sign, cpu.parity)
    assert cpu.step() == 11
    assert cpu.pc == 0x2000
    assert cpu.registers_values == regs_before
    assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == flags_before


def test_reserved_control_encodings_remain_trapped():
    # 38/39/3A are reserved and must not be mistaken for INC/DEC/ALU forms.
    for opcode in (0x22, 0x2A, 0x32, 0x38, 0x39, 0x3A):
        cpu, _ = cpu_with(opcode)
        with pytest.raises(ValueError, match="reserved"):
            cpu.step()


# Phase 4b-5: I/O and interrupt functional conformance.
def test_all_input_ports_load_accumulator_without_changing_flags():
    for port in range(8):
        opcode = 0x41 + (port << 1)
        cpu, bus = cpu_with(opcode)
        bus.ports[port] = (port * 0x31 + 0x17) & 0xFF
        cpu.accumulator = 0xA5
        cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
        flags_before = (cpu.carry, cpu.zero, cpu.sign, cpu.parity)
        assert cpu.step() == 8
        assert cpu.accumulator == bus.ports[port]
        assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == flags_before


def test_all_output_ports_write_accumulator_without_changing_flags():
    for port in range(8, 32):
        opcode = 0x51 + ((port - 8) << 1)
        cpu, bus = cpu_with(opcode)
        cpu.accumulator = (port * 0x27 + 0x43) & 0xFF
        cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
        flags_before = (cpu.carry, cpu.zero, cpu.sign, cpu.parity)
        assert cpu.step() == 6
        assert bus.ports[port] == cpu.accumulator
        assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == flags_before


def test_input_and_output_port_aliasing_is_masked_by_bus():
    bus = MCS8Bus()
    bus.write_port(0x20, 0x5A)
    assert bus.read_port(0x00) == 0x5A
    bus.write_port(0x3F, 0xA5)
    assert bus.read_port(0x1F) == 0xA5


def test_interrupt_accepts_restart_and_saves_interrupted_pc():
    for n in range(8):
        cpu, bus = cpu_with()
        cpu.pc = 0x2345
        bus.interrupt_opcode = 0x05 | (n << 3)
        cpu.request_interrupt()
        assert cpu.step() == 4
        assert not cpu.interrupt_pending
        assert not cpu.halted
        assert cpu.pc == n * 8
        assert cpu.stack_depth == 1
        assert cpu.stack[0] == 0x2345


def test_interrupt_accepts_call_and_returns_to_interrupted_pc():
    target = 0x1234
    cpu, bus = cpu_with()
    cpu.pc = 0x0200
    bus.program[0x0200] = target & 0xFF
    bus.program[0x0201] = (target >> 8) & 0x3F
    bus.interrupt_opcode = 0x46
    cpu.request_interrupt()
    assert cpu.step() == 4
    assert not cpu.interrupt_pending
    assert cpu.pc == target
    assert cpu.stack[0] == 0x0200
    assert cpu.stack_depth == 1


def test_interrupt_request_clears_halt_and_executes_at_current_pc():
    cpu, bus = cpu_with(0xFF)
    assert cpu.step() == 4
    assert cpu.halted
    cpu.pc = 0x0100
    bus.interrupt_opcode = 0x05
    cpu.request_interrupt()
    assert not cpu.halted
    assert cpu.step() == 4
    assert cpu.pc == 0
    assert cpu.stack[0] == 0x0100


def test_interrupt_request_is_consumed_once():
    cpu, bus = cpu_with()
    cpu.pc = 0x0100
    bus.interrupt_opcode = 0x05
    cpu.request_interrupt()
    assert cpu.step() == 4
    assert not cpu.interrupt_pending
    cpu.pc = 0x0100
    bus.program[0x0100] = 0x06
    bus.program[0x0101] = 0x7A
    assert cpu.step() == 8
    assert cpu.accumulator == 0x7A
    assert cpu.stack_depth == 1


def test_interrupt_restart_return_round_trip():
    cpu, bus = cpu_with()
    cpu.pc = 0x2345
    bus.interrupt_opcode = 0x1D  # RST 3 -> 0x18
    bus.program[0x18] = 0x07
    cpu.request_interrupt()
    assert cpu.step() == 4
    assert cpu.pc == 0x18
    assert cpu.stack[0] == 0x2345
    assert cpu.step() == 5
    assert cpu.pc == 0x2345
    assert cpu.stack_depth == 0


def test_interrupt_custom_callable_opcode_source():
    cpu, bus = cpu_with()
    cpu.pc = 0x0555
    calls = []

    def interrupt_opcode():
        calls.append(True)
        return 0x25  # RST 4

    bus.interrupt_opcode = interrupt_opcode
    cpu.request_interrupt()
    assert cpu.step() == 4
    assert calls == [True]
    assert cpu.pc == 0x20
    assert cpu.stack[0] == 0x0555


# Phase 4b-6: state serialization and regression.
def test_cpu_state_serializes_complete_mutable_state():
    cpu, _ = cpu_with()
    cpu.pc = 0x2A55
    cpu.registers_values[:] = [0x10, 0x21, 0x32, 0x43, 0x54, 0x05, 0x66]
    cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
    cpu.stack[:] = [0x1234, 0x2345, 0x3456, 0x0000, 0x3FFF, 0, 0, 0]
    cpu.stack_depth = 5
    cpu.halted = True
    cpu.interrupt_pending = True

    state = cpu.save_state()
    assert set(state) == {
        "pc",
        "registers",
        "carry",
        "zero",
        "sign",
        "parity",
        "stack",
        "stack_depth",
        "halted",
        "interrupt_pending",
        "interrupt_line",
        "startup_remaining",
    }

    other, _ = cpu_with()
    other.load_state(state)
    assert other.save_state() == state


def test_cpu_state_is_snapshot_not_aliases():
    cpu, _ = cpu_with()
    cpu.registers_values[:] = [1, 2, 3, 4, 5, 6, 7]
    cpu.stack[:] = list(range(8))
    state = cpu.save_state()

    state["registers"][0] = 0xFF
    state["stack"][0] = 0x3FFF
    assert cpu.registers_values[0] == 1
    assert cpu.stack[0] == 0


def test_cpu_state_restore_masks_register_pc_and_stack_values():
    cpu, _ = cpu_with()
    state = cpu.save_state()
    state["pc"] = 0xFFFF
    state["registers"] = [0x100 + i for i in range(7)]
    state["stack"] = [0x4000 + i for i in range(8)]
    state["carry"] = 3
    state["zero"] = 2
    state["sign"] = -1
    state["parity"] = 4
    cpu.load_state(state)
    assert cpu.pc == 0x3FFF
    assert cpu.registers_values == list(range(7))
    assert cpu.stack == list(range(8))
    assert (cpu.carry, cpu.zero, cpu.sign, cpu.parity) == (1, 0, 1, 0)


def test_cpu_state_rejects_invalid_register_count():
    cpu, _ = cpu_with()
    state = cpu.save_state()
    state["registers"] = [0] * 6
    with pytest.raises(ValueError, match="invalid 8008 state"):
        cpu.load_state(state)


def test_cpu_state_rejects_invalid_stack_count():
    cpu, _ = cpu_with()
    state = cpu.save_state()
    state["stack"] = [0] * 7
    with pytest.raises(ValueError, match="invalid 8008 state"):
        cpu.load_state(state)


def test_cpu_state_rejects_invalid_stack_depth():
    cpu, _ = cpu_with()
    state = cpu.save_state()
    for depth in (-1, 9):
        state["stack_depth"] = depth
        with pytest.raises(ValueError, match="invalid 8008 stack depth"):
            cpu.load_state(state)


def test_cpu_state_restores_deterministic_execution_point():
    cpu, bus = cpu_with(0x06, 0x42, 0x0E, 0x11, 0x80, 0x07)
    cpu.step()  # LAI 42
    state = cpu.save_state()

    first = []
    for _ in range(2):
        first.append(cpu.step())
    first_state = cpu.save_state()

    cpu.load_state(state)
    second = []
    for _ in range(2):
        second.append(cpu.step())
    second_state = cpu.save_state()

    assert first == second
    assert first_state == second_state
    assert bus.program[0:6] == bytes([0x06, 0x42, 0x0E, 0x11, 0x80, 0x07])


def test_bus_state_serializes_program_ports_and_interrupt_opcode():
    bus = MCS8Bus()
    bus.program[0x1234] = 0xA5
    bus.ports[7] = 0x5A
    bus.interrupt_opcode = 0x2D
    state = bus.save_state()

    other = MCS8Bus()
    other.load_state(state)
    assert other.program[0x1234] == 0xA5
    assert other.ports[7] == 0x5A
    assert other.interrupt_opcode == 0x2D
    assert other.save_state() == state


def test_bus_state_snapshot_does_not_alias_memory_or_ports():
    bus = MCS8Bus()
    bus.program[0] = 0x12
    bus.ports[0] = 0x34
    state = bus.save_state()
    bus.program[0] = 0x56
    bus.ports[0] = 0x78
    assert state["program"][0] == 0x12
    assert state["ports"][0] == 0x34


def test_bus_state_rejects_invalid_memory_or_port_sizes():
    bus = MCS8Bus()
    state = bus.save_state()
    state["program"] = bytes(0x100)
    with pytest.raises(ValueError, match="invalid MCS-8 state"):
        bus.load_state(state)
    state = bus.save_state()
    state["ports"] = bytes(31)
    with pytest.raises(ValueError, match="invalid MCS-8 state"):
        bus.load_state(state)


def test_8008_state_codes_match_intel_8008_documentation():
    from emulator.cpu.intel8008.timing import Intel8008State

    assert Intel8008State.T1.code == (0, 1, 0)
    assert Intel8008State.T1I.code == (0, 1, 1)
    assert Intel8008State.T2.code == (0, 0, 1)
    assert Intel8008State.WAIT.code == (0, 0, 0)
    assert Intel8008State.T3.code == (1, 0, 0)
    assert Intel8008State.STOPPED.code == (1, 1, 0)
    assert Intel8008State.T4.code == (1, 1, 1)
    assert Intel8008State.T5.code == (1, 0, 1)


def test_8008_trace_reports_five_state_register_instruction():
    from emulator.cpu.intel8008.timing import Intel8008State

    cpu, _ = cpu_with(0xC0)  # LAA
    events = cpu.trace_next_instruction()
    assert [event.state for event in events] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.T3,
        Intel8008State.T4,
        Intel8008State.T5,
    ]
    assert all(event.cycle_type.value == "PCI" for event in events)


def test_8008_trace_reports_three_state_fetch_for_untaken_branch():
    from emulator.cpu.intel8008.timing import Intel8008State

    cpu, _ = cpu_with(0x60, 0x34, 0x12)  # JTC, condition false after reset
    events = cpu.trace_next_instruction()
    assert len(events) == 9
    assert [event.state for event in events[:3]] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.T3,
    ]


def test_8008_interrupt_trace_uses_t1i():
    from emulator.cpu.intel8008.timing import Intel8008State

    cpu, _ = cpu_with(0x00)
    cpu.request_interrupt()
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert events[0].interrupt


def test_8008_bus_trace_instruction_fetch_exposes_multiplexed_address_and_pci():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0] = 0xC1  # MOV B,A
    events = cpu.trace_next_instruction_bus()
    assert [event.state for event in events] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.T3,
    ]
    assert events[0].data == 0x00
    assert events[1].data == 0x00  # high address + PCI control
    assert events[2].data == 0xC1
    assert events[2].direction == "in"
    assert events[0].sync


def test_8008_bus_trace_immediate_instruction_has_pcr_second_cycle():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0xA5))  # LrI B,0xA5
    events = cpu.trace_next_instruction_bus()
    assert [event.cycle for event in events] == [1, 1, 1, 2, 2, 2]
    assert events[3].cycle_type == Intel8008CycleType.PCR
    assert events[3].data == 0x01
    assert events[4].data == 0x40  # PCR control (01) in D6/D7
    assert events[5].data == 0xA5


def test_8008_bus_trace_memory_write_marks_pcw_and_data_out():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.registers8[1] = 0x5A
    cpu.registers8[5] = 0x12
    cpu.registers8[6] = 0x34
    bus.program[0] = 0xF9  # MOV M,B
    events = cpu.trace_next_instruction_bus()
    assert events[3].cycle_type == Intel8008CycleType.PCW
    assert events[3].data == 0x34
    assert events[4].data == 0xD2  # upper address 0x12 + PCW control (11)
    assert events[5].data == 0x5A
    assert events[5].direction == "out"


def test_8008_bus_trace_inserts_wait_state_before_t3_when_not_ready():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0] = 0xC1  # MOV B,A
    bus.ready = False
    events = cpu.trace_next_instruction_bus()
    assert [event.state for event in events] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.WAIT,
        Intel8008State.T3,
    ]
    assert events[2].data is None
    assert events[3].data == 0xC1


def test_8008_bus_trace_supports_multiple_wait_states():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0xA5))
    bus.wait_states = 2
    events = cpu.trace_next_instruction_bus()
    assert [event.state for event in events] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.WAIT,
        Intel8008State.WAIT,
        Intel8008State.T3,
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.WAIT,
        Intel8008State.WAIT,
        Intel8008State.T3,
    ]
    assert events[4].data == 0x06
    assert events[9].data == 0xA5


def test_8008_bus_ready_state_is_serialized():
    bus = MCS8Bus()
    bus.ready = False
    bus.wait_states = 3
    state = bus.save_state()
    restored = MCS8Bus()
    restored.load_state(state)
    assert restored.ready is False
    assert restored.wait_states == 3


def test_8008_timing_trace_reports_wait_state_before_t3():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0] = 0xC1
    bus.ready = False
    events = cpu.trace_next_instruction()
    assert [event.state for event in events] == [
        Intel8008State.T1,
        Intel8008State.T2,
        Intel8008State.WAIT,
        Intel8008State.T3,
        Intel8008State.T4,
        Intel8008State.T5,
    ]
    assert events[2].wait is True


# Phase 4c-5: interrupt bus-cycle reconstruction.
def test_8008_interrupt_restart_bus_trace_uses_t1i_and_jammed_opcode():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.pc = 0x2345
    bus.interrupt_opcode = 0x1D  # RST 3
    cpu.request_interrupt()
    events = cpu.trace_next_instruction_bus()

    assert [event.state for event in events] == [
        Intel8008State.T1I,
        Intel8008State.T2,
        Intel8008State.T3,
    ]
    assert all(event.interrupt for event in events)
    assert events[0].address == 0x2345
    assert events[0].data == 0x45
    assert events[1].data == 0x23  # upper address 0x23 + PCI control 00
    assert events[2].data == 0x1D
    assert events[2].direction == "in"


def test_8008_interrupt_call_fetches_operands_after_t1i_cycle():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.pc = 0x0200
    bus.program[0x0200:0x0202] = bytes((0x34, 0x12))
    bus.interrupt_opcode = 0x46  # CAL
    cpu.request_interrupt()
    events = cpu.trace_next_instruction_bus()

    assert [event.state for event in events[:3]] == [
        Intel8008State.T1I,
        Intel8008State.T2,
        Intel8008State.T3,
    ]
    assert [event.cycle for event in events] == [1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert [event.cycle_type for event in events[3:]] == [
        Intel8008CycleType.PCR,
        Intel8008CycleType.PCR,
        Intel8008CycleType.PCR,
        Intel8008CycleType.PCR,
        Intel8008CycleType.PCR,
        Intel8008CycleType.PCR,
    ]
    assert events[3].address == 0x0200
    assert events[5].data == 0x34
    assert events[6].address == 0x0201
    assert events[8].data == 0x12


def test_8008_interrupt_trace_preserves_wait_insertion():
    from emulator.cpu.intel8008.timing import Intel8008State

    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.pc = 0x0400
    bus.interrupt_opcode = 0x05
    bus.ready = False
    bus.wait_states = 2
    cpu.request_interrupt()
    events = cpu.trace_next_instruction_bus()

    assert [event.state for event in events] == [
        Intel8008State.T1I,
        Intel8008State.T2,
        Intel8008State.WAIT,
        Intel8008State.WAIT,
        Intel8008State.T3,
    ]
    assert all(event.interrupt for event in events)
    assert all(event.cycle == 1 for event in events)


def test_8008_interrupt_timing_uses_injected_instruction_length():
    from emulator.cpu.intel8008.timing import Intel8008State

    cases = ((0x05, 5), (0x06, 8), (0x46, 11), (0x00, 4))
    for opcode, count in cases:
        bus = MCS8Bus()
        cpu = Intel8008(bus)
        cpu.pc = 0x0200
        bus.interrupt_opcode = opcode
        bus.program[0x0200:0x0202] = bytes((0x34, 0x12))
        cpu.request_interrupt()
        events = cpu.trace_next_instruction()
        assert len(events) == count
        assert events[0].state is Intel8008State.T1I
        assert all(event.interrupt for event in events)


# Phase 4d: interrupt, READY and HALT hardware behavior.
# Phase 4d-2: interrupt recognition boundary behavior.
def test_8008_interrupt_released_before_fetch_boundary_is_not_acknowledged():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0xAA))
    cpu.request_interrupt()
    cpu.clear_interrupt()
    assert cpu.interrupt_line is False
    assert cpu.interrupt_pending is False
    assert cpu.step() == 8
    assert cpu.accumulator == 0xAA
    assert cpu.pc == 2


def test_8008_interrupt_is_not_sampled_mid_instruction():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:4] = bytes((0x06, 0xAA, 0x06, 0x55))
    assert cpu.step() == 8
    cpu.request_interrupt()
    # The request cannot retroactively replace the instruction that has
    # already completed; it is recognized at the following fetch boundary.
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert cpu.pc == 0
    assert cpu.stack[0] == 2


def test_8008_interrupt_acknowledgement_clears_line_before_next_pci():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    cpu.step()
    assert cpu.interrupt_line is False
    assert cpu.interrupt_pending is False


def test_8008_interrupt_is_an_edge_at_instruction_fetch_boundary():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0xAA))
    cpu.request_interrupt()
    assert cpu.interrupt_line is True
    assert cpu.interrupt_pending is True
    cpu.step()
    assert cpu.interrupt_pending is False
    assert cpu.interrupt_line is False
    assert cpu.accumulator == 0


def test_8008_interrupt_releases_stopped_state_without_executing_rom_opcode():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0] = 0x06
    bus.program[1] = 0xAA
    cpu.halted = True
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    cpu.step()
    assert cpu.halted is False
    assert cpu.pc == 0


def test_8008_halt_preserves_registers_flags_and_memory():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.accumulator = 0x5A
    cpu.carry = 1
    cpu.zero = 1
    cpu.sign = 1
    cpu.parity = 0
    bus.program[0x1234] = 0xA5
    cpu.pc = 0x1234
    cpu.halted = True
    state = cpu.save_state()
    assert cpu.step() == 4
    assert cpu.save_state() == state


def test_8008_power_on_reset_models_sixteen_clock_period_clear_interval():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.accumulator = 0xFF
    cpu.pc = 0x3FFF
    cpu.power_on_reset()
    assert cpu.halted is True
    assert cpu.startup_remaining == 16
    assert cpu.step() == 4
    assert cpu.startup_remaining == 16
    assert cpu.startup_tick(15) == 15
    assert cpu.startup_remaining == 1
    assert cpu.startup_tick(1) == 1
    assert cpu.startup_remaining == 0


def test_8008_power_on_reset_can_be_released_by_interrupt():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.power_on_reset()
    cpu.startup_tick(16)
    bus.interrupt_opcode = 0x05
    cpu.request_interrupt()
    cpu.step()
    assert cpu.halted is False
    assert cpu.pc == 0


def test_8008_ready_low_does_not_affect_stopped_state():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.halted = True
    bus.ready = False
    bus.wait_states = 7
    assert cpu.step() == 4
    assert cpu.halted is True


def test_8008_interrupt_state_is_serialized():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.interrupt_line = True
    cpu.interrupt_pending = True
    cpu.startup_remaining = 9
    state = cpu.save_state()
    restored = Intel8008(MCS8Bus())
    restored.load_state(state)
    assert restored.interrupt_line is True
    assert restored.interrupt_pending is True
    assert restored.startup_remaining == 9


# Phase 4d-3: HALT/STOPPED and power-on startup sequencing.
def test_power_on_enters_startup_stopped_state_without_running_program():
    cpu, bus = cpu_with(0x06, 0x5A)
    bus.program[0] = 0x06
    cpu.accumulator = 0xA5
    cpu.registers_values[1] = 0x7C
    cpu.stack[0] = 0x1234
    cpu.stack_depth = 1
    cpu.power_on_reset()
    assert cpu.halted
    assert cpu.startup_remaining == 16
    assert cpu.pc == 0
    assert cpu.registers_values == [0] * 7
    assert cpu.stack == [0] * 8
    assert cpu.stack_depth == 0
    assert cpu.step() == 4
    assert cpu.startup_remaining == 16
    assert cpu.accumulator == 0


def test_startup_requires_sixteen_clock_periods_before_normal_operation():
    cpu, bus = cpu_with(0x06, 0x5A)
    cpu.power_on_reset()
    assert cpu.startup_tick(15) == 15
    assert cpu.startup_remaining == 1
    assert cpu.halted
    assert cpu.step() == 4
    assert cpu.startup_remaining == 1
    assert cpu.startup_tick(1) == 1
    assert cpu.startup_remaining == 0
    assert cpu.halted
    cpu.request_interrupt()
    assert not cpu.halted
    cpu.step()
    assert cpu.accumulator == 0
    assert cpu.stack[0] == 0


def test_startup_tick_clamps_at_zero_and_rejects_negative_periods():
    cpu, _ = cpu_with()
    cpu.power_on_reset()
    assert cpu.startup_tick(100) == 16
    assert cpu.startup_remaining == 0
    assert cpu.startup_tick(1) == 0
    with pytest.raises(ValueError):
        cpu.startup_tick(-1)


def test_startup_interrupt_does_not_escape_stopped_until_startup_finishes():
    cpu, _ = cpu_with()
    cpu.power_on_reset()
    cpu.request_interrupt()
    assert cpu.halted
    assert cpu.interrupt_pending
    assert cpu.step() == 4
    assert cpu.startup_remaining == 16
    cpu.startup_tick(16)
    assert cpu.startup_remaining == 0
    assert cpu.halted
    cpu.step()
    assert not cpu.interrupt_pending
    assert not cpu.interrupt_line


def test_ordinary_halt_preserves_state_until_interrupt():
    cpu, _ = cpu_with(0x00)
    cpu.accumulator = 0x5A
    cpu.registers_values[1] = 0xA6
    cpu.carry, cpu.zero, cpu.sign, cpu.parity = 1, 0, 1, 0
    cpu.step()
    snapshot = cpu.save_state()
    assert cpu.halted
    assert cpu.step() == 4
    assert cpu.save_state() == snapshot
    cpu.request_interrupt()
    assert not cpu.halted


# Phase 4d-4: READY/WAIT interaction with interrupt and STOPPED states.
def test_ready_low_inserts_wait_without_changing_instruction_execution():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = False
    events = cpu.trace_next_instruction()
    assert any(event.state is Intel8008State.WAIT for event in events)
    assert cpu.accumulator == 0x5A
    assert cpu.pc == 2


def test_ready_high_removes_wait_states():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = True
    bus.wait_states = 0
    events = cpu.trace_next_instruction()
    assert not any(event.state is Intel8008State.WAIT for event in events)


def test_configured_wait_states_are_preserved_when_ready_is_high():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = True
    bus.wait_states = 3
    events = cpu.trace_next_instruction()
    assert sum(event.state is Intel8008State.WAIT for event in events) == 6


def test_interrupt_asserted_during_wait_is_deferred_to_next_fetch_boundary():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = False

    def wait_source():
        cpu.request_interrupt()
        return 1

    bus.wait_states = wait_source
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1
    assert any(event.state is Intel8008State.WAIT for event in events)
    assert cpu.accumulator == 0x5A
    assert cpu.pc == 2
    assert cpu.interrupt_pending
    assert cpu.step() == 4
    assert cpu.interrupt_pending is False
    assert cpu.interrupt_line is False


def test_ready_low_does_not_prevent_interrupt_at_fetch_boundary():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = False
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert all(event.interrupt for event in events)


def test_stopped_state_has_no_ready_wait_activity():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.ready = False
    bus.wait_states = 100
    cpu.halted = True
    events = cpu.trace_next_instruction()
    assert len(events) == 1
    assert events[0].state is Intel8008State.STOPPED
    assert not events[0].wait
    assert cpu.halted


def test_startup_stopped_state_has_no_ready_wait_activity():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.ready = False
    bus.wait_states = 100
    cpu.power_on_reset()
    events = cpu.trace_next_instruction()
    assert len(events) == 1
    assert events[0].state is Intel8008State.STOPPED
    assert cpu.startup_remaining == 16


def test_interrupt_after_wait_still_uses_t1i_on_following_fetch():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    bus.program[0:2] = bytes((0x06, 0x5A))
    bus.ready = False
    bus.wait_states = 2
    cpu.trace_next_instruction()
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert events[0].interrupt
    assert cpu.pc == 0


def test_8008_state_to_clock_period_conversion():
    from emulator.cpu.intel8008.timing import clock_periods_for_states

    assert clock_periods_for_states(3) == 6
    assert clock_periods_for_states(5) == 10
    assert clock_periods_for_states(11) == 22
    with pytest.raises(ValueError):
        clock_periods_for_states(-1)
