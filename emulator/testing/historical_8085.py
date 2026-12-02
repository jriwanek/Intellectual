# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from emulator.machines.intel8085 import Intel8085Machine


@dataclass(frozen=True)
class Historical8085Program:
    """Metadata for historically distributed 8080/8085 CPU validation media."""

    name: str
    filename: str
    description: str
    expected_output: tuple[str, ...]
    expected_instructions: int | None = None
    expected_cycles: int | None = None


# These historical programs are explicitly 8080/8085-oriented or are commonly
# used as the shared instruction/CPU validation corpus, sourced from:
# https://altairclone.com/downloads/cpu_tests/
HISTORICAL_8085_PROGRAMS = (
    Historical8085Program(
        "Microcosm CPU Diagnostic",
        "TST8080.COM",
        "1980 Microcosm Associates 8080/8085 CPU Diagnostic, normally run as a CP/M COM program.",
        ("MICROCOSM ASSOCIATES 8080/8085 CPU DIAGNOSTIC", "CPU IS OPERATIONAL"),
        651,
        4924,
    ),
    Historical8085Program(
        "Supersoft Diagnostics II",
        "CPUTEST.COM",
        "1981 Supersoft Associates Diagnostics II v1.2 CPU test; "
        "part of the historical 8080/8085 validation corpus.",
        ("DIAGNOSTICS II V1.2 - CPU TEST", "CPU TESTS OK"),
        None,
        255653383,
    ),
    Historical8085Program(
        "8080/8085 CPU Exerciser",
        "8080EXM.COM",
        "Historical 8080/8085 CPU Exerciser by Ian Bartholomew and Frank Cringles.",
        ("8080 instruction exerciser", "Tests complete"),
        None,
        None,
    ),
)


class CPMBDOS8085:
    """Minimal CP/M BDOS compatibility layer for 8085 validation media."""

    def __init__(self, machine: Intel8085Machine, *, warm_boot_address: int = 0x0000) -> None:
        self.machine = machine
        self.warm_boot_address = warm_boot_address & 0xFFFF
        self.output = bytearray()
        self.calls = 0
        self.unsupported_functions: list[int] = []

    def _read_word(self, address: int) -> int:
        lo = self.machine.memory.read(address)
        hi = self.machine.memory.read((address + 1) & 0xFFFF)
        return lo | (hi << 8)

    def _return_from_call(self) -> None:
        cpu = self.machine.cpu
        return_address = self._read_word(cpu.sp)
        cpu.sp = (cpu.sp + 2) & 0xFFFF
        cpu.pc = return_address

    def service(self) -> bool:
        cpu = self.machine.cpu
        if cpu.pc != 0x0005:
            return False

        function = cpu.c
        self.calls += 1
        if function == 0:
            self._return_from_call()
            return True
        if function == 2:
            self.output.append(cpu.e & 0xFF)
            self._return_from_call()
            return True
        if function == 9:
            address = (cpu.d << 8) | cpu.e
            for _ in range(0x10000):
                value = self.machine.memory.read(address)
                address = (address + 1) & 0xFFFF
                if value == ord("$"):
                    break
                self.output.append(value)
            else:
                raise RuntimeError("unterminated CP/M BDOS function 9 string")
            self._return_from_call()
            return True

        self.unsupported_functions.append(function)
        return False


@dataclass(frozen=True)
class Historical8085Result:
    name: str
    output: bytes
    instructions: int
    cycles: int
    halted: bool
    terminated: bool
    unsupported_bdos: tuple[int, ...]

    @property
    def text(self) -> str:
        return self.output.decode("ascii", errors="replace")


def load_com(machine: Intel8085Machine, image: bytes, *, address: int = 0x0100) -> None:
    if address < 0 or address + len(image) > 0x10000:
        raise ValueError("COM image does not fit in 64 KiB memory")
    for offset, value in enumerate(image):
        machine.memory.write(address + offset, value)


def run_com(
    image: bytes,
    *,
    name: str = "8085 COM program",
    clock_hz: int = 3_000_000,
    stack_pointer: int = 0xF000,
    max_instructions: int = 100_000_000,
    stop_predicate: Callable[[Intel8085Machine], bool] | None = None,
) -> Historical8085Result:
    """Execute an 8080/8085 CP/M COM image using the 8085 core."""
    machine = Intel8085Machine.create(clock_hz=clock_hz)
    load_com(machine, image)
    cpu = machine.cpu
    cpu.pc = 0x0100
    cpu.sp = stack_pointer & 0xFFFF
    bdos = CPMBDOS8085(machine)
    instructions = 0
    cycles = 0
    terminated = False

    while instructions < max_instructions:
        if bdos.service():
            continue
        if cpu.pc == 0x0000:
            terminated = True
            break
        if stop_predicate is not None and stop_predicate(machine):
            terminated = True
            break
        cycles += machine.step()
        instructions += 1

    if instructions >= max_instructions:
        raise TimeoutError(f"{name} exceeded {max_instructions} instructions")

    return Historical8085Result(
        name=name,
        output=bytes(bdos.output),
        instructions=instructions,
        cycles=cycles,
        halted=cpu.halted,
        terminated=terminated,
        unsupported_bdos=tuple(bdos.unsupported_functions),
    )


def run_historical_directory(
    directory: str | Path,
    *,
    max_instructions: int = 100_000_000,
) -> dict[str, Historical8085Result]:
    root = Path(directory)
    results: dict[str, Historical8085Result] = {}
    for program in HISTORICAL_8085_PROGRAMS:
        path = root / program.filename
        if not path.is_file():
            continue
        results[program.filename] = run_com(
            path.read_bytes(),
            name=program.name,
            max_instructions=max_instructions,
        )
    return results
