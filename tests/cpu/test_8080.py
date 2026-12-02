# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel8080 import Intel8080
from emulator.devices.mcs80 import MCS80Bus


def cpu_with(*program):
    bus = MCS80Bus()
    bus.program[: len(program)] = bytes(program)
    return Intel8080(bus), bus


def run(cpu, count):
    for _ in range(count):
        cpu.step()


def test_reset_and_registers():
    cpu, _ = cpu_with()
    assert cpu.pc == 0 and cpu.sp == 0
    assert cpu.registers8 == [0] * 7
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (0, 0, 0, 0, 0)
    assert not cpu.halted and not cpu.interrupt_enabled


def test_register_pairs_and_data_path():
    cpu, _ = cpu_with(0x01, 0x34, 0x12, 0x11, 0x78, 0x56, 0x21, 0xBC, 0x9A)
    run(cpu, 3)
    assert (cpu.b, cpu.c) == (0x12, 0x34)
    assert (cpu.d, cpu.e) == (0x56, 0x78)
    assert (cpu.h, cpu.l) == (0x9A, 0xBC)


def test_mvi_mov_and_memory_transfers():
    cpu, bus = cpu_with(0x3E, 0xA5, 0x78, 0x7E, 0x77)
    cpu.h, cpu.l = 0x20, 0x00
    cpu.step()
    assert cpu.a == 0xA5
    cpu.step()
    assert cpu.a == 0
    cpu.step()
    assert bus.program[0x2000] == 0


def test_inr_dcr_preserve_carry_and_set_auxiliary_carry():
    cpu, _ = cpu_with(0x04, 0x05)
    cpu.b = 0x0F
    cpu.carry = 1
    cpu.step()
    assert cpu.b == 0x10 and cpu.auxiliary_carry == 1 and cpu.carry == 1
    cpu.step()
    # DCR from 0x10: the low nibble is zero, so there is a borrow out of bit 3 and AC clears.
    assert cpu.b == 0x0F and cpu.auxiliary_carry == 0 and cpu.carry == 1


def test_inx_dcx_and_sp():
    cpu, _ = cpu_with(0x03, 0x0B, 0x33, 0x3B)
    cpu.b, cpu.c = 0x12, 0xFF
    cpu.step()
    assert (cpu.b, cpu.c) == (0x13, 0x00)
    cpu.step()
    assert (cpu.b, cpu.c) == (0x12, 0xFF)
    cpu.sp = 0xFFFF
    cpu.pc = 2
    cpu.step()
    assert cpu.sp == 0
    cpu.step()
    assert cpu.sp == 0xFFFF


def test_alu_flags_and_compare():
    cpu, _ = cpu_with(0xC6, 0x01, 0xCE, 0x01, 0xD6, 0x03, 0xFE, 0x00)
    cpu.accumulator = 0xFF
    cpu.step()
    assert cpu.accumulator == 0 and cpu.carry == 1 and cpu.zero == 1 and cpu.parity == 1
    cpu.step()
    assert cpu.accumulator == 2 and cpu.carry == 0
    cpu.step()
    assert cpu.accumulator == 0xFF and cpu.carry == 1
    cpu.step()
    assert cpu.accumulator == 0xFF and cpu.carry == 0


def test_logic_flags():
    cpu, _ = cpu_with(0xE6, 0xF0, 0xEE, 0x0F, 0xF6, 0x00)
    cpu.accumulator = 0x0F
    cpu.step()
    assert cpu.accumulator == 0 and cpu.zero == 1 and cpu.auxiliary_carry == 1 and cpu.carry == 0
    cpu.step()
    assert cpu.accumulator == 0x0F and cpu.zero == 0 and cpu.parity == 1
    cpu.step()
    assert cpu.accumulator == 0x0F


def test_rotates():
    cpu, _ = cpu_with(0x07, 0x0F, 0x17, 0x1F)
    cpu.a = 0x81
    cpu.step()
    assert (cpu.a, cpu.carry) == (0x03, 1)
    cpu.step()
    assert (cpu.a, cpu.carry) == (0x81, 1)
    cpu.step()
    assert (cpu.a, cpu.carry) == (0x03, 1)
    cpu.step()
    assert (cpu.a, cpu.carry) == (0x81, 1)


def test_dad_daa_and_misc_accumulator_ops():
    cpu, _ = cpu_with(0x09, 0x27, 0x2F, 0x37, 0x3F)
    cpu.b, cpu.c = 0x12, 0x34
    cpu.h, cpu.l = 0xFF, 0xFF
    cpu.step()
    assert (cpu.h, cpu.l, cpu.carry) == (0x12, 0x33, 1)
    cpu.a = 0x9A
    cpu.auxiliary_carry = 0
    cpu.carry = 0
    cpu.step()
    assert cpu.a == 0x00 and cpu.carry == 1 and cpu.zero == 1
    cpu.step()
    assert cpu.a == 0xFF
    cpu.step()
    assert cpu.carry == 1
    cpu.step()
    assert cpu.carry == 0


def test_direct_memory_and_io():
    cpu, bus = cpu_with(
        0x3A,
        0x00,
        0x20,
        0x32,
        0x01,
        0x20,
        0x2A,
        0x02,
        0x20,
        0x22,
        0x04,
        0x20,
        0xDB,
        0x80,
        0xD3,
        0x81,
    )
    bus.program[0x2000] = 0xA5
    bus.program[0x2002] = 0x78
    bus.program[0x2003] = 0x56
    bus.ports[0x80] = 0x5A
    cpu.step()
    assert cpu.a == 0xA5
    cpu.step()
    assert bus.program[0x2001] == 0xA5
    cpu.step()
    assert (cpu.h, cpu.l) == (0x56, 0x78)
    cpu.step()
    assert bus.program[0x2004:0x2006] == bytes((0x78, 0x56))
    cpu.step()
    assert cpu.a == 0x5A
    cpu.step()
    assert bus.ports[0x81] == 0x5A


def test_stack_exchange_and_control_register_transfers():
    cpu, bus = cpu_with(0xF9, 0xE3, 0xEB, 0xE9)
    cpu.h, cpu.l = 0x20, 0x00
    cpu.sp = 0x3000
    bus.program[0x2000:0x2002] = bytes((0x34, 0x12))
    cpu.step()
    assert cpu.sp == 0x2000
    cpu.step()
    assert (cpu.h, cpu.l) == (0x12, 0x34) and bus.program[0x2000:0x2002] == bytes((0x00, 0x20))
    cpu.step()
    assert (cpu.d, cpu.e, cpu.h, cpu.l) == (0x12, 0x34, 0x00, 0x00)
    cpu.step()
    assert cpu.pc == 0x0000


def test_push_pop_and_psw():
    cpu, bus = cpu_with(0xC5, 0xC1, 0xF5, 0xF1)
    cpu.b, cpu.c = 0x12, 0x34
    cpu.sp = 0x1000
    cpu.step()
    assert cpu.sp == 0x0FFE and bus.program[0x0FFE:0x1000] == bytes((0x34, 0x12))
    cpu.b = cpu.c = 0
    cpu.step()
    assert (cpu.b, cpu.c) == (0x12, 0x34) and cpu.sp == 0x1000
    cpu.a = 0xA5
    cpu.sign = 1
    cpu.zero = 1
    cpu.auxiliary_carry = 1
    cpu.parity = 0
    cpu.carry = 1
    cpu.step()
    cpu.a = 0
    cpu.sign = cpu.zero = cpu.auxiliary_carry = cpu.parity = cpu.carry = 0
    cpu.step()
    assert (cpu.a, cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (
        0xA5,
        1,
        1,
        1,
        0,
        1,
    )


def test_branch_call_return_and_rst():
    cpu, bus = cpu_with(0xC3, 0x08, 0x00, 0x00, 0xCD, 0x09, 0x00, 0x00, 0x76, 0xC9)
    cpu.sp = 0x1000
    cpu.step()
    assert cpu.pc == 8
    cpu.step()
    assert cpu.halted and cpu.pc == 9
    cpu.halted = False
    cpu.pc = 4
    cpu.step()
    assert cpu.pc == 9 and cpu.sp == 0x0FFE
    cpu.step()
    assert cpu.pc == 7 and cpu.sp == 0x1000
    cpu.pc = 10
    cpu.bus.program[10] = 0xC7
    cpu.step()
    assert cpu.pc == 0


def test_conditional_branches():
    cpu, _ = cpu_with(0xC2, 0x08, 0x00, 0xCA, 0x08, 0x00, 0xC3, 0x00, 0x00)
    cpu.zero = 0
    cpu.step()
    assert cpu.pc == 8
    cpu.pc = 3
    cpu.zero = 1
    cpu.step()
    assert cpu.pc == 8


def test_interrupt_controls_and_halt():
    cpu, _ = cpu_with(0xF3, 0xFB, 0x76)
    cpu.step()
    assert not cpu.interrupt_enabled
    cpu.step()
    assert not cpu.interrupt_enabled and cpu.interrupt_enable_pending
    cpu.step()
    assert cpu.halted and cpu.interrupt_enabled and not cpu.interrupt_enable_pending
    cpu.request_interrupt(0xCF)
    assert cpu.halted and cpu.interrupt_pending and cpu.interrupt_opcode == 0xCF
    cpu.clear_interrupt()
    assert not cpu.interrupt_pending and cpu.interrupt_opcode is None


def test_interrupt_is_held_while_disabled_and_accepted_as_rst():
    cpu, bus = cpu_with(0x00, 0x00, 0x00)
    cpu.sp = 0x1000
    cpu.pc = 0x0001
    cpu.interrupt_enabled = False
    cpu.halted = True
    cpu.request_interrupt(0xCF)
    cpu.step()
    assert cpu.halted and cpu.interrupt_pending and cpu.pc == 0x0001

    cpu.interrupt_enabled = True
    cpu.step()
    assert not cpu.halted and not cpu.interrupt_pending
    assert cpu.pc == 0x0008 and cpu.sp == 0x0FFE
    assert bus.program[0x0FFE:0x1000] == bytes((0x01, 0x00))
    assert not cpu.interrupt_enabled


def test_interrupt_call_uses_current_pc_as_return_address():
    cpu, bus = cpu_with()
    bus.program[0x0042:0x0044] = bytes((0x34, 0x12))
    cpu.sp = 0x2000
    cpu.pc = 0x0042
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCD)
    cpu.step()
    assert cpu.pc == 0x1234 and cpu.sp == 0x1FFE
    assert bus.program[0x1FFE:0x2000] == bytes((0x44, 0x00))
    assert not cpu.interrupt_enabled


def test_state_round_trip():
    cpu, _ = cpu_with()
    cpu.pc, cpu.sp = 0x1234, 0xABCD
    cpu.registers8[:] = [1, 2, 3, 4, 5, 6, 7]
    cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry = 1, 0, 1, 0, 1
    cpu.halted, cpu.interrupt_enabled, cpu.interrupt_enable_pending = True, True, True
    state = cpu.save_state()
    other, _ = cpu_with()
    other.load_state(state)
    assert other.save_state() == state


def test_bus_state_and_transactions():
    bus = MCS80Bus()
    seen = []
    bus.subscribe_transactions(seen.append)
    bus.program[0x1234] = 0xA5
    bus.ports[0x80] = 0x5A
    assert bus.read_program(0x1234) == 0xA5
    assert bus.read_port(0x80) == 0x5A
    bus.write_program(0x1235, 0x44)
    bus.write_port(0x81, 0x33)
    assert [x.operation for x in seen] == ["read", "read", "write", "write"]
    state = bus.save_state()
    other = MCS80Bus()
    other.load_state(state)
    assert other.program[0x1234] == 0xA5 and other.ports[0x80] == 0x5A


def test_negative_tick_rejected():
    cpu, _ = cpu_with()
    with pytest.raises(ValueError):
        cpu.tick(-1)


def test_pair_indirect_load_store_and_undocumented_nops():
    cpu, bus = cpu_with(
        0x02,
        0x0A,
        0x12,
        0x1A,
        0x08,
        0x10,
        0x18,
        0x20,
        0x28,
        0x30,
        0x38,
    )
    cpu.b, cpu.c = 0x12, 0x34
    cpu.d, cpu.e = 0x56, 0x78
    cpu.a = 0xA5
    cpu.step()
    assert bus.program[0x1234] == 0xA5
    bus.program[0x1234] = 0x5A
    cpu.step()
    assert cpu.a == 0x5A
    cpu.step()
    assert bus.program[0x5678] == 0x5A
    bus.program[0x5678] = 0xC3
    cpu.step()
    assert cpu.a == 0xC3
    start = cpu.pc
    for _ in range(7):
        cpu.step()
    assert cpu.pc == start + 7


def test_every_8080_opcode_dispatches_without_decode_failure():
    for opcode in range(0x100):
        cpu, bus = cpu_with(opcode, 0x00, 0x00)
        cpu.sp = 0x4000
        cpu.h, cpu.l = 0x20, 0x00
        cpu.step()


@pytest.mark.parametrize(
    "opcode,reg",
    [(0x40 | (d << 3) | s, (d, s)) for d in range(8) for s in range(8) if d != 6 or s != 6],
)
def test_all_mov_encodings(opcode, reg):
    cpu, bus = cpu_with(opcode)
    cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l, cpu.a = 0x11, 0x22, 0x33, 0x44, 0x12, 0x34, 0xAA
    bus.program[0x1234] = 0x55
    cpu.h, cpu.l = 0x12, 0x34
    d, src = reg
    source_value = 0x55 if src == 6 else cpu.registers8[cpu._register_index(src)]
    cpu.step()
    if d == 6:
        assert bus.program[0x1234] == source_value
    else:
        assert cpu.registers8[cpu._register_index(d)] == source_value
    assert cpu.pc == 1


@pytest.mark.parametrize("opcode", [0x04, 0x0C, 0x14, 0x1C, 0x24, 0x2C, 0x34, 0x3C])
def test_all_inr_encodings_preserve_carry(opcode):
    cpu, bus = cpu_with(opcode)
    code = (opcode >> 3) & 7
    cpu.b = cpu.c = cpu.d = cpu.e = cpu.h = cpu.l = cpu.a = 0x0F
    cpu.carry = 1
    cpu.h, cpu.l = 0x00, 0x0F
    bus.program[0x000F] = 0x0F
    if code == 4:
        cpu.h = 0x0F
    elif code == 5:
        cpu.l = 0x0F
    elif code == 6:
        cpu.h, cpu.l = 0x00, 0x0F
    cpu.step()
    if code == 6:
        assert bus.program[0x000F] == 0x10
    else:
        assert cpu.registers8[cpu._register_index(code)] == 0x10
    assert cpu.auxiliary_carry == 1 and cpu.carry == 1


@pytest.mark.parametrize("opcode", [0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D])
def test_all_dcr_encodings_preserve_carry(opcode):
    cpu, bus = cpu_with(opcode)
    cpu.b, cpu.c, cpu.d, cpu.e, cpu.h, cpu.l, cpu.a = [0x10] * 7
    cpu.carry = 1
    bus.program[0x1010] = 0x10
    cpu.h, cpu.l = 0x10, 0x10
    cpu.step()
    if ((opcode >> 3) & 7) == 6:
        assert bus.program[0x1010] == 0x0F
    else:
        assert cpu.registers8[cpu._register_index((opcode >> 3) & 7)] == 0x0F
    # 0x10 - 1 borrows out of bit 3, so the DCR auxiliary carry is clear.
    assert cpu.auxiliary_carry == 0 and cpu.carry == 1


@pytest.mark.parametrize("operation", range(8))
def test_all_register_alu_operations(operation):
    opcode = 0x80 | (operation << 3) | 2
    cpu, _ = cpu_with(opcode)
    cpu.a = 0x5A
    cpu.b = cpu.c = cpu.d = cpu.e = cpu.h = cpu.l = 0x27
    cpu.a = 0x5A
    cpu.carry = 1
    cpu.step()
    expected = {
        0: 0x81,
        1: 0x82,
        2: 0x33,
        3: 0x32,
        4: 0x02,
        5: 0x7D,
        6: 0x7F,
        7: 0x33,
    }[operation]
    assert cpu.a == (0x5A if operation == 7 else expected)


@pytest.mark.parametrize("operation", range(8))
def test_all_immediate_alu_operations(operation):
    opcode = 0xC6 | (operation << 3)
    cpu, _ = cpu_with(opcode, 0x27)
    cpu.a = 0x5A
    cpu.carry = 1
    cpu.step()
    expected = {
        0: 0x81,
        1: 0x82,
        2: 0x33,
        3: 0x32,
        4: 0x02,
        5: 0x7D,
        6: 0x7F,
        7: 0x33,
    }[operation]
    assert cpu.a == (0x5A if operation == 7 else expected)


@pytest.mark.parametrize("opcode", [0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA])
def test_all_conditional_jumps(opcode):
    condition = (opcode >> 3) & 7
    cpu, _ = cpu_with(opcode, 0x34, 0x12)
    # Make the condition true.
    cpu.zero = condition == 1
    cpu.carry = condition == 3
    cpu.parity = condition == 5
    cpu.sign = condition == 7
    cpu.step()
    assert cpu.pc == 0x1234

    cpu, _ = cpu_with(opcode, 0x34, 0x12)
    # Make the condition false.
    cpu.zero = condition == 0
    cpu.carry = condition == 2
    cpu.parity = condition == 4
    cpu.sign = condition == 6
    cpu.step()
    assert cpu.pc == 3


@pytest.mark.parametrize("opcode", [0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC])
def test_all_conditional_calls_take_and_skip(opcode):
    cpu, bus = cpu_with(opcode, 0x34, 0x12)
    cpu.sp = 0x2000
    # Force each condition true, then false on a fresh CPU.
    condition = (opcode >> 3) & 7
    if condition == 1:
        cpu.zero = 1
    elif condition == 3:
        cpu.carry = 1
    elif condition == 5:
        cpu.parity = 1
    elif condition == 7:
        cpu.sign = 1
    cpu.step()
    assert cpu.pc == 0x1234 and cpu.sp == 0x1FFE
    assert bus.program[0x1FFE:0x2000] == bytes((0x03, 0x00))


@pytest.mark.parametrize("opcode", [0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8])
def test_all_conditional_returns_take_and_skip(opcode):
    cpu, bus = cpu_with(opcode)
    cpu.sp = 0x2000
    bus.program[0x2000:0x2002] = bytes((0x34, 0x12))
    condition = (opcode >> 3) & 7
    if condition == 1:
        cpu.zero = 1
    elif condition == 3:
        cpu.carry = 1
    elif condition == 5:
        cpu.parity = 1
    elif condition == 7:
        cpu.sign = 1
    cpu.step()
    assert cpu.pc == 0x1234 and cpu.sp == 0x2002


@pytest.mark.parametrize("opcode,code", [(0xC7 | (n << 3), n) for n in range(8)])
def test_all_rst_vectors(opcode, code):
    cpu, bus = cpu_with()
    cpu.pc = 0x3456
    bus.program[0x3456] = opcode
    cpu.sp = 0x2000
    cpu.step()
    assert cpu.pc == code * 8
    assert cpu.sp == 0x1FFE
    assert bus.program[0x1FFE:0x2000] == bytes((0x57, 0x34))


def test_nested_calls_and_returns_preserve_stack_order():
    # 0000: CALL 0006; HLT
    # 0006: CALL 000A; RET
    # 000A: RET
    cpu, bus = cpu_with(0xCD, 0x06, 0x00, 0x76, 0x00, 0x00, 0xCD, 0x0A, 0x00, 0xC9, 0xC9)
    cpu.sp = 0x3000
    cpu.step()
    assert cpu.pc == 6 and cpu.sp == 0x2FFE
    cpu.step()
    assert cpu.pc == 10 and cpu.sp == 0x2FFC
    assert bus.program[0x2FFC:0x3000] == bytes((0x09, 0x00, 0x03, 0x00))
    cpu.step()
    assert cpu.pc == 9 and cpu.sp == 0x2FFE
    cpu.step()
    assert cpu.pc == 3 and cpu.sp == 0x3000


def test_ei_delay_is_preserved_across_state_round_trip():
    cpu, _ = cpu_with(0xFB, 0x00, 0x00)
    cpu.step()
    assert cpu.interrupt_enable_pending and not cpu.interrupt_enabled
    state = cpu.save_state()
    other, _ = cpu_with()
    other.load_state(state)
    other.step()
    assert other.interrupt_enabled and not other.interrupt_enable_pending


def test_di_cancels_ei_delay():
    cpu, _ = cpu_with(0xFB, 0xF3, 0x00)
    cpu.step()
    cpu.step()
    assert not cpu.interrupt_enabled and not cpu.interrupt_enable_pending
    cpu.step()
    assert not cpu.interrupt_enabled


def _reference_szp(value):
    value &= 0xFF
    return (value >> 7) & 1, int(value == 0), int(value.bit_count() % 2 == 0)


def test_add_and_sub_flag_model_exhaustive():
    for a in range(256):
        for value in range(256):
            cpu, _ = cpu_with(0x80)  # ADD B
            cpu.a, cpu.b, cpu.carry = a, value, 0
            cpu.step()
            total = a + value
            assert cpu.a == (total & 0xFF)
            assert cpu.carry == int(total > 0xFF)
            assert cpu.auxiliary_carry == int((a & 0x0F) + (value & 0x0F) > 0x0F)
            assert (cpu.sign, cpu.zero, cpu.parity) == _reference_szp(total)

            cpu, _ = cpu_with(0x90)  # SUB B
            cpu.a, cpu.b, cpu.carry = a, value, 0
            cpu.step()
            result = (a - value) & 0xFF
            assert cpu.a == result
            assert cpu.carry == int(a < value)
            # Subtraction adds the complement: AC is set when there is no borrow from bit 3.
            assert cpu.auxiliary_carry == int((a & 0x0F) >= (value & 0x0F))
            assert (cpu.sign, cpu.zero, cpu.parity) == _reference_szp(result)


def test_inr_and_dcr_flag_model_exhaustive():
    for value in range(256):
        cpu, _ = cpu_with(0x04)  # INR B
        cpu.b, cpu.carry = value, 1
        cpu.step()
        result = (value + 1) & 0xFF
        assert cpu.b == result and cpu.carry == 1
        assert cpu.auxiliary_carry == int((value & 0x0F) == 0x0F)
        assert (cpu.sign, cpu.zero, cpu.parity) == _reference_szp(result)

        cpu, _ = cpu_with(0x05)  # DCR B
        cpu.b, cpu.carry = value, 1
        cpu.step()
        result = (value - 1) & 0xFF
        assert cpu.b == result and cpu.carry == 1
        assert cpu.auxiliary_carry == int((value & 0x0F) != 0)
        assert (cpu.sign, cpu.zero, cpu.parity) == _reference_szp(result)


def test_mcs80_bus_wraps_program_and_port_addresses():
    bus = MCS80Bus()
    bus.write_program(0x10000, 0xA5)
    bus.write_port(0x100, 0x5A)
    assert bus.read_program(0) == 0xA5
    assert bus.read_port(0) == 0x5A


def test_mcs80_bus_requires_memory_and_io_as_a_pair():
    with pytest.raises(ValueError):
        MCS80Bus(memory=object())
    with pytest.raises(ValueError):
        MCS80Bus(io=object())


def test_8080_timing_metadata_covers_all_opcodes():
    from emulator.cpu.intel8080 import Intel8080MachineCycle, Intel8080State, instruction_timing

    assert Intel8080State.T1.value == "T1"
    assert Intel8080MachineCycle.FETCH.value == "FETCH"
    for opcode in range(256):
        info = instruction_timing(opcode)
        assert info.opcode == opcode
        assert info.cycles >= 1
        assert info.states >= 4
        assert info.cycles == len(info.machine_cycles)
        assert info.machine_cycles[0] == Intel8080MachineCycle.FETCH


def test_8080_timing_metadata_for_key_instruction_classes():
    from emulator.cpu.intel8080 import Intel8080MachineCycle, instruction_timing

    assert instruction_timing(0x00).states == 4
    assert instruction_timing(0x3E).states == 7
    assert instruction_timing(0x36).states == 10
    assert instruction_timing(0x3A).states == 13
    assert instruction_timing(0x22).states == 16
    assert instruction_timing(0xCD).states == 17
    assert instruction_timing(0xE3).states == 18
    assert instruction_timing(0xDB).states == 10
    assert instruction_timing(0x76).states == 7
    assert instruction_timing(0xC4, taken=False).states == 11
    assert instruction_timing(0xC4, taken=True).states == 17
    assert instruction_timing(0xC0, taken=False).states == 5
    assert instruction_timing(0xC0, taken=True).states == 11
    assert instruction_timing(0xCD).machine_cycles[-1] == Intel8080MachineCycle.STACK_WRITE

@pytest.mark.parametrize("opcode", [0xCB])
def test_undocumented_jmp_aliases_execute_full_immediate_target(opcode):
    cpu, _ = cpu_with(opcode, 0x34, 0x12)
    cpu.step()
    assert cpu.pc == 0x1234


def test_undocumented_ret_alias_pops_return_address():
    cpu, bus = cpu_with(0xD9)
    cpu.sp = 0x2000
    bus.program[0x2000:0x2002] = bytes([0x78, 0x56])
    cpu.step()
    assert cpu.pc == 0x5678
    assert cpu.sp == 0x2002


@pytest.mark.parametrize("opcode", [0xDD, 0xED, 0xFD])
def test_undocumented_call_aliases_push_return_address(opcode):
    cpu, bus = cpu_with(opcode, 0x34, 0x12)
    cpu.sp = 0x2000
    cpu.step()
    assert cpu.pc == 0x1234
    assert cpu.sp == 0x1FFE
    assert bus.program[0x1FFE:0x2000] == bytes([0x03, 0x00])


def test_remaining_undocumented_8080_opcodes_are_one_byte_nops():
    cpu, _ = cpu_with(0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38)
    for expected_pc in range(1, 8):
        cpu.step()
        assert cpu.pc == expected_pc


@pytest.mark.parametrize(
    ("opcode", "expected_states"),
    [(0xCB, 10), (0xD9, 10), (0xDD, 17), (0xED, 17), (0xFD, 17)],
)
def test_undocumented_control_flow_alias_timing_metadata(opcode, expected_states):
    from emulator.cpu.intel8080.timing import instruction_timing

    assert instruction_timing(opcode).states == expected_states


def test_dcr_sets_auxiliary_carry_when_there_is_no_borrow_from_bit_3():
    # Regression for the Supersoft CPUTEST failure: DCR B (05h) with B=01h gives
    # F=56h (Z, AC, P and the fixed bit) on a real 8080.
    cpu, _ = cpu_with(0x05)
    cpu.b = 0x01
    cpu.step()
    assert cpu.b == 0x00
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (0, 1, 1, 1, 0)


@pytest.mark.parametrize(
    ("opcode", "a", "operand", "borrow_in", "expected_ac"),
    [
        (0x90, 0x05, 0x02, 0, 1),  # SUB B: no borrow out of bit 3
        (0x90, 0x02, 0x05, 0, 0),  # SUB B: borrow out of bit 3
        (0x90, 0x03, 0x03, 0, 1),  # equal nibbles do not borrow
        (0x98, 0x05, 0x04, 1, 1),  # SBB B: 5 - 4 - 1 does not borrow
        (0x98, 0x05, 0x05, 1, 0),  # SBB B: 5 - 5 - 1 borrows
        (0xB8, 0x05, 0x02, 0, 1),  # CMP B
        (0xB8, 0x02, 0x05, 0, 0),  # CMP B
    ],
)
def test_subtract_and_compare_auxiliary_carry_is_set_without_borrow_from_bit_3(
    opcode, a, operand, borrow_in, expected_ac
):
    # Regression for the Supersoft CPUTEST failure: on a real 8080 `SUB B` leaves AC set
    # when the low nibbles do not borrow.
    cpu, _ = cpu_with(opcode)
    cpu.a, cpu.b, cpu.carry = a, operand, borrow_in
    cpu.step()
    assert cpu.auxiliary_carry == expected_ac


@pytest.mark.parametrize(
    ("accumulator", "operand", "expected_ac"),
    [
        (0x00, 0x00, 0),  # CPUTEST case: ANA A with A=00h leaves AC clear
        (0xF0, 0xF0, 0),  # bit 3 clear in both operands
        (0x08, 0x00, 1),  # bit 3 set in the accumulator
        (0x00, 0x08, 1),  # bit 3 set in the operand
        (0xFF, 0xFF, 1),
    ],
)
def test_ana_and_ani_auxiliary_carry_is_or_of_operand_bit_3_on_the_8080(
    accumulator, operand, expected_ac
):
    cpu, _ = cpu_with(0xA0)  # ANA B
    cpu.a, cpu.b = accumulator, operand
    cpu.step()
    assert cpu.auxiliary_carry == expected_ac and cpu.carry == 0

    cpu, _ = cpu_with(0xE6, operand)  # ANI d8
    cpu.a = accumulator
    cpu.step()
    assert cpu.auxiliary_carry == expected_ac and cpu.carry == 0


@pytest.mark.parametrize(
    ("accumulator", "carry", "aux", "expected_a", "expected_carry", "expected_aux"),
    [
        (0x0A, 0, 0, 0x10, 0, 1),  # 5 + 5 in BCD: 0Ah adjusts to 10h
        (0x2C, 0, 0, 0x32, 0, 1),  # 29 + 03: only the low digit needs +6
        (0x7F, 0, 0, 0x85, 0, 1),
        (0x9A, 0, 0, 0x00, 1, 1),  # both digits adjust
        (0x99, 0, 0, 0x99, 0, 0),  # already valid BCD
        (0x15, 0, 1, 0x1B, 0, 0),  # AC adds 6 to the low digit even though it is below 10
        (0x15, 1, 0, 0x75, 1, 0),  # CY adds 60h to the high digit
        (0xA0, 0, 0, 0x00, 1, 0),
    ],
)
def test_daa_adjusts_the_low_and_high_digits_independently(
    accumulator, carry, aux, expected_a, expected_carry, expected_aux
):
    cpu, _ = cpu_with(0x27)
    cpu.a, cpu.carry, cpu.auxiliary_carry = accumulator, carry, aux
    cpu.step()
    assert (cpu.a, cpu.carry, cpu.auxiliary_carry) == (expected_a, expected_carry, expected_aux)


def test_daa_completes_two_digit_bcd_addition():
    for left, right in ((0x05, 0x05), (0x29, 0x03), (0x48, 0x39), (0x99, 0x01)):
        cpu, _ = cpu_with(0x80, 0x27)  # ADD B ; DAA
        cpu.a, cpu.b = left, right
        cpu.step()
        cpu.step()
        decimal = int(f"{left:x}") + int(f"{right:x}")
        assert (cpu.a, cpu.carry) == (int(str(decimal % 100), 16), int(decimal >= 100))
