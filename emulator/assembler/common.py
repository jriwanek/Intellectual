# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Shared machinery for the table-driven 8080, 8085 and Z80 assemblers.

Provides the source parser, the expression evaluator, the directives (ORG, EQU,
DB, DW, DS, END) and the two-pass driver.  A concrete assembler supplies the
instruction forms by implementing :meth:`TableAssembler.encode`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .core import AssemblyError, AssemblyResult, SourceLine

_SYMBOL = r"[A-Za-z_.?@][A-Za-z0-9_.?@]*"
_LABEL = re.compile(rf"^\s*({_SYMBOL})\s*:\s*(.*)$")
_EQU = re.compile(rf"^\s*({_SYMBOL})\s+(?:EQU|=|SET)\s*(.+)$", re.IGNORECASE)
_NUMBER = re.compile(
    r"0[xX][0-9A-Fa-f]+|0[bB][01]+|\$[0-9A-Fa-f]+|[0-9][0-9A-Fa-f]*[Hh]|[01]+[Bb]|"
    r"[0-7]+[OoQq]|[0-9]+|'(?:[^'\\]|\\.)'"
)
_TOKEN = re.compile(rf"\s*({_NUMBER.pattern}|{_SYMBOL}|<<|>>|[-+*/%&|^~()$])")


def _opens_quote(text: str, index: int) -> bool:
    """True if the character at *index* starts a quoted string.

    An apostrophe directly after a letter or digit is part of a name (the Z80
    register ``AF'``), not the start of a character constant.
    """
    char = text[index]
    if char == '"':
        return True
    return char == "'" and not (index > 0 and text[index - 1].isalnum())


def strip_comment(line: str) -> str:
    """Remove a trailing ``;`` comment, ignoring semicolons inside quotes."""
    quote = None
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = None
        elif _opens_quote(line, index):
            quote = char
        elif char == ";":
            return line[:index]
    return line


def split_operands(text: str) -> list[str]:
    """Split on commas that are not inside quotes or parentheses."""
    parts: list[str] = []
    depth = 0
    quote = None
    current: list[str] = []
    for index, char in enumerate(text):
        if quote:
            current.append(char)
            if char == quote:
                quote = None
        elif _opens_quote(text, index):
            quote = char
            current.append(char)
        elif char == "(":
            depth += 1
            current.append(char)
        elif char == ")":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    tail = "".join(current).strip()
    if tail or parts:
        parts.append(tail)
    return parts


class Unresolved(Exception):
    """Raised by the evaluator for a symbol that is not defined (yet)."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class ExpressionEvaluator:
    """Recursive-descent evaluator for assembler expressions."""

    def __init__(self, symbols: dict[str, int], pc: int) -> None:
        self.symbols = symbols
        self.pc = pc

    def evaluate(self, text: str) -> int:
        self.tokens = self._tokenize(text)
        self.index = 0
        if not self.tokens:
            raise ValueError("empty expression")
        value = self._or()
        if self.index != len(self.tokens):
            raise ValueError(f"unexpected {self.tokens[self.index]!r}")
        return value

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        tokens = []
        position = 0
        text = text.strip()
        while position < len(text):
            match = _TOKEN.match(text, position)
            if not match:
                raise ValueError(f"cannot parse {text[position:]!r}")
            tokens.append(match.group(1))
            position = match.end()
        return tokens

    def _peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _take(self) -> str:
        token = self.tokens[self.index]
        self.index += 1
        return token

    def _binary(self, operators: dict[str, Callable[[int, int], int]], operand) -> int:
        value = operand()
        while self._peek() in operators:
            operator = self._take()
            value = operators[operator](value, operand())
        return value

    def _or(self) -> int:
        return self._binary({"|": lambda a, b: a | b, "^": lambda a, b: a ^ b}, self._and)

    def _and(self) -> int:
        return self._binary({"&": lambda a, b: a & b}, self._shift)

    def _shift(self) -> int:
        return self._binary({"<<": lambda a, b: a << b, ">>": lambda a, b: a >> b}, self._sum)

    def _sum(self) -> int:
        return self._binary({"+": lambda a, b: a + b, "-": lambda a, b: a - b}, self._product)

    def _product(self) -> int:
        def divide(a: int, b: int) -> int:
            if b == 0:
                raise ValueError("division by zero")
            return a // b if (a >= 0) == (b >= 0) else -(abs(a) // abs(b))

        def modulo(a: int, b: int) -> int:
            if b == 0:
                raise ValueError("division by zero")
            return a % b

        return self._binary({"*": lambda a, b: a * b, "/": divide, "%": modulo}, self._unary)

    def _unary(self) -> int:
        token = self._peek()
        if token is None:
            raise ValueError("incomplete expression")
        if token in ("+", "-", "~"):
            self._take()
            value = self._unary()
            return {"+": value, "-": -value, "~": ~value}[token]
        if token.upper() in ("HIGH", "LOW"):
            self._take()
            value = self._unary()
            return (value >> 8) & 0xFF if token.upper() == "HIGH" else value & 0xFF
        return self._primary()

    def _primary(self) -> int:
        token = self._take()
        if token == "(":
            value = self._or()
            if self._peek() != ")":
                raise ValueError("missing )")
            self._take()
            return value
        if token == "$" and not (self._peek() or "").isalnum():
            return self.pc
        if token[0] == "'":
            body = token[1:-1]
            return ord(body[-1] if body.startswith("\\") and len(body) == 2 else body)
        number = self._number(token)
        if number is not None:
            return number
        if re.fullmatch(_SYMBOL, token):
            key = token.upper()
            if key not in self.symbols:
                raise Unresolved(key)
            return self.symbols[key]
        raise ValueError(f"unexpected {token!r}")

    @staticmethod
    def _number(token: str) -> int | None:
        text = token.upper()
        try:
            if text.startswith("0X"):
                return int(text[2:], 16)
            if text.startswith("0B") and re.fullmatch(r"0B[01]+", text):
                return int(text[2:], 2)
            if text.startswith("$") and len(text) > 1:
                return int(text[1:], 16)
            if re.fullmatch(r"[0-9][0-9A-F]*H", text):
                return int(text[:-1], 16)
            if re.fullmatch(r"[01]+B", text):
                return int(text[:-1], 2)
            if re.fullmatch(r"[0-7]+[OQ]", text):
                return int(text[:-1], 8)
            if text.isdigit():
                return int(text)
        except ValueError:
            return None
        return None


@dataclass(frozen=True, slots=True)
class Statement:
    line: int
    label: str | None
    text: str


class TableAssembler:
    """Two-pass assembler driver; subclasses supply :meth:`encode`."""

    cpu_type = ""
    address_limit = 0x10000

    # -- to be provided by subclasses -------------------------------------------------
    def encode(self, mnemonic: str, operands: list[str], context: Context) -> bytes:
        raise NotImplementedError

    # -- driver -----------------------------------------------------------------------
    def assemble(self, source: str, origin: int = 0) -> AssemblyResult:
        if not 0 <= origin < self.address_limit:
            raise AssemblyError(f"origin {origin:04X} is outside address space")
        statements = list(self._statements(source))
        symbols = self._first_pass(statements, origin)
        chunks: list[tuple[int, int, str, bytes]] = []
        pc = origin
        for statement in statements:
            text = statement.text
            if not text or self._is_equ(text):
                continue
            keyword, _, rest = text.partition(" ")
            key = keyword.upper()
            if key in ("ORG", ".ORG"):
                pc = self._expression(rest, symbols, pc, statement.line)
                self._check_address(pc, statement.line)
                continue
            if key in ("END", ".END"):
                break
            data = self._encode(text, symbols, pc, statement.line, final=True)
            chunks.append((pc, statement.line, text, data))
            pc += len(data)
            self._check_end(pc, statement.line)
        top = max((a + len(d) for a, _, _, d in chunks), default=origin)
        program = bytearray(max(top - origin, 0))
        lines = []
        for address, line, text, data in chunks:
            program[address - origin : address - origin + len(data)] = data
            lines.append(SourceLine(address, line, text, data))
        return AssemblyResult(bytes(program), origin, dict(symbols), tuple(lines))

    def _first_pass(self, statements: list[Statement], origin: int) -> dict[str, int]:
        symbols: dict[str, int] = {}
        pc = origin
        for statement in statements:
            text = statement.text
            if statement.label and not self._is_equ(text):
                self._define(symbols, statement.label, pc, statement.line)
            if not text:
                continue
            if self._is_equ(text):
                value = self._expression(text.partition(" ")[2], symbols, pc, statement.line)
                self._define(symbols, statement.label or "", value, statement.line)
                continue
            keyword, _, rest = text.partition(" ")
            key = keyword.upper()
            if key in ("ORG", ".ORG"):
                pc = self._expression(rest, symbols, pc, statement.line)
                self._check_address(pc, statement.line)
            elif key in ("END", ".END"):
                break
            else:
                pc += len(self._encode(text, symbols, pc, statement.line, final=False))
                self._check_end(pc, statement.line)
        return symbols

    def _statements(self, source: str) -> Iterator[Statement]:
        for number, raw in enumerate(source.splitlines(), 1):
            text = strip_comment(raw).strip()
            if not text:
                yield Statement(number, None, "")
                continue
            label = None
            match = _LABEL.match(text)
            if match:
                label, text = match.group(1), match.group(2).strip()
            else:
                equ = _EQU.match(text)
                if equ:
                    label, text = equ.group(1), "EQU " + equ.group(2).strip()
            yield Statement(number, label, text)

    @staticmethod
    def _is_equ(text: str) -> bool:
        return text.upper().startswith("EQU ")

    @staticmethod
    def _define(symbols: dict[str, int], name: str, value: int, line: int) -> None:
        key = name.upper()
        if key in symbols:
            raise AssemblyError(f"duplicate label {name}", line)
        symbols[key] = value

    def _check_address(self, address: int, line: int) -> None:
        if not 0 <= address < self.address_limit:
            raise AssemblyError(f"address {address:04X} is outside the address space", line)

    def _check_end(self, pc: int, line: int) -> None:
        if pc > self.address_limit:
            raise AssemblyError("program exceeds address space", line)

    def _expression(
        self, text: str, symbols: dict[str, int], pc: int, line: int, *, final: bool = True
    ) -> int:
        try:
            return ExpressionEvaluator(symbols, pc).evaluate(text)
        except Unresolved as error:
            if final:
                raise AssemblyError(f"undefined symbol {error.name}", line) from None
            raise
        except ValueError as error:
            raise AssemblyError(f"{error} in {text!r}", line) from None

    def _encode(
        self, text: str, symbols: dict[str, int], pc: int, line: int, *, final: bool
    ) -> bytes:
        keyword, _, rest = text.partition(" ")
        mnemonic = keyword.upper()
        operands = split_operands(rest) if rest.strip() else []
        context = Context(self, symbols, pc, line, final)
        if mnemonic in ("DB", ".DB", "DEFB", "DEFM"):
            return context.data_bytes(operands)
        if mnemonic in ("DW", ".DW", "DEFW"):
            return context.data_words(operands)
        if mnemonic in ("DS", ".DS", "DEFS"):
            return context.reserve(operands)
        try:
            return self.encode(mnemonic, operands, context)
        except AssemblyError:
            raise
        except Unresolved:
            raise
        except ValueError as error:
            raise AssemblyError(str(error), line) from None


class Context:
    """Per-statement helper handed to :meth:`TableAssembler.encode`."""

    def __init__(
        self, assembler: TableAssembler, symbols: dict[str, int], pc: int, line: int, final: bool
    ) -> None:
        self.assembler = assembler
        self.symbols = symbols
        self.pc = pc
        self.line = line
        self.final = final

    def error(self, message: str) -> AssemblyError:
        return AssemblyError(message, self.line)

    def value(self, text: str) -> int:
        """Evaluate an expression; an undefined symbol is 0 until the final pass."""
        try:
            return self.assembler._expression(
                text, self.symbols, self.pc, self.line, final=self.final
            )
        except Unresolved:
            return 0

    def byte(self, text: str) -> int:
        value = self.value(text)
        if self.final and not -128 <= value <= 255:
            raise self.error(f"value {value} does not fit in 8 bits")
        return value & 0xFF

    def word(self, text: str) -> int:
        value = self.value(text)
        if self.final and not -32768 <= value <= 0xFFFF:
            raise self.error(f"value {value} does not fit in 16 bits")
        return value & 0xFFFF

    def data_bytes(self, operands: list[str]) -> bytes:
        out = bytearray()
        for operand in operands:
            if len(operand) >= 2 and operand[0] == operand[-1] and operand[0] in "'\"" and (
                len(operand) != 3 or operand[0] == '"'
            ):
                out += operand[1:-1].encode("latin-1")
            else:
                out.append(self.byte(operand))
        return bytes(out)

    def data_words(self, operands: list[str]) -> bytes:
        out = bytearray()
        for operand in operands:
            value = self.word(operand)
            out += bytes((value & 0xFF, value >> 8))
        return bytes(out)

    def reserve(self, operands: list[str]) -> bytes:
        if not operands:
            raise self.error("DS requires a size")
        size = self.value(operands[0])
        if size < 0 or size > 0x10000:
            raise self.error(f"invalid DS size {size}")
        fill = self.byte(operands[1]) if len(operands) > 1 else 0
        return bytes([fill]) * size
