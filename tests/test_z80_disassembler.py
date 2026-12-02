# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the Z80 instruction table and disassembler.

The table is cross-checked against the Z80 core: instruction lengths against the
bytes the core fetches for every encodable form, the set of ``ED`` opcodes and
``DD``/``FD`` forms the core implements, and the register, ALU, rotate, condition
and indexed encodings by executing them.
"""

import pytest
from test_z80 import Bus

from emulator.assembler import Assembler
from emulator.cpu.zilogz80 import Z80
from emulator.cpu.zilogz80.instructions import INSTRUCTIONS, PREFIXES
from emulator.debug import Z80Disassembler

PC = 0x0100
REGISTER_ATTRIBUTES = {"B": "b", "C": "c", "D": "d", "E": "e", "H": "h", "L": "l", "A": "a"}
IGNORED = {"pc", "r", "timing_tstates", "timing_mcycles", "int_delay", "ei_delay", "nmi_delay"}
IGNORED |= {"q", "wz", "wz_valid"}


def _cpu(code, ports=None, **registers):
    memory = bytearray(0x10000)
    memory[PC : PC + len(code)] = bytes(code)
    bus = Bus(bytes(memory), ports=ports)
    cpu = Z80(bus)
    cpu.pc, cpu.sp, cpu.ix, cpu.iy = PC, 0xF000, 0x9000, 0xA000
    cpu.h, cpu.l, cpu.b, cpu.c = 0x80, 0x10, 0x81, 0x20
    cpu.d, cpu.e, cpu.a, cpu.f = 0x82, 0x30, 0x5A, 0
    for name, value in registers.items():
        setattr(cpu, name, value)
    return cpu, bus


def _state(cpu, ignored=IGNORED):
    return {k: v for k, v in cpu.save_state().items() if k not in ignored}


def _decode(*code, address=0, symbols=None):
    memory = bytearray(0x10000)
    memory[address : address + len(code)] = bytes(code)
    return Z80Disassembler(memory).decode(address, symbols)


def _code(key, instruction, tail=(0x05, 0x50, 0x00)):
    prefix, opcode = key
    if len(prefix) == 2:
        return [*prefix, 0x05, opcode]
    return [*prefix, opcode, *tail]


def _opcode(text, prefix=()):
    """The opcode of an instruction form; documented forms win over undocumented aliases."""
    matches = sorted(
        (i.undocumented, i.opcode)
        for i in INSTRUCTIONS.values()
        if i.prefix == prefix and i.text == text
    )
    assert matches, text
    return matches[0][1]


def test_table_shape():
    by_prefix = {}
    for (prefix, _), instruction in INSTRUCTIONS.items():
        by_prefix.setdefault(prefix, []).append(instruction)
    assert {p: len(v) for p, v in by_prefix.items()} == {
        (): 252,
        (0xCB,): 256,
        (0xED,): 78,
        (0xDD,): 85,
        (0xFD,): 85,
        (0xDD, 0xCB): 256,
        (0xFD, 0xCB): 256,
    }
    assert sorted(set(range(256)) - {op for (p, op) in INSTRUCTIONS if p == ()}) == sorted(PREFIXES)


def test_instruction_lengths_match_the_bytes_the_core_fetches():
    mismatches = []
    for key, instruction in INSTRUCTIONS.items():
        cpu, _ = _cpu(_code(key, instruction))
        events = cpu.step_timed()
        fetched = {
            e.address
            for e in events
            if e.kind in ("opcode_fetch", "memory_read") and PC <= e.address < PC + 6
        }
        length = max(fetched) - PC + 1
        if length != instruction.length:
            mismatches.append((instruction.text, instruction.length, length))
    assert not mismatches, mismatches[:10]


def test_listed_ed_opcodes_are_implemented_and_the_rest_are_no_ops():
    listed = {op for (prefix, op) in INSTRUCTIONS if prefix == (0xED,)}
    for opcode in range(256):
        active = False
        for init in ({}, {"a": 0x10, "f": 0xFF}, {"i": 0x33, "a": 0x81}, {"im": 1}, {"im": 2}):
            cpu, bus = _cpu([0xED, opcode, 0x00, 0x50, 0x00], **init)
            reference, ref_bus = _cpu([0xED, 0x00, 0x00, 0x50, 0x00], **init)
            cpu.step()
            reference.step()
            effects = (bus.writes, bus.port_writes, bus.port_reads)
            # LD R,A only changes R, and both two-byte forms advance R equally
            keep_r = IGNORED - {"r"}
            if _state(cpu, keep_r) != _state(reference, keep_r) or effects != (
                ref_bus.writes,
                ref_bus.port_writes,
                ref_bus.port_reads,
            ):
                active = True
        if opcode in listed:
            assert active, f"ED {opcode:02X} is listed but the core does nothing"
        else:
            assert not active, f"ED {opcode:02X} is not listed but the core acts on it"


def test_a_prefix_without_an_indexed_form_is_ignored_by_the_core():
    listed = {op for (prefix, op) in INSTRUCTIONS if prefix == (0xDD,)}
    for opcode in range(256):
        if opcode in PREFIXES or opcode in listed:
            continue
        if INSTRUCTIONS[((), opcode)].mnemonic in ("CALL", "RST"):
            continue  # the pushed return address differs by the prefix byte
        for prefix in (0xDD, 0xFD):
            plain, plain_bus = _cpu([opcode, 0x05, 0x50, 0x00])
            prefixed, prefixed_bus = _cpu([prefix, opcode, 0x05, 0x50, 0x00])
            plain.step()
            prefixed.step()
            assert _state(plain) == _state(prefixed), (prefix, opcode)
            assert plain_bus.writes == prefixed_bus.writes


@pytest.mark.parametrize(
    "code,expected",
    [
        ((0x00,), "NOP"),
        ((0x01, 0x34, 0x12), "LD BC,1234H"),
        ((0x08,), "EX AF,AF'"),
        ((0x10, 0xFE), "DJNZ 0H" if False else "DJNZ 0000H"),
        ((0x20, 0x05), "JR NZ,0007H"),
        ((0x3A, 0x34, 0x12), "LD A,(1234H)"),
        ((0x22, 0x00, 0x80), "LD (8000H),HL"),
        ((0x36, 0x42), "LD (HL),42H"),
        ((0x76,), "HALT"),
        ((0x86,), "ADD A,(HL)"),
        ((0x91,), "SUB C"),
        ((0xC3, 0x00, 0x20), "JP 2000H"),
        ((0xE9,), "JP (HL)"),
        ((0xFF,), "RST 38H"),
        ((0xC7,), "RST 00H"),
        ((0xD3, 0xFE), "OUT (0FEH),A"),
        ((0xE3,), "EX (SP),HL"),
        ((0xF1,), "POP AF"),
        ((0xCB, 0x00), "RLC B"),
        ((0xCB, 0x36), "SLL (HL)"),
        ((0xCB, 0x7F), "BIT 7,A"),
        ((0xCB, 0xC6), "SET 0,(HL)"),
        ((0xED, 0x4A), "ADC HL,BC"),
        ((0xED, 0x73, 0x00, 0x80), "LD (8000H),SP"),
        ((0xED, 0x44), "NEG"),
        ((0xED, 0x56), "IM 1"),
        ((0xED, 0xB0), "LDIR"),
        ((0xED, 0x70), "IN F,(C)"),
        ((0xED, 0x71), "OUT (C),0"),
        ((0xDD, 0x21, 0x34, 0x12), "LD IX,1234H"),
        ((0xDD, 0x7E, 0x05), "LD A,(IX+5)"),
        ((0xFD, 0x7E, 0xFB), "LD A,(IY-5)"),
        ((0xDD, 0x36, 0x0A, 0x42), "LD (IX+0AH),42H"),
        ((0xDD, 0x26, 0x07), "LD IXH,07H"),
        ((0xFD, 0x85), "ADD A,IYL"),
        ((0xDD, 0xE9), "JP (IX)"),
        ((0xDD, 0xCB, 0x02, 0x06), "RLC (IX+2)"),
        ((0xDD, 0xCB, 0x02, 0x00), "RLC (IX+2),B"),
        ((0xFD, 0xCB, 0xFE, 0x46), "BIT 0,(IY-2)"),
        ((0xDD, 0xCB, 0x00, 0xC6), "SET 0,(IX+0)"),
    ],
)
def test_operand_formatting(code, expected):
    insn = _decode(*code)
    assert insn.text == expected
    assert insn.bytes_ == bytes(code)


def test_undefined_ed_opcodes_and_ineffective_prefixes_are_data():
    assert _decode(0xED, 0x00).text == "DB 0EDH,00H"
    assert _decode(0xED, 0xA4).length == 2
    ignored = _decode(0xDD, 0x00)
    assert (ignored.text, ignored.length) == ("DB 0DDH", 1)
    assert _decode(0xFD, 0xFD, 0x21, 0x00, 0x00).text == "DB 0FDH"


def test_symbols_replace_jump_call_direct_address_and_relative_targets():
    symbols = {0x1234: "TARGET", 0x0010: "NEAR"}
    assert _decode(0xC3, 0x34, 0x12, symbols=symbols).text == "JP TARGET"
    assert _decode(0xCD, 0x34, 0x12, symbols=symbols).text == "CALL TARGET"
    assert _decode(0xDA, 0x34, 0x12, symbols=symbols).text == "JP C,TARGET"
    assert _decode(0x3A, 0x34, 0x12, symbols=symbols).text == "LD A,(TARGET)"
    assert _decode(0xED, 0x43, 0x34, 0x12, symbols=symbols).text == "LD (TARGET),BC"
    assert _decode(0x18, 0x0E, symbols=symbols).text == "JR NEAR"
    # an immediate is a constant, not an address
    assert _decode(0x21, 0x34, 0x12, symbols=symbols).text == "LD HL,1234H"


def test_relative_jumps_wrap_the_address_space():
    memory = bytearray(0x10000)
    memory[0xFFFE:0x10000] = bytes([0x18, 0x02])
    assert Z80Disassembler(memory).decode(0xFFFE).text == "JR 0002H"


def test_window_covers_before_and_after_and_wraps_the_address_space():
    memory = bytearray(0x10000)
    memory[0xFFFE:0x10000] = bytes([0x3C, 0x3D])
    memory[0:2] = bytes([0x04, 0x05])
    rows = Z80Disassembler(memory).window(0, before=2, after=2)
    assert [r.address for r in rows] == [0xFFFE, 0xFFFF, 0, 1, 2]
    assert [r.text for r in rows][:4] == ["INC A", "DEC A", "INC B", "DEC B"]


def test_ld_register_fields_agree_with_the_core():
    values = {"b": 1, "c": 2, "d": 3, "e": 4, "h": 0x80, "l": 0x10, "a": 7}
    for dst, dst_attr in REGISTER_ATTRIBUTES.items():
        for src, src_attr in REGISTER_ATTRIBUTES.items():
            cpu, _ = _cpu([_opcode(f"LD {dst},{src}")], **values)
            cpu.step()
            assert getattr(cpu, dst_attr) == values[src_attr], (dst, src)
    for name, attr in REGISTER_ATTRIBUTES.items():
        cpu, _ = _cpu([_opcode(f"LD {name},n"), 0x5A])
        cpu.step()
        assert getattr(cpu, attr) == 0x5A
        for mnemonic, expected in (("INC", 0x5B), ("DEC", 0x59)):
            cpu, _ = _cpu([_opcode(f"{mnemonic} {name}")], **{attr: 0x5A})
            cpu.step()
            assert getattr(cpu, attr) == expected, (mnemonic, name)


def test_accumulator_operations_agree_with_the_core():
    expected = {
        "ADD A,B": 0x13,
        "ADC A,B": 0x14,
        "SUB B": 0x0D,
        "SBC A,B": 0x0C,
        "AND B": 0x00,
        "XOR B": 0x13,
        "OR B": 0x13,
        "CP B": 0x10,
    }
    for text, result in expected.items():
        cpu, _ = _cpu([_opcode(text)], a=0x10, b=0x03, f=0x01)
        cpu.step()
        assert cpu.a == result, text


def test_rotate_and_shift_fields_agree_with_the_core():
    expected = {  # operation -> result for 0x81 with carry clear
        "RLC": 0x03,
        "RRC": 0xC0,
        "RL": 0x02,
        "RR": 0x40,
        "SLA": 0x02,
        "SRA": 0xC0,
        "SLL": 0x03,
        "SRL": 0x40,
    }
    for operation, result in expected.items():
        for name, attr in REGISTER_ATTRIBUTES.items():
            cpu, _ = _cpu([0xCB, _opcode(f"{operation} {name}", (0xCB,))], **{attr: 0x81})
            cpu.step()
            assert getattr(cpu, attr) == result, (operation, name)


def test_bit_res_and_set_fields_agree_with_the_core():
    for bit in range(8):
        for name, attr in REGISTER_ATTRIBUTES.items():
            cpu, _ = _cpu([0xCB, _opcode(f"RES #{bit},{name}", (0xCB,))], **{attr: 0xFF})
            cpu.step()
            assert getattr(cpu, attr) == 0xFF ^ (1 << bit), ("RES", bit, name)
            cpu, _ = _cpu([0xCB, _opcode(f"SET #{bit},{name}", (0xCB,))], **{attr: 0x00})
            cpu.step()
            assert getattr(cpu, attr) == 1 << bit, ("SET", bit, name)
            cpu, _ = _cpu([0xCB, _opcode(f"BIT #{bit},{name}", (0xCB,))], **{attr: 1 << bit})
            cpu.step()
            assert not cpu.f & 0x40, ("BIT set", bit, name)  # Z clear: the bit is 1


def test_condition_codes_agree_with_the_core():
    conditions = {  # condition -> (flag mask, value of the flag that makes it true)
        "NZ": (0x40, 0),
        "Z": (0x40, 0x40),
        "NC": (0x01, 0),
        "C": (0x01, 0x01),
        "PO": (0x04, 0),
        "PE": (0x04, 0x04),
        "P": (0x80, 0),
        "M": (0x80, 0x80),
    }
    for condition, (mask, true_value) in conditions.items():
        for flag_value in (0, mask):
            taken = flag_value == true_value
            cpu, _ = _cpu([_opcode(f"JP {condition},nn"), 0x00, 0x20], f=flag_value)
            cpu.step()
            assert (cpu.pc == 0x2000) == taken, ("JP", condition, flag_value)
            cpu, _ = _cpu([_opcode(f"CALL {condition},nn"), 0x00, 0x20], f=flag_value)
            cpu.step()
            assert (cpu.pc == 0x2000) == taken, ("CALL", condition, flag_value)
            cpu, bus = _cpu([_opcode(f"RET {condition}")], f=flag_value)
            bus.mem[0xF000:0xF002] = bytes([0x34, 0x12])
            cpu.step()
            assert (cpu.pc == 0x1234) == taken, ("RET", condition, flag_value)
    for condition, (mask, true_value) in list(conditions.items())[:4]:
        for flag_value in (0, mask):
            cpu, _ = _cpu([_opcode(f"JR {condition},e"), 0x10], f=flag_value)
            cpu.step()
            assert (cpu.pc == PC + 2 + 0x10) == (flag_value == true_value), ("JR", condition)


def test_rst_and_register_pairs_agree_with_the_core():
    for vector in range(0, 0x40, 8):
        cpu, _ = _cpu([_opcode(f"RST #{vector}")])
        cpu.step()
        assert cpu.pc == vector
    for pair, high, low in (("BC", "b", "c"), ("DE", "d", "e"), ("HL", "h", "l")):
        cpu, _ = _cpu([_opcode(f"LD {pair},nn"), 0x34, 0x12])
        cpu.step()
        assert (getattr(cpu, high), getattr(cpu, low)) == (0x12, 0x34)
        cpu, bus = _cpu([_opcode(f"PUSH {pair}")], **{high: 0xAB, low: 0xCD})
        cpu.step()
        assert bus.mem[0xEFFF] == 0xAB and bus.mem[0xEFFE] == 0xCD
    cpu, _ = _cpu([_opcode("LD SP,nn"), 0x34, 0x12])
    cpu.step()
    assert cpu.sp == 0x1234
    cpu, bus = _cpu([_opcode("PUSH AF")], a=0xAB, f=0xCD)
    cpu.step()
    assert bus.mem[0xEFFF] == 0xAB and bus.mem[0xEFFE] == 0xCD


def test_indexed_forms_agree_with_the_core():
    for prefix, register in ((0xDD, "IX"), (0xFD, "IY")):
        base = 0x9000 if register == "IX" else 0xA000
        index = f"({register}+d)"
        for name, attr in REGISTER_ATTRIBUTES.items():
            cpu, bus = _cpu([prefix, _opcode(f"LD {name},{index}", (prefix,)), 0x05])
            bus.mem[base + 5] = 0x66
            cpu.step()
            assert getattr(cpu, attr) == 0x66, (register, name)
            assert cpu.ix == 0x9000 and cpu.iy == 0xA000
            cpu, bus = _cpu([prefix, _opcode(f"LD {index},{name}", (prefix,)), 0xFE])
            cpu.step()
            assert bus.mem[base - 2] == getattr(cpu, attr), (register, name)
        cpu, bus = _cpu([prefix, _opcode(f"ADD A,{index}", (prefix,)), 0x05], a=1)
        bus.mem[base + 5] = 0x20
        cpu.step()
        assert cpu.a == 0x21
        cpu, bus = _cpu([prefix, _opcode(f"INC {index}", (prefix,)), 0x05])
        bus.mem[base + 5] = 0x7F
        cpu.step()
        assert bus.mem[base + 5] == 0x80
        cpu, bus = _cpu([prefix, _opcode(f"LD {index},n", (prefix,)), 0x05, 0x77])
        cpu.step()
        assert bus.mem[base + 5] == 0x77
        for pair, value in (("BC", 0x8120), ("DE", 0x8230), ("SP", 0xF000)):
            cpu, _ = _cpu([prefix, _opcode(f"ADD {register},{pair}", (prefix,))])
            cpu.step()
            assert getattr(cpu, register.lower()) == (base + value) & 0xFFFF, (register, pair)
        cpu, _ = _cpu([prefix, _opcode(f"JP ({register})", (prefix,))])
        cpu.step()
        assert cpu.pc == base
        cpu, _ = _cpu([prefix, _opcode(f"LD SP,{register}", (prefix,))])
        cpu.step()
        assert cpu.sp == base


def test_index_register_halves_agree_with_the_core():
    for prefix, register in ((0xDD, "IX"), (0xFD, "IY")):
        attr = register.lower()
        cpu, _ = _cpu([prefix, _opcode(f"LD {register}H,n", (prefix,)), 0x12], **{attr: 0x3456})
        cpu.step()
        assert getattr(cpu, attr) == 0x1256
        cpu, _ = _cpu([prefix, _opcode(f"LD {register}L,n", (prefix,)), 0x12], **{attr: 0x3456})
        cpu.step()
        assert getattr(cpu, attr) == 0x3412
        cpu, _ = _cpu([prefix, _opcode(f"LD A,{register}H", (prefix,))], **{attr: 0x3456})
        cpu.step()
        assert cpu.a == 0x34
        cpu, _ = _cpu([prefix, _opcode(f"LD A,{register}L", (prefix,))], **{attr: 0x3456})
        cpu.step()
        assert cpu.a == 0x56
        cpu, _ = _cpu([prefix, _opcode(f"ADD A,{register}L", (prefix,))], **{attr: 0x3401}, a=1)
        cpu.step()
        assert cpu.a == 2
        # H and L are not substituted when the other operand is (IX+d)
        cpu, bus = _cpu([prefix, _opcode(f"LD H,({register}+d)", (prefix,)), 0x05])
        bus.mem[(0x9000 if register == "IX" else 0xA000) + 5] = 0x66
        cpu.step()
        assert cpu.h == 0x66


def test_indexed_bit_operations_agree_with_the_core():
    for prefix, register in ((0xDD, "IX"), (0xFD, "IY")):
        base = 0x9000 if register == "IX" else 0xA000
        cpu, bus = _cpu([prefix, 0xCB, 0x05, _opcode(f"RLC ({register}+d)", (prefix, 0xCB))])
        bus.mem[base + 5] = 0x81
        cpu.step()
        assert bus.mem[base + 5] == 0x03
        # undocumented: the result is also copied to a register
        cpu, bus = _cpu([prefix, 0xCB, 0x05, _opcode(f"RLC ({register}+d),B", (prefix, 0xCB))])
        bus.mem[base + 5] = 0x81
        cpu.step()
        assert bus.mem[base + 5] == 0x03 and cpu.b == 0x03
        cpu, bus = _cpu([prefix, 0xCB, 0x05, _opcode(f"SET #3,({register}+d),C", (prefix, 0xCB))])
        cpu.step()
        assert bus.mem[base + 5] == 0x08 and cpu.c == 0x08
        cpu, bus = _cpu([prefix, 0xCB, 0x05, _opcode(f"BIT #7,({register}+d)", (prefix, 0xCB))])
        bus.mem[base + 5] = 0x80
        cpu.step()
        assert not cpu.f & 0x40


def test_ed_input_output_and_16_bit_operations_agree_with_the_core():
    for name, attr in REGISTER_ATTRIBUTES.items():
        if name == "H":
            continue  # BC is the port, so the loaded value must not disturb it
        cpu, _ = _cpu([0xED, _opcode(f"IN {name},(C)", (0xED,))], ports={0x20: 0x77})
        cpu.step()
        assert getattr(cpu, attr) == 0x77, name
        cpu, bus = _cpu([0xED, _opcode(f"OUT (C),{name}", (0xED,))])
        cpu.step()
        assert bus.port_writes[-1][1] == getattr(cpu, attr) or name in "BC", name
    cpu, bus = _cpu([0xED, _opcode("OUT (C),#0", (0xED,))])
    cpu.step()
    assert bus.port_writes[-1][1] == 0
    for pair, value in (("BC", 0x0001), ("DE", 0x0001), ("SP", 0x0001)):
        registers = {"h": 0x10, "l": 0x00, "f": 0x01}
        registers.update(
            {"BC": {"b": 0, "c": 1}, "DE": {"d": 0, "e": 1}, "SP": {"sp": 1}}[pair]
        )
        cpu, _ = _cpu([0xED, _opcode(f"ADC HL,{pair}", (0xED,))], **registers)
        cpu.step()
        assert (cpu.h << 8 | cpu.l) == 0x1002, pair
        cpu, _ = _cpu([0xED, _opcode(f"SBC HL,{pair}", (0xED,))], **registers)
        cpu.step()
        assert (cpu.h << 8 | cpu.l) == 0x0FFE, pair
    for pair, high, low in (("BC", "b", "c"), ("DE", "d", "e")):
        cpu, bus = _cpu([0xED, _opcode(f"LD (nn),{pair}", (0xED,)), 0x00, 0x50])
        cpu.step()
        assert (bus.mem[0x5001], bus.mem[0x5000]) == (getattr(cpu, high), getattr(cpu, low))
        cpu, bus = _cpu([0xED, _opcode(f"LD {pair},(nn)", (0xED,)), 0x00, 0x50])
        bus.mem[0x5000:0x5002] = bytes([0x34, 0x12])
        cpu.step()
        assert (getattr(cpu, high), getattr(cpu, low)) == (0x12, 0x34)


def test_neg_retn_and_interrupt_mode_opcodes_including_mirrors_agree_with_the_core():
    for opcode in range(0x40, 0x80):
        instruction = INSTRUCTIONS[((0xED,), opcode)] if ((0xED,), opcode) in INSTRUCTIONS else None
        if instruction is None:
            continue
        if instruction.mnemonic == "NEG":
            cpu, _ = _cpu([0xED, opcode], a=0x01)
            cpu.step()
            assert cpu.a == 0xFF, hex(opcode)
        elif instruction.mnemonic in ("RETN", "RETI"):
            cpu, bus = _cpu([0xED, opcode])
            bus.mem[0xF000:0xF002] = bytes([0x34, 0x12])
            cpu.step()
            assert cpu.pc == 0x1234, hex(opcode)
        elif instruction.mnemonic == "IM":
            cpu, _ = _cpu([0xED, opcode])
            cpu.step()
            assert cpu.save_state()["im"] == int(instruction.operands[0][1:]), hex(opcode)


def test_every_instruction_round_trips_through_the_assembler():
    address = 0x1000
    failures = []
    for key, instruction in INSTRUCTIONS.items():
        memory = bytearray(0x10000)
        code = _code(key, instruction, tail=(0x05, 0x12, 0x00))
        memory[address : address + len(code)] = bytes(code)
        decoder = Z80Disassembler(memory)
        first = decoder.decode(address)
        assembled = bytes(Assembler("Zilog Z80").assemble(first.text, origin=address).program)
        again = bytearray(0x10000)
        again[address : address + len(assembled)] = assembled
        second = Z80Disassembler(again).decode(address)
        # An undocumented alias may assemble to a different (documented) encoding.
        same_length = instruction.undocumented or second.length == first.length
        if second.text != first.text or not same_length:
            failures.append((first.text, assembled.hex()))
        elif not instruction.undocumented and assembled != first.bytes_:
            failures.append((first.text, assembled.hex(), first.bytes_.hex()))
    assert not failures, failures[:5]
