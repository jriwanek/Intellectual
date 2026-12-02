# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Independent reference model of the Intel 8080 (and the 8085's documented instruction set).

This module deliberately imports nothing from ``emulator``. It exists so the emulator can be
checked against a second implementation written separately from it: unit tests written from the
emulator's own code tend to encode the same mistakes, and the 8080 auxiliary-carry rules were
wrong in exactly that way until a lockstep comparison against a model like this exposed them.

The model is functional, not cycle-accurate. Its flag rules follow the Intel 8080 manual:

* addition: AC is the carry out of bit 3; subtraction adds the one's complement, so AC is the
  carry out of bit 3 of that addition (set when there is *no* borrow) and CY is the borrow;
* ``ANA``/``ANI``: AC is bit 3 of (accumulator OR operand) on the 8080 (the 8085 always sets
  it); ``XRA``/``ORA``/``XRI``/``ORI`` clear AC and CY;
* ``INR``: AC is set when the low nibble of the result is 0; ``DCR``: AC is set when the low
  nibble of the result is not 0Fh (no borrow); neither changes CY.

I/O, interrupts and the 8085-only instructions (``RIM``/``SIM`` and the undocumented 8085
opcodes) are outside the model; ``IN`` returns 0 and ``OUT``/``EI``/``DI`` do nothing.
"""

from __future__ import annotations

PARITY = tuple(int(bin(value).count("1") % 2 == 0) for value in range(256))

# Register index order used by the opcode encoding: B C D E H L M A.
B, C, D, E, H, L, M, A = range(8)


class Reference8080:
    """Functional 8080 interpreter over a 64 KiB ``bytearray``."""

    def __init__(self, memory: bytearray, *, ana_sets_ac: bool = False) -> None:
        """``ana_sets_ac`` selects the 8085 behaviour of always setting AC for ``ANA``/``ANI``."""
        self.memory = memory
        self.ana_sets_ac = ana_sets_ac
        self.reg = [0] * 8  # index M is unused: (HL) is addressed through memory
        self.pc = 0
        self.sp = 0
        self.sign = self.zero = self.aux = self.parity = self.carry = 0
        self.halted = False
        self.writes: dict[int, int] = {}

    # -- state helpers -------------------------------------------------------------------

    @property
    def hl(self) -> int:
        return self.reg[H] << 8 | self.reg[L]

    def flags_byte(self) -> int:
        return (
            self.sign << 7 | self.zero << 6 | self.aux << 4 | self.parity << 2 | 0x02 | self.carry
        )

    def set_flags_byte(self, value: int) -> None:
        self.sign, self.zero = value >> 7 & 1, value >> 6 & 1
        self.aux, self.parity, self.carry = value >> 4 & 1, value >> 2 & 1, value & 1

    def _store(self, address: int, value: int) -> None:
        address &= 0xFFFF
        self.memory[address] = value
        self.writes[address] = value

    def _get(self, index: int) -> int:
        return self.memory[self.hl] if index == M else self.reg[index]

    def _put(self, index: int, value: int) -> None:
        if index == M:
            self._store(self.hl, value)
        else:
            self.reg[index] = value

    def _pair(self, index: int) -> int:
        return (
            self.reg[B] << 8 | self.reg[C],
            self.reg[D] << 8 | self.reg[E],
            self.hl,
            self.sp,
        )[index]

    def _set_pair(self, index: int, value: int) -> None:
        value &= 0xFFFF
        if index == 3:
            self.sp = value
        else:
            self.reg[2 * index], self.reg[2 * index + 1] = value >> 8, value & 0xFF

    def _fetch8(self) -> int:
        value = self.memory[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return value

    def _fetch16(self) -> int:
        low = self._fetch8()
        return low | self._fetch8() << 8

    def _push(self, value: int) -> None:
        self.sp = (self.sp - 1) & 0xFFFF
        self._store(self.sp, value >> 8)
        self.sp = (self.sp - 1) & 0xFFFF
        self._store(self.sp, value & 0xFF)

    def _pop(self) -> int:
        low = self.memory[self.sp]
        self.sp = (self.sp + 1) & 0xFFFF
        high = self.memory[self.sp]
        self.sp = (self.sp + 1) & 0xFFFF
        return high << 8 | low

    def _set_szp(self, value: int) -> None:
        self.sign, self.zero, self.parity = value >> 7, int(value == 0), PARITY[value]

    def _condition(self, code: int) -> bool:
        return bool(
            (
                not self.zero,
                self.zero,
                not self.carry,
                self.carry,
                not self.parity,
                self.parity,
                not self.sign,
                self.sign,
            )[code]
        )

    # -- arithmetic and logic ------------------------------------------------------------

    def _add(self, operand: int, carry_in: int = 0) -> None:
        acc = self.reg[A]
        total = acc + operand + carry_in
        result = total & 0xFF
        self.aux = int((acc ^ operand ^ total) & 0x10 != 0)
        self.carry = total >> 8 & 1
        self._set_szp(result)
        self.reg[A] = result

    def _subtract(self, operand: int, borrow_in: int = 0, *, store: bool = True) -> None:
        acc = self.reg[A]
        complement = ~operand & 0xFF
        total = acc + complement + (1 - borrow_in)
        result = total & 0xFF
        self.aux = int((acc ^ complement ^ total) & 0x10 != 0)
        self.carry = 1 - (total >> 8 & 1)
        self._set_szp(result)
        if store:
            self.reg[A] = result

    def _logic(self, kind: int, operand: int) -> None:
        acc = self.reg[A]
        if kind == 4:  # ANA
            result = acc & operand
            self.aux = 1 if self.ana_sets_ac else int((acc | operand) & 0x08 != 0)
        else:  # XRA (5) / ORA (6)
            result = acc ^ operand if kind == 5 else acc | operand
            self.aux = 0
        self.carry = 0
        self._set_szp(result)
        self.reg[A] = result

    def _alu(self, kind: int, operand: int) -> None:
        if kind == 0:
            self._add(operand)
        elif kind == 1:
            self._add(operand, self.carry)
        elif kind == 2:
            self._subtract(operand)
        elif kind == 3:
            self._subtract(operand, self.carry)
        elif kind in (4, 5, 6):
            self._logic(kind, operand)
        else:
            self._subtract(operand, store=False)  # CMP

    def _daa(self) -> None:
        acc = self.reg[A]
        correction, carry = 0, self.carry
        if acc & 0x0F > 9 or self.aux:
            correction |= 0x06
        if acc > 0x99 or carry:
            correction |= 0x60
            carry = 1
        total = acc + correction
        self.aux = int((acc ^ correction ^ total) & 0x10 != 0)
        self.reg[A] = total & 0xFF
        self._set_szp(self.reg[A])
        self.carry = carry

    # -- execution -----------------------------------------------------------------------

    def step(self) -> None:
        """Execute one instruction (undocumented 8080 opcodes behave as their aliases)."""
        opcode = self._fetch8()
        if opcode == 0x76:  # HLT
            self.halted = True
        elif 0x40 <= opcode <= 0x7F:  # MOV
            self._put(opcode >> 3 & 7, self._get(opcode & 7))
        elif 0x80 <= opcode <= 0xBF:  # ALU r
            self._alu(opcode >> 3 & 7, self._get(opcode & 7))
        else:
            self._step_other(opcode)

    def _step_other(self, opcode: int) -> None:
        group, pair = opcode & 0xC7, opcode >> 4 & 3
        if group == 0x06:  # MVI
            self._put(opcode >> 3 & 7, self._fetch8())
        elif group == 0x04:  # INR
            index = opcode >> 3 & 7
            result = (self._get(index) + 1) & 0xFF
            self._put(index, result)
            self._set_szp(result)
            self.aux = int(result & 0x0F == 0)
        elif group == 0x05:  # DCR
            index = opcode >> 3 & 7
            result = (self._get(index) - 1) & 0xFF
            self._put(index, result)
            self._set_szp(result)
            self.aux = int(result & 0x0F != 0x0F)
        elif group == 0xC6:  # ADI ACI SUI SBI ANI XRI ORI CPI
            self._alu(opcode >> 3 & 7, self._fetch8())
        elif group == 0xC7:  # RST
            self._push(self.pc)
            self.pc = opcode & 0x38
        elif group == 0xC0:  # Rcc
            if self._condition(opcode >> 3 & 7):
                self.pc = self._pop()
        elif group == 0xC2:  # Jcc
            target = self._fetch16()
            if self._condition(opcode >> 3 & 7):
                self.pc = target
        elif group == 0xC4:  # Ccc
            target = self._fetch16()
            if self._condition(opcode >> 3 & 7):
                self._push(self.pc)
                self.pc = target
        elif opcode & 0xCF == 0x01:  # LXI
            self._set_pair(pair, self._fetch16())
        elif opcode & 0xCF == 0x03:  # INX
            self._set_pair(pair, self._pair(pair) + 1)
        elif opcode & 0xCF == 0x0B:  # DCX
            self._set_pair(pair, self._pair(pair) - 1)
        elif opcode & 0xCF == 0x09:  # DAD
            total = self.hl + self._pair(pair)
            self.carry = total >> 16 & 1
            self._set_pair(2, total)
        elif opcode & 0xCF == 0xC1:  # POP
            value = self._pop()
            if pair == 3:
                self.reg[A] = value >> 8
                self.set_flags_byte(value & 0xFF)
            else:
                self._set_pair(pair, value)
        elif opcode & 0xCF == 0xC5:  # PUSH
            self._push(self.reg[A] << 8 | self.flags_byte() if pair == 3 else self._pair(pair))
        else:
            self._step_misc(opcode)

    def _step_misc(self, opcode: int) -> None:
        acc = self.reg[A]
        if opcode in (0x00, 0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):  # NOP and aliases
            return
        if opcode == 0x02:
            self._store(self._pair(0), acc)
        elif opcode == 0x12:
            self._store(self._pair(1), acc)
        elif opcode == 0x0A:
            self.reg[A] = self.memory[self._pair(0)]
        elif opcode == 0x1A:
            self.reg[A] = self.memory[self._pair(1)]
        elif opcode == 0x22:  # SHLD
            address = self._fetch16()
            self._store(address, self.reg[L])
            self._store(address + 1, self.reg[H])
        elif opcode == 0x2A:  # LHLD
            address = self._fetch16()
            self.reg[L], self.reg[H] = self.memory[address], self.memory[(address + 1) & 0xFFFF]
        elif opcode == 0x32:  # STA
            self._store(self._fetch16(), acc)
        elif opcode == 0x3A:  # LDA
            self.reg[A] = self.memory[self._fetch16()]
        elif opcode == 0x07:  # RLC
            self.carry = acc >> 7
            self.reg[A] = (acc << 1 | self.carry) & 0xFF
        elif opcode == 0x0F:  # RRC
            self.carry = acc & 1
            self.reg[A] = (acc >> 1 | self.carry << 7) & 0xFF
        elif opcode == 0x17:  # RAL
            carry, self.carry = self.carry, acc >> 7
            self.reg[A] = (acc << 1 | carry) & 0xFF
        elif opcode == 0x1F:  # RAR
            carry, self.carry = self.carry, acc & 1
            self.reg[A] = (acc >> 1 | carry << 7) & 0xFF
        elif opcode == 0x27:
            self._daa()
        elif opcode == 0x2F:  # CMA
            self.reg[A] = acc ^ 0xFF
        elif opcode == 0x37:  # STC
            self.carry = 1
        elif opcode == 0x3F:  # CMC
            self.carry ^= 1
        elif opcode in (0xC3, 0xCB):  # JMP (0xCB is an 8080 alias)
            self.pc = self._fetch16()
        elif opcode in (0xC9, 0xD9):  # RET (0xD9 is an 8080 alias)
            self.pc = self._pop()
        elif opcode in (0xCD, 0xDD, 0xED, 0xFD):  # CALL (the others are 8080 aliases)
            target = self._fetch16()
            self._push(self.pc)
            self.pc = target
        elif opcode == 0xD3:  # OUT: no I/O in the model
            self._fetch8()
        elif opcode == 0xDB:  # IN: reads 0
            self._fetch8()
            self.reg[A] = 0
        elif opcode == 0xE3:  # XTHL
            low, high = self.memory[self.sp], self.memory[(self.sp + 1) & 0xFFFF]
            self._store(self.sp, self.reg[L])
            self._store(self.sp + 1, self.reg[H])
            self.reg[L], self.reg[H] = low, high
        elif opcode == 0xE9:  # PCHL
            self.pc = self.hl
        elif opcode == 0xEB:  # XCHG
            self.reg[D], self.reg[H] = self.reg[H], self.reg[D]
            self.reg[E], self.reg[L] = self.reg[L], self.reg[E]
        elif opcode == 0xF9:  # SPHL
            self.sp = self.hl
        elif opcode in (0xF3, 0xFB):  # DI / EI: interrupts are outside the model
            return
        else:  # pragma: no cover - every opcode is handled above
            raise ValueError(f"unhandled opcode {opcode:#04x}")
