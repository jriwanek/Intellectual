# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import re
from dataclasses import dataclass

from emulator.cpu.intel4004.instructions import INSTRUCTIONS as MCS4_INSTRUCTIONS
from emulator.cpu.intel4040.instructions import EXTENSIONS as MCS40_EXTENSIONS
from emulator.cpu.intel8008.instructions import INSTRUCTIONS as MCS8_INSTRUCTIONS


@dataclass(frozen=True, slots=True)
class SourceLine:
    address: int
    line: int
    text: str
    bytes_: bytes


@dataclass(frozen=True, slots=True)
class AssemblyResult:
    program: bytes
    origin: int
    symbols: dict[str, int]
    lines: tuple[SourceLine, ...]


class AssemblyError(ValueError):
    def __init__(self, message: str, line: int | None = None) -> None:
        self.line = line
        super().__init__(f"line {line}: {message}" if line is not None else message)


class Assembler:
    """Deterministic workbench assembler for Intel 4004, 4040, 8008, 8080, 8085 and Z80 source."""

    CPU_TYPES = ("Intel 4004", "Intel 4040", "Intel 8008", "Intel 8080", "Intel 8085", "Zilog Z80")

    def __init__(self, cpu_type: str) -> None:
        if cpu_type not in self.CPU_TYPES:
            raise ValueError(f"unsupported CPU: {cpu_type}")
        self.cpu_type = cpu_type
        self._delegate = None
        if cpu_type in {"Intel 8080", "Intel 8085"}:
            from .i8080 import Assembler8080, Assembler8085

            self._delegate = (Assembler8080 if cpu_type == "Intel 8080" else Assembler8085)()
        elif cpu_type == "Zilog Z80":
            from .z80 import AssemblerZ80

            self._delegate = AssemblerZ80()
        if self._delegate is not None:
            self.address_limit = self._delegate.address_limit
            return
        self.address_limit = {"Intel 4004": 0x1000, "Intel 4040": 0x2000, "Intel 8008": 0x4000}[
            cpu_type
        ]

    def assemble(self, source: str, origin: int = 0) -> AssemblyResult:
        if self._delegate is not None:
            return self._delegate.assemble(source, origin)
        if not 0 <= origin < self.address_limit:
            raise AssemblyError(f"origin {origin:04X} is outside address space")
        records = list(self._records(source))
        symbols: dict[str, int] = {}
        pc = origin
        for lineno, label, text in records:
            if label:
                key = label.upper()
                if text.upper().startswith("EQU "):
                    if key in symbols:
                        raise AssemblyError(f"duplicate label {label}", lineno)
                    symbols[key] = self._value(
                        text[4:].strip(), symbols, lineno, self.address_limit - 1
                    )
                    continue
                if key in symbols:
                    raise AssemblyError(f"duplicate label {label}", lineno)
                symbols[key] = pc
            if not text or text.upper().startswith("EQU "):
                continue
            if self._is_org(text):
                pc = self._org(text, symbols, lineno)
            else:
                pc += self._size(text, lineno)
            if pc > self.address_limit:
                raise AssemblyError("program exceeds address space", lineno)
        pc = origin
        chunks = []
        max_pc = origin
        for lineno, _label, text in records:
            if not text or text.upper().startswith("EQU "):
                continue
            if self._is_org(text):
                pc = self._org(text, symbols, lineno)
                continue
            data = self._encode(text, symbols, pc, lineno)
            chunks.append((pc, lineno, text, data))
            pc += len(data)
            max_pc = max(max_pc, pc)
        program = bytearray(max_pc - origin)
        lines = []
        for address, lineno, text, data in chunks:
            off = address - origin
            program[off : off + len(data)] = data
            lines.append(SourceLine(address, lineno, text, data))
        return AssemblyResult(bytes(program), origin, symbols, tuple(lines))

    @staticmethod
    def _records(source: str):
        for lineno, raw in enumerate(source.splitlines(), 1):
            text = raw.split(";", 1)[0].strip()
            if not text:
                yield lineno, None, ""
                continue
            label = None
            if ":" in text:
                label, text = text.split(":", 1)
                label = label.strip()
                text = text.strip()
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", label):
                    raise AssemblyError(f"invalid label {label}", lineno)
            else:
                m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+(?:EQU|=)\s*(.+)$", text, re.I)
                if m:
                    label, text = m.group(1), "EQU " + m.group(2).strip()
            yield lineno, label, text

    def _is_org(self, text):
        return text.upper().startswith(("ORG ", ".ORG "))

    def _org(self, text, symbols, lineno):
        return self._value(text.split(None, 1)[1], symbols, lineno, self.address_limit - 1)

    def _size(self, text, lineno):
        u = text.upper()
        if u.startswith("DB ") or u.startswith(".DB "):
            return len(self._split(text.split(None, 1)[1]))
        if self.cpu_type == "Intel 8008":
            m = u.split(None, 1)[0]
            info = next((x for x in MCS8_INSTRUCTIONS if x.mnemonic.split()[0] == m), None)
            if info is None or info.mnemonic in {"RESERVED", "UNIMPLEMENTED"}:
                raise AssemblyError(f"unknown instruction {text}", lineno)
            return info.length
        m = u.split(None, 1)[0]
        base = m.rstrip(",")
        extension_names = {info.mnemonic for info in MCS40_EXTENSIONS.values()}
        if self.cpu_type == "Intel 4040" and base in extension_names:
            return 1
        matches = [
            x for x in MCS4_INSTRUCTIONS.values() if x.mnemonic.split()[0].rstrip(",") == base
        ]
        if not matches:
            raise AssemblyError(f"unknown instruction {text}", lineno)
        return 2 if base in {"JCN", "FIM", "ISZ", "JUN", "JMS"} else matches[0].length

    def _encode(self, text, symbols, pc, lineno):
        u = text.upper()
        if u.startswith(("DB ", ".DB ")):
            return bytes(
                self._value(x, symbols, lineno, 0xFF) for x in self._split(text.split(None, 1)[1])
            )
        return (
            self._encode_8008(text, symbols, lineno)
            if self.cpu_type == "Intel 8008"
            else self._encode_mcs4(text, symbols, pc, lineno)
        )

    def _page_branch(self, token, symbols, pc, lineno, mnemonic):
        """Resolve a JCN/ISZ target to its 8-bit page offset.

        A value up to 0FFH is the offset itself.  A larger value is a full
        address and must lie in the page of the instruction that follows (the
        4004 and 4040 branch within that page).
        """
        value = self._value(token, symbols, lineno, self.address_limit - 1)
        if value <= 0xFF:
            return value
        if value >> 8 != (pc + 2) >> 8:
            raise AssemblyError(
                f"{mnemonic} target {value:03X}H is not in the page of the following "
                f"instruction ({(pc + 2) & ~0xFF:03X}H)",
                lineno,
            )
        return value & 0xFF

    def _encode_mcs4(self, text, symbols, pc, lineno):
        parts = text.split(None, 1)
        m = parts[0].upper()
        args = self._split(parts[1]) if len(parts) > 1 else []
        special = {info.mnemonic: op for op, info in MCS40_EXTENSIONS.items()}
        if self.cpu_type == "Intel 4040" and m in special:
            return bytes([special[m]])
        if m in {
            "NOP",
            "WRM",
            "WMP",
            "WRR",
            "WPM",
            "WR0",
            "WR1",
            "WR2",
            "WR3",
            "SBM",
            "RDM",
            "RDR",
            "ADM",
            "RD0",
            "RD1",
            "RD2",
            "RD3",
            "CLB",
            "CLC",
            "IAC",
            "CMC",
            "CMA",
            "RAL",
            "RAR",
            "TCC",
            "DAC",
            "TCS",
            "STC",
            "DAA",
            "KBP",
            "DCL",
        }:
            matches = [op for op, i in MCS4_INSTRUCTIONS.items() if i.mnemonic == m]
            return bytes([matches[0]])
        if m in {"INC", "ADD", "SUB", "LD", "XCH", "BBL", "LDM"}:
            if len(args) != 1:
                raise AssemblyError(f"{m} requires one operand", lineno)
            if m in {"INC", "ADD", "SUB", "LD", "XCH"}:
                v = self._register(args[0], symbols, lineno)
            else:
                v = self._value(args[0].replace("R", "").replace("#", ""), symbols, lineno, 15)
            return bytes(
                [
                    {
                        "INC": 0x60,
                        "ADD": 0x80,
                        "SUB": 0x90,
                        "LD": 0xA0,
                        "XCH": 0xB0,
                        "BBL": 0xC0,
                        "LDM": 0xD0,
                    }[m]
                    | v
                ]
            )
        if m == "FIM":
            if len(args) != 2:
                raise AssemblyError("FIM requires Pn,#byte", lineno)
            p = self._pair(args[0], lineno)
            v = self._value(args[1].replace("#", ""), symbols, lineno, 255)
            return bytes([0x20 | (p << 1), v])
        if m == "SRC":
            return bytes([0x21 | (self._pair(args[0], lineno) << 1)])
        if m in {"FIN", "JIN"}:
            return bytes([(0x30 if m == "FIN" else 0x31) | (self._pair(args[0], lineno) << 1)])
        if m == "JCN":
            if len(args) != 2:
                raise AssemblyError("JCN requires condition,target", lineno)
            return bytes(
                [
                    0x10 | self._value(args[0].replace("#", ""), symbols, lineno, 15),
                    self._page_branch(args[1], symbols, pc, lineno, "JCN"),
                ]
            )
        if m in {"JUN", "JMS"}:
            v = self._value(args[0], symbols, lineno, self.address_limit - 1)
            if v > 0xFFF and v & 0x1000 != pc & 0x1000:
                raise AssemblyError(f"{m} cannot leave the 4 KiB bank of the instruction", lineno)
            v &= 0xFFF
            return bytes([(0x40 if m == "JUN" else 0x50) | ((v >> 8) & 15), v & 255])
        if m == "ISZ":
            if len(args) != 2:
                raise AssemblyError("ISZ requires register,target", lineno)
            r = self._register(args[0], symbols, lineno)
            v = self._page_branch(args[1], symbols, pc, lineno, "ISZ")
            return bytes([0x70 | r, v])
        raise AssemblyError(f"cannot assemble {text}", lineno)

    def _encode_8008(self, text, symbols, lineno):
        parts = text.split(None, 1)
        m = parts[0].upper()
        args = self._split(parts[1]) if len(parts) > 1 else []
        if m == "RST":
            if len(args) != 1:
                raise AssemblyError("RST requires a restart number 0-7", lineno)
            number = self._value(args[0].replace("#", ""), symbols, lineno, 7)
            return bytes([0x05 | (number << 3)])

        # These encodings have multiple opcode values with the same operation.
        # The disassembler appends a zero-based variant selector only when the
        # non-canonical encoding needs to be preserved by a round trip.
        aliases = {
            "HLT": (0x00, 0x01, 0xFF),
            "RET": (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F),
            "JMP": (0x44, 0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C),
            "CAL": (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x76, 0x7E),
        }
        if m in aliases:
            opcodes = aliases[m]
            if m in {"HLT", "RET"}:
                if len(args) > 1:
                    raise AssemblyError(f"{m} accepts at most one opcode variant", lineno)
                variant = self._value(args[0], symbols, lineno, len(opcodes) - 1) if args else 0
                return bytes([opcodes[variant]])
            if len(args) == 2:
                variant = self._value(args[0], symbols, lineno, len(opcodes) - 1)
                target_token = args[1]
            elif len(args) == 1:
                variant = 0
                target_token = args[0]
            else:
                raise AssemblyError(f"{m} requires target or variant,target", lineno)
            target = self._value(target_token, symbols, lineno, 0x3FFF)
            return bytes([opcodes[variant], target & 0xFF, (target >> 8) & 0x3F])

        # Operand-bearing one-byte instructions are represented in the shared
        # instruction table as complete mnemonics (for example ``RST 3`` and
        # ``INC B``), so match the full disassembler spelling first.
        normalized = " ".join([m, *args]).upper()
        for op, info in enumerate(MCS8_INSTRUCTIONS):
            if info.mnemonic in {"UNIMPLEMENTED", "RESERVED"}:
                continue
            if info.mnemonic.upper() == normalized:
                return bytes([op])

        # Immediate-byte instructions have a one-token operand.
        if len(args) == 1:
            for op, info in enumerate(MCS8_INSTRUCTIONS):
                if info.length == 2 and info.mnemonic == m:
                    value = self._value(args[0].replace("#", ""), symbols, lineno, 255)
                    return bytes([op, value])

        # Conditional and canonical JMP/CAL forms carry a 14-bit address.
        if len(args) == 1:
            for op, info in enumerate(MCS8_INSTRUCTIONS):
                if info.length == 3 and info.mnemonic == m:
                    value = self._value(args[0], symbols, lineno, 0x3FFF)
                    return bytes([op, value & 0xFF, (value >> 8) & 0x3F])

        raise AssemblyError(f"cannot assemble {text}", lineno)

    @classmethod
    def _register(cls, token, symbols, lineno):
        """Parse a 4004/4040 index register: ``R0``-``RF`` or a plain 0-15 value."""
        text = token.strip().upper()
        if re.fullmatch(r"R[0-9A-F]", text):
            return int(text[1:], 16)
        return cls._value(text.replace("R", ""), symbols, lineno, 15)

    @staticmethod
    def _pair(value, lineno):
        text = value.strip().upper()
        pair = re.fullmatch(r"P([0-7])", text)
        if pair:
            return int(pair.group(1))
        register = re.fullmatch(r"R([0-9A-F])", text)
        if register:
            index = int(register.group(1), 16)
            if index % 2 == 0:
                return index // 2
        raise AssemblyError(f"invalid register pair {value}", lineno)

    @staticmethod
    def _split(text):
        return [x.strip() for x in text.split(",") if x.strip()]

    @staticmethod
    def _value(token, symbols, lineno, maximum):
        token = token.strip().upper()
        try:
            value = (
                symbols[token]
                if token in symbols
                else (
                    int(token[2:], 16)
                    if token.startswith("0X")
                    else int(token[:-1], 16)
                    if token.endswith("H")
                    else int(token[1:], 16)
                    if token.startswith("$")
                    else int(token, 0)
                )
            )
        except ValueError:
            raise AssemblyError(f"invalid value {token}", lineno)
        if not 0 <= value <= maximum:
            raise AssemblyError(f"value {value:X} exceeds {maximum:X}", lineno)
        return value
