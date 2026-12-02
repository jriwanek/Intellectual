# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .formatting import hex_literal


class _CPUInfo(Protocol):
    def instruction_info(self, opcode: int): ...


@dataclass(frozen=True, slots=True)
class DisassembledInstruction:
    address: int
    bytes_: bytes
    text: str
    length: int


class Intel8008Disassembler:
    """Table-driven 8008 disassembler with optional symbolic labels."""

    def __init__(self, cpu: _CPUInfo, memory: bytearray, address_mask: int = 0x3FFF) -> None:
        self.cpu = cpu
        self.memory = memory
        self.address_mask = address_mask

    def decode(
        self, address: int, symbols: dict[int, str] | None = None
    ) -> DisassembledInstruction:
        address &= self.address_mask
        opcode = self.memory[address]
        info = self.cpu.instruction_info(opcode)
        if info is None:
            return DisassembledInstruction(
                address, bytes([opcode]), f"DB {hex_literal(opcode, 2)}", 1
            )
        data = bytes(self.memory[(address + i) & self.address_mask] for i in range(info.length))
        text = info.mnemonic
        if opcode in (0x01, 0xFF):
            text = f"HLT {1 if opcode == 0x01 else 2}"
        elif opcode in (0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
            text = f"RET {((opcode - 0x07) // 8)}"
        elif opcode in (0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C):
            text = f"JMP {(opcode - 0x44) // 8},"
        elif opcode in (0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x76, 0x7E):
            text = f"CAL {(opcode - 0x46) // 8},"
        if info.mnemonic.startswith(("RST ", "INP ", "OUT ", "INC ", "DEC ")):
            pass
        elif info.length == 2 and info.mnemonic in {
            "ADI",
            "ACI",
            "SUI",
            "SBI",
            "NDI",
            "XRI",
            "ORI",
            "CPI",
            "LAI",
            "LBI",
            "LCI",
            "LDI",
            "LEI",
            "LHI",
            "LLI",
            "LMI",
        }:
            text = f"{info.mnemonic} {hex_literal(data[1], 2)}"
        elif info.length == 3 and info.mnemonic in {
            "JMP",
            "CAL",
            "JFC",
            "JFZ",
            "JFS",
            "JFP",
            "JTC",
            "JTZ",
            "JTS",
            "JTP",
            "CFC",
            "CFZ",
            "CFS",
            "CFP",
            "CTC",
            "CTZ",
            "CTS",
            "CTP",
        }:
            target = data[1] | ((data[2] & 0x3F) << 8)
            operand = symbols.get(target) if symbols else None
            if operand is None:
                operand = hex_literal(target, 4)
            if info.mnemonic in {"JMP", "CAL"} and text.endswith(","):
                text = f"{text}{operand}"
            else:
                text = f"{info.mnemonic} {operand}"
        return DisassembledInstruction(address, data, text, info.length)

    def window(
        self, center: int, before: int = 8, after: int = 8, symbols: dict[int, str] | None = None
    ) -> list[DisassembledInstruction]:
        result: list[DisassembledInstruction] = []
        address = (center - before) & self.address_mask
        count = before + after + 1
        for _ in range(count):
            insn = self.decode(address, symbols)
            result.append(insn)
            address = (address + max(1, insn.length)) & self.address_mask
        return result
