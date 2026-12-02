# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from emulator.machines.intel8080 import Intel8080Machine


@dataclass(frozen=True)
class Historical8080Program:
    """Metadata for a historically distributed 8080 validation program."""

    name: str
    filename: str
    description: str
    expected_output: tuple[str, ...]
    expected_instructions: int | None = None
    expected_cycles: int | None = None


# Historical CP/M CPU validation binaries sourced from:
# https://altairclone.com/downloads/cpu_tests/
HISTORICAL_8080_PROGRAMS = (
    Historical8080Program(
        "Microcosm CPU Diagnostic",
        "TST8080.COM",
        "1980 Microcosm Associates 8080/8085 CPU Diagnostic, normally run as a CP/M COM program.",
        ("MICROCOSM ASSOCIATES 8080/8085 CPU DIAGNOSTIC", "CPU IS OPERATIONAL"),
        651,
        4924,
    ),
    Historical8080Program(
        "8080 Preliminary Tests",
        "8080PRE.COM",
        "Frank Cringle's preliminary 8080 instruction test distributed as a CP/M COM program.",
        ("8080 Preliminary tests complete",),
        1061,
        7817,
    ),
    Historical8080Program(
        "Supersoft Diagnostics II",
        "CPUTEST.COM",
        "1981 Supersoft Associates Diagnostics II v1.2 CPU test.",
        ("DIAGNOSTICS II V1.2 - CPU TEST", "CPU TESTS OK"),
        None,
        255653383,
    ),
    Historical8080Program(
        "8080 Instruction Exerciser",
        "8080EXM.COM",
        "Frank Cringle / Ian Bartholomew 8080 instruction exerciser.",
        ("8080 instruction exerciser", "Tests complete"),
        None,
        None,
    ),
)


class CPMBDOS:
    """Minimal CP/M BDOS compatibility layer used by the historical tests.

    Only functions exercised by the CPU validation programs are implemented:
    function 0 (warm boot), function 2 (console output), and function 9
    (dollar-terminated string output). The layer is intentionally outside the
    emulator's production machine model: it represents the CP/M environment
    around a .COM program rather than pretending CP/M is an 8080 peripheral.
    """

    def __init__(self, machine: Intel8080Machine, *, warm_boot_address: int = 0x0000) -> None:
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
        """Service BDOS when execution has reached CP/M's conventional 0005h.

        Returns ``True`` when the call was handled. The CPU has already
        executed the CALL instruction, so this method consumes its return
        address and resumes the COM program after the call.
        """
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
class Historical8080Result:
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


def load_com(machine: Intel8080Machine, image: bytes, *, address: int = 0x0100) -> None:
    """Load a CP/M COM image into the machine's conventional 0100h origin."""
    if address < 0 or address + len(image) > 0x10000:
        raise ValueError("COM image does not fit in 64 KiB memory")
    for offset, value in enumerate(image):
        machine.memory.write(address + offset, value)


def run_com(
    image: bytes,
    *,
    name: str = "8080 COM program",
    clock_hz: int = 2_000_000,
    stack_pointer: int = 0xF000,
    max_instructions: int = 100_000_000,
    stop_predicate: Callable[[Intel8080Machine], bool] | None = None,
) -> Historical8080Result:
    """Execute a CP/M COM image with the minimal BDOS environment."""
    machine = Intel8080Machine.create(clock_hz=clock_hz)
    load_com(machine, image)
    cpu = machine.cpu
    cpu.pc = 0x0100
    cpu.sp = stack_pointer & 0xFFFF
    bdos = CPMBDOS(machine)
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

    return Historical8080Result(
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
) -> dict[str, Historical8080Result]:
    """Run all available historical 8080 test binaries in a directory."""
    root = Path(directory)
    results: dict[str, Historical8080Result] = {}
    for program in HISTORICAL_8080_PROGRAMS:
        path = root / program.filename
        if not path.is_file():
            continue
        results[program.filename] = run_com(
            path.read_bytes(),
            name=program.name,
            max_instructions=max_instructions,
        )
    return results
