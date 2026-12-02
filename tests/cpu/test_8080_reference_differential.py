# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Differential tests: the 8080/8085 cores against the independent reference model.

``reference_8080`` shares no code with the emulator, so a rule that is wrong in both places
would have to be wrong in the same way twice. The earlier DCR, SUB/CMP and ANA auxiliary-carry
defects survived the hand-written unit tests for exactly the opposite reason: those tests were
written from the emulator's own behaviour.
"""

from __future__ import annotations

import random
from typing import Any

import pytest
from reference_8080 import Reference8080

from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine

# Instructions whose effect depends on the I/O map or on interrupts, which the model omits.
OUTSIDE_THE_MODEL = {0xD3, 0xDB, 0xF3, 0xFB}
# Undocumented 8085 bytes stay NOPs in the emulator by design; RIM/SIM are not modelled.
UNDOCUMENTED_8085 = {0x08, 0x10, 0x18, 0x28, 0x38, 0xCB, 0xD9, 0xDD, 0xED, 0xFD}
RIM_SIM = {0x20, 0x30}

VARIANTS = [
    pytest.param(Intel8080Machine, False, set(), id="8080"),
    pytest.param(Intel8085Machine, True, UNDOCUMENTED_8085 | RIM_SIM, id="8085"),
]

# Operand values that sit on every nibble/sign/carry boundary an ALU flag rule can care about.
BOUNDARY = (0x00, 0x01, 0x07, 0x08, 0x09, 0x0F, 0x10, 0x11, 0x7F, 0x80, 0x81, 0xF0, 0xF8, 0xFF)
REGISTERS = ("b", "c", "d", "e", "h", "l", "a")


class Pair:
    """An emulator machine and a reference model that are always loaded identically."""

    def __init__(self, machine_class: Any, ana_sets_ac: bool) -> None:
        clock = 3_000_000 if machine_class is Intel8085Machine else 2_000_000
        self.machine = machine_class.create(clock_hz=clock)
        self.cpu = self.machine.cpu
        self.reference = Reference8080(bytearray(0x10000), ana_sets_ac=ana_sets_ac)
        self.dirty: set[int] = set()
        self.emulator_writes: dict[int, int] = {}
        self.machine.memory.subscribe(self._record)
        self.recording = False

    def _record(self, transaction: Any) -> None:
        if self.recording and transaction.operation == "write":
            self.emulator_writes[transaction.address] = transaction.value

    def _poke(self, address: int, value: int) -> None:
        address &= 0xFFFF
        self.machine.memory.write(address, value)
        self.reference.memory[address] = value
        self.dirty.add(address)

    def load(self, code: bytes, registers: dict[str, int], flags: int, pc: int, sp: int) -> None:
        """Set up identical state: registers, flags, PC, SP, data bytes and the code at PC."""
        ref = self.reference
        for name, value in registers.items():
            setattr(self.cpu, name, value)
            ref.reg["bcdehlma".index(name)] = value
        ref.set_flags_byte(flags)
        (
            self.cpu.sign,
            self.cpu.zero,
            self.cpu.auxiliary_carry,
            self.cpu.parity,
            self.cpu.carry,
        ) = (ref.sign, ref.zero, ref.aux, ref.parity, ref.carry)
        self.cpu.pc = ref.pc = pc
        self.cpu.sp = ref.sp = sp
        self.cpu.halted = ref.halted = False
        # Distinct data at every address an instruction may read, then the code on top.
        regs = ref.reg
        operand = code[1] | code[2] << 8 if len(code) == 3 else 0
        for base, tag in (
            (regs[1] << 8 | regs[2], 0x31),
            (regs[3] << 8 | regs[4], 0x4A),
            (ref.hl, 0x5B),
            (sp, 0x6C),
            (sp + 1, 0x7D),
            (operand, 0x8E),
            (operand + 1, 0x9F),
        ):
            self._poke(base, (base * 7 + tag) & 0xFF)
        for offset, byte in enumerate(code):
            self._poke(pc + offset, byte)
        self.emulator_writes = {}
        ref.writes = {}

    def step(self) -> None:
        self.recording = True
        try:
            self.machine.step()
        finally:
            self.recording = False
        self.reference.step()

    def mismatch(self) -> str | None:
        """Describe the first difference between the two models, or return ``None``."""
        cpu, ref = self.cpu, self.reference
        theirs = {n: ref.reg["bcdehlma".index(n)] for n in REGISTERS}
        ours = {n: getattr(cpu, n) for n in REGISTERS}
        ours.update(pc=cpu.pc, sp=cpu.sp, halted=bool(cpu.halted))
        theirs.update(pc=ref.pc, sp=ref.sp, halted=ref.halted)
        for name, ours_flag, ref_flag in (
            ("sign", cpu.sign, ref.sign),
            ("zero", cpu.zero, ref.zero),
            ("aux", cpu.auxiliary_carry, ref.aux),
            ("parity", cpu.parity, ref.parity),
            ("carry", cpu.carry, ref.carry),
        ):
            ours[name], theirs[name] = int(ours_flag), int(ref_flag)
        if ours != theirs:
            diff = {k: (hex(ours[k]), hex(theirs[k])) for k in ours if ours[k] != theirs[k]}
            return f"state (emulator, reference): {diff}"
        if self.emulator_writes != ref.writes:
            return f"writes emulator={self.emulator_writes} reference={ref.writes}"
        return None

    def clean(self) -> None:
        """Zero every byte touched so the next case starts from blank memory."""
        for address in self.dirty | set(self.emulator_writes) | set(self.reference.writes):
            self.machine.memory.write(address, 0)
            self.reference.memory[address] = 0
        self.dirty.clear()


def _check(pair: Pair, code: bytes, registers: dict[str, int], flags: int, pc: int, sp: int):
    pair.load(code, registers, flags, pc, sp)
    pair.step()
    problem = pair.mismatch()
    pair.clean()
    assert problem is None, (
        f"{code.hex()} regs={ {k: hex(v) for k, v in registers.items()} } "
        f"flags={flags:#04x} pc={pc:#06x} sp={sp:#06x}: {problem}"
    )


def _random_state(rng: random.Random) -> tuple[dict[str, int], int, int, int]:
    def byte() -> int:
        return rng.choice(BOUNDARY) if rng.random() < 0.5 else rng.randrange(256)

    registers = {name: byte() for name in REGISTERS}
    flags = rng.randrange(256)
    pc = rng.choice((rng.randrange(0x2000, 0xE000), 0xFFFE, 0xFFFF, 0x0000))
    sp = rng.choice((rng.randrange(0x2000, 0xE000), 0x0000, 0x0001, 0xFFFF, 0xFFFE))
    return registers, flags, pc, sp


@pytest.mark.parametrize(("machine_class", "ana_sets_ac", "skipped"), VARIANTS)
def test_every_opcode_matches_the_reference_from_random_states(machine_class, ana_sets_ac, skipped):
    pair = Pair(machine_class, ana_sets_ac)
    rng = random.Random(0x8080)
    for opcode in sorted(set(range(256)) - OUTSIDE_THE_MODEL - skipped):
        for _ in range(60):
            registers, flags, pc, sp = _random_state(rng)
            code = bytes((opcode, rng.randrange(256), rng.randrange(256)))
            length = 3 if opcode & 0xC7 in (0xC2, 0xC4) or opcode & 0xCF == 0x01 else 1
            length = 3 if opcode in (0x22, 0x2A, 0x32, 0x3A, 0xC3, 0xCD) else length
            length = 2 if opcode & 0xC7 in (0x06, 0xC6) else length
            _check(pair, code[:length], registers, flags, pc, sp)


# ALU operations by opcode base: ADD ADC SUB SBB ANA XRA ORA CMP with register B as the operand.
ALU_NAMES = ("ADD", "ADC", "SUB", "SBB", "ANA", "XRA", "ORA", "CMP")


@pytest.mark.parametrize(("machine_class", "ana_sets_ac", "skipped"), VARIANTS)
def test_alu_flags_match_for_every_accumulator_value_and_boundary_operands(
    machine_class, ana_sets_ac, skipped
):
    pair = Pair(machine_class, ana_sets_ac)
    for kind in range(8):
        opcode = 0x80 | kind << 3  # <op> B
        immediate = 0xC6 | kind << 3
        for accumulator in range(256):
            for operand in BOUNDARY:
                for carry in (0, 1):
                    flags = 0x02 | carry
                    registers = {"a": accumulator, "b": operand}
                    _check(pair, bytes((opcode,)), registers, flags, 0x4000, 0x8000)
                    if operand in (0x00, 0x0F, 0x10, 0x80, 0xFF):
                        _check(
                            pair, bytes((immediate, operand)), {"a": accumulator}, flags,
                            0x4000, 0x8000,
                        )  # fmt: skip


@pytest.mark.parametrize(("machine_class", "ana_sets_ac", "skipped"), VARIANTS)
def test_inr_dcr_daa_and_rotates_match_for_every_value_and_flag_input(
    machine_class, ana_sets_ac, skipped
):
    pair = Pair(machine_class, ana_sets_ac)
    for value in range(256):
        for carry in (0, 1):
            for aux in (0, 1):
                flags = 0x02 | carry | aux << 4
                for opcode in (0x04, 0x05):  # INR B, DCR B
                    _check(pair, bytes((opcode,)), {"b": value}, flags, 0x4000, 0x8000)
                for opcode in (0x27, 0x07, 0x0F, 0x17, 0x1F, 0x2F, 0x37, 0x3F):  # DAA..CMC
                    _check(pair, bytes((opcode,)), {"a": value}, flags, 0x4000, 0x8000)


@pytest.mark.parametrize(("machine_class", "ana_sets_ac", "skipped"), VARIANTS)
def test_random_machine_code_stays_in_lockstep_with_the_reference(
    machine_class, ana_sets_ac, skipped
):
    """Execute 40,000 instructions of random code in both models, comparing after each."""
    pair = Pair(machine_class, ana_sets_ac)
    rng = random.Random(0x8085)
    excluded = OUTSIDE_THE_MODEL | skipped | {0x76}
    image = bytearray(rng.randrange(256) for _ in range(0x10000))
    for address, value in enumerate(image):
        pair.machine.memory.write(address, value)
        pair.reference.memory[address] = value
    registers = {name: rng.randrange(256) for name in REGISTERS}
    pair.load(b"", registers, 0x02, 0x1000, 0xF000)
    pair.dirty.clear()
    cpu, ref = pair.cpu, pair.reference
    for step in range(40_000):
        opcode = ref.memory[ref.pc]
        if opcode in excluded:  # replace instructions the model leaves out with NOP
            pair.machine.memory.write(ref.pc, 0x00)
            ref.memory[ref.pc] = 0x00
        pair.emulator_writes, ref.writes = {}, {}
        pair.step()
        problem = pair.mismatch()
        assert problem is None, f"step {step}, pc before={ref.pc:#06x}: {problem}"
        for address, value in ref.writes.items():  # keep the code image in sync after stores
            assert pair.machine.memory.peek(address) == value
    assert cpu.pc == ref.pc
