# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the 8080 and 8085 instruction tables and disassemblers.

The tables are cross-checked against the CPU cores: instruction lengths against
the bytes each core actually fetches, and the register, condition and ALU
encodings by executing the instructions.
"""

import pytest

from emulator.assembler import Assembler
from emulator.cpu.intel8080.instructions import INSTRUCTIONS as MCS80_INSTRUCTIONS
from emulator.cpu.intel8080.instructions import UNDOCUMENTED as MCS80_UNDOCUMENTED
from emulator.cpu.intel8085.instructions import INSTRUCTIONS as MCS85_INSTRUCTIONS
from emulator.cpu.intel8085.instructions import UNDOCUMENTED as MCS85_UNDOCUMENTED
from emulator.debug import Intel8080Disassembler, Intel8085Disassembler
from emulator.machines import Intel8080Machine, Intel8085Machine

CPUS = [
    ("Intel 8080", Intel8080Disassembler, Intel8080Machine, MCS80_INSTRUCTIONS, MCS80_UNDOCUMENTED),
    ("Intel 8085", Intel8085Disassembler, Intel8085Machine, MCS85_INSTRUCTIONS, MCS85_UNDOCUMENTED),
]
REGISTER_ATTRIBUTES = {"B": "b", "C": "c", "D": "d", "E": "e", "H": "h", "L": "l", "A": "a"}
CODE = 0x0100


class _Port:
    def read(self, port):
        return 0

    def peek(self, port):
        return 0

    def write(self, port, value):
        pass


def _decode(cls, *code, address=0, symbols=None):
    memory = bytearray(0x10000)
    memory[address : address + len(code)] = bytes(code)
    return cls(memory).decode(address, symbols)


def _machine(machine_cls, *code, **registers):
    program = bytearray(0x10000)
    program[CODE : CODE + len(code)] = bytes(code)
    machine = machine_cls.create(program=bytes(program))
    machine.io.map(0x00, _Port())
    machine.cpu.pc = CODE
    machine.cpu.sp = 0xF000
    for name, value in registers.items():
        setattr(machine.cpu, name, value)
    return machine


def _opcode(table, text):
    (opcode,) = [op for op, info in table.items() if info.text == text]
    return opcode


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_tables_cover_every_opcode_exactly_once(cpu, cls, machine_cls, table, undocumented):
    assert not set(table) & set(undocumented)
    assert sorted([*table, *undocumented]) == list(range(256))


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_instruction_lengths_match_the_bytes_the_cpu_fetches(
    cpu, cls, machine_cls, table, undocumented
):
    mismatches = []
    for opcode in sorted([*table, *undocumented]):
        registers = {"h": 0x80, "l": 0, "b": 0x81, "c": 0, "d": 0x82, "e": 0}
        machine = _machine(machine_cls, opcode, 0x00, 0x50, **registers)
        fetched = []
        read = machine.memory.read
        machine.memory.read = lambda address, *a, _read=read, **k: (
            fetched.append(address),
            _read(address, *a, **k),
        )[1]
        machine.step()
        length = 1 + max((a - CODE for a in fetched if 0 < a - CODE < 3), default=0)
        expected = table[opcode].length if opcode in table else 1
        if cpu == "Intel 8080" and opcode in (0xCB, 0xDD, 0xED, 0xFD):
            expected = 3
        if length != expected:
            mismatches.append((hex(opcode), expected, length))
    assert not mismatches, mismatches


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_undocumented_opcodes_are_shown_as_data(cpu, cls, machine_cls, table, undocumented):
    for opcode in undocumented:
        insn = _decode(cls, opcode, 0x12, 0x34)
        assert insn.length == 1 and insn.text.startswith("DB "), hex(opcode)
        assert insn.bytes_ == bytes([opcode])


def test_the_8085_adds_rim_and_sim_which_are_data_on_the_8080():
    assert _decode(Intel8085Disassembler, 0x20).text == "RIM"
    assert _decode(Intel8085Disassembler, 0x30).text == "SIM"
    assert _decode(Intel8080Disassembler, 0x20).text == "DB 20H"
    assert _decode(Intel8080Disassembler, 0x30).text == "DB 30H"


@pytest.mark.parametrize(
    "code,expected",
    [
        ((0x00,), "NOP"),
        ((0x01, 0x34, 0x12), "LXI B,1234H"),
        ((0x31, 0xCD, 0xAB), "LXI SP,0ABCDH"),
        ((0x06, 0x42), "MVI B,42H"),
        ((0x36, 0xFF), "MVI M,0FFH"),
        ((0x41,), "MOV B,C"),
        ((0x76,), "HLT"),
        ((0x86,), "ADD M"),
        ((0xBF,), "CMP A"),
        ((0xC2, 0x00, 0x20), "JNZ 2000H"),
        ((0xCD, 0x00, 0x01), "CALL 0100H"),
        ((0xF8,), "RM"),
        ((0xFF,), "RST 7"),
        ((0xC5,), "PUSH B"),
        ((0xF1,), "POP PSW"),
        ((0xDB, 0x0A), "IN 0AH"),
        ((0xD3, 0xFA), "OUT 0FAH"),
        ((0x3A, 0x34, 0x12), "LDA 1234H"),
        ((0x02,), "STAX B"),
        ((0xE9,), "PCHL"),
    ],
)
def test_operand_formatting(code, expected):
    insn = _decode(Intel8080Disassembler, *code)
    assert insn.text == expected
    assert insn.bytes_ == bytes(code)


def test_symbols_replace_jump_call_and_direct_address_operands_only():
    symbols = {0x1234: "TARGET"}
    cls = Intel8080Disassembler
    assert _decode(cls, 0xC3, 0x34, 0x12, symbols=symbols).text == "JMP TARGET"
    assert _decode(cls, 0xCD, 0x34, 0x12, symbols=symbols).text == "CALL TARGET"
    assert _decode(cls, 0xCA, 0x34, 0x12, symbols=symbols).text == "JZ TARGET"
    assert _decode(cls, 0x3A, 0x34, 0x12, symbols=symbols).text == "LDA TARGET"
    assert _decode(cls, 0x22, 0x34, 0x12, symbols=symbols).text == "SHLD TARGET"
    # a 16-bit immediate is a constant, not an address, so it keeps its value
    assert _decode(cls, 0x21, 0x34, 0x12, symbols=symbols).text == "LXI H,1234H"


def test_window_covers_before_and_after_and_wraps_the_address_space():
    memory = bytearray(0x10000)
    memory[0xFFFE:0x10000] = bytes([0x3C, 0x3D])
    memory[0:2] = bytes([0x04, 0x05])
    rows = Intel8080Disassembler(memory).window(0, before=2, after=2)
    assert [r.address for r in rows] == [0xFFFE, 0xFFFF, 0, 1, 2]
    assert [r.text for r in rows][:4] == ["INR A", "DCR A", "INR B", "DCR B"]


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_mov_register_fields_agree_with_the_cpu(cpu, cls, machine_cls, table, undocumented):
    values = {"b": 1, "c": 2, "d": 3, "e": 4, "h": 0x80, "l": 0x10, "a": 7}
    for dst, dst_attr in REGISTER_ATTRIBUTES.items():
        for src, src_attr in REGISTER_ATTRIBUTES.items():
            machine = _machine(machine_cls, _opcode(table, f"MOV {dst},{src}"), **values)
            machine.step()
            assert getattr(machine.cpu, dst_attr) == values[src_attr], (dst, src)


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_mvi_inr_and_dcr_register_fields_agree_with_the_cpu(
    cpu, cls, machine_cls, table, undocumented
):
    for name, attr in REGISTER_ATTRIBUTES.items():
        machine = _machine(machine_cls, _opcode(table, f"MVI {name},d8"), 0x5A)
        machine.step()
        assert getattr(machine.cpu, attr) == 0x5A, name
        for mnemonic, expected in (("INR", 0x5B), ("DCR", 0x59)):
            machine = _machine(machine_cls, _opcode(table, f"{mnemonic} {name}"), **{attr: 0x5A})
            machine.step()
            assert getattr(machine.cpu, attr) == expected, (mnemonic, name)


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_alu_operation_order_agrees_with_the_cpu(cpu, cls, machine_cls, table, undocumented):
    expected = {
        "ADD": 0x13,
        "ADC": 0x14,
        "SUB": 0x0D,
        "SBB": 0x0C,
        "ANA": 0x00,
        "XRA": 0x13,
        "ORA": 0x13,
        "CMP": 0x10,
    }
    for mnemonic, result in expected.items():
        machine = _machine(machine_cls, _opcode(table, f"{mnemonic} B"), a=0x10, b=0x03, carry=1)
        machine.step()
        assert machine.cpu.a == result, mnemonic


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_condition_codes_agree_with_the_cpu(cpu, cls, machine_cls, table, undocumented):
    flags = {"zero": 0, "carry": 0, "parity": 0, "sign": 0}
    # condition -> (flag, value that makes the condition true)
    conditions = {
        "NZ": ("zero", 0),
        "Z": ("zero", 1),
        "NC": ("carry", 0),
        "C": ("carry", 1),
        "PO": ("parity", 0),
        "PE": ("parity", 1),
        "P": ("sign", 0),
        "M": ("sign", 1),
    }
    for condition, (flag, true_value) in conditions.items():
        for prefix, taken_pc in (("J", 0x2000), ("C", 0x2000)):
            opcode = _opcode(table, f"{prefix}{condition} a16")
            for value in (0, 1):
                machine = _machine(machine_cls, opcode, 0x00, 0x20, **{**flags, flag: value})
                machine.step()
                taken = machine.cpu.pc == taken_pc
                assert taken == (value == true_value), (prefix, condition, value)


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_rst_and_register_pairs_agree_with_the_cpu(cpu, cls, machine_cls, table, undocumented):
    for number in range(8):
        machine = _machine(machine_cls, _opcode(table, f"RST {number}"))
        machine.step()
        assert machine.cpu.pc == number * 8
    for pair, high, low in (("B", "b", "c"), ("D", "d", "e"), ("H", "h", "l")):
        machine = _machine(machine_cls, _opcode(table, f"LXI {pair},d16"), 0x34, 0x12)
        machine.step()
        assert (getattr(machine.cpu, high), getattr(machine.cpu, low)) == (0x12, 0x34)
        machine = _machine(machine_cls, _opcode(table, f"PUSH {pair}"), **{high: 0xAB, low: 0xCD})
        machine.step()
        assert machine.memory.read(0xEFFF) == 0xAB and machine.memory.read(0xEFFE) == 0xCD
    machine = _machine(machine_cls, _opcode(table, "LXI SP,d16"), 0x34, 0x12)
    machine.step()
    assert machine.cpu.sp == 0x1234


@pytest.mark.parametrize("cpu,cls,machine_cls,table,undocumented", CPUS)
def test_every_instruction_round_trips_through_the_assembler(
    cpu, cls, machine_cls, table, undocumented
):
    failures = []
    for opcode in range(256):
        for operands in ((0x00, 0x00), (0x34, 0x12), (0xFF, 0xAF)):
            memory = bytearray(0x10000)
            memory[0], memory[1], memory[2] = opcode, *operands
            insn = cls(memory).decode(0)
            assembled = Assembler(cpu).assemble(insn.text).program
            if bytes(assembled) != bytes(memory[: insn.length]):
                failures.append((hex(opcode), insn.text, assembled.hex()))
    assert not failures, failures[:5]
