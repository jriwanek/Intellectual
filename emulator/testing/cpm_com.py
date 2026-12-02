# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Shared CP/M COM runner for the 8080 and 8085 historical validation harnesses.

The historical CPU test programs are CP/M ``.COM`` images. This module runs them on any
MCS-80 machine with a minimal BDOS and adds what long runs need:

* a partial result when the instruction limit is hit (``CPMInstructionLimit.result``),
* an optional progress callback and live console-output streaming,
* optional T-state accounting from the CPU's instruction timing table, and
* checkpoint/resume, so a run that needs billions of instructions can be split across
  sessions. Checkpoints are plain JSON (no pickle), written atomically.

The BDOS layer is intentionally outside the production machine model: it represents the CP/M
environment around a ``.COM`` program rather than pretending CP/M is an 8080 peripheral.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, TypedDict

CHECKPOINT_FORMAT = "intellectual-cpm-checkpoint"
CHECKPOINT_VERSION = 1


class CPMBDOS:
    """Minimal CP/M BDOS compatibility layer used by the historical tests.

    Only functions exercised by the CPU validation programs are implemented:
    function 0 (warm boot), function 2 (console output), and function 9
    (dollar-terminated string output).
    """

    def __init__(
        self,
        machine: Any,
        *,
        warm_boot_address: int = 0x0000,
        on_output: Callable[[bytes], None] | None = None,
    ) -> None:
        self.machine = machine
        self.warm_boot_address = warm_boot_address & 0xFFFF
        self.output = bytearray()
        self.calls = 0
        self.unsupported_functions: list[int] = []
        self.on_output = on_output

    def _read_word(self, address: int) -> int:
        lo = self.machine.memory.read(address)
        hi = self.machine.memory.read((address + 1) & 0xFFFF)
        return lo | (hi << 8)

    def _return_from_call(self) -> None:
        cpu = self.machine.cpu
        return_address = self._read_word(cpu.sp)
        cpu.sp = (cpu.sp + 2) & 0xFFFF
        cpu.pc = return_address

    def _emit(self, data: bytes) -> None:
        self.output.extend(data)
        if self.on_output is not None and data:
            self.on_output(data)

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
            self._emit(bytes([cpu.e & 0xFF]))
            self._return_from_call()
            return True
        if function == 9:
            address = (cpu.d << 8) | cpu.e
            text = bytearray()
            for _ in range(0x10000):
                value = self.machine.memory.read(address)
                address = (address + 1) & 0xFFFF
                if value == ord("$"):
                    break
                text.append(value)
            else:
                raise RuntimeError("unterminated CP/M BDOS function 9 string")
            self._emit(bytes(text))
            self._return_from_call()
            return True

        self.unsupported_functions.append(function)
        return False


@dataclass(frozen=True)
class CPMResult:
    """Outcome of a CP/M COM run (complete, or partial when ``limit_reached``)."""

    name: str
    output: bytes
    instructions: int
    cycles: int
    halted: bool
    terminated: bool
    unsupported_bdos: tuple[int, ...]
    limit_reached: bool = False
    t_states: int | None = None

    @property
    def text(self) -> str:
        return self.output.decode("ascii", errors="replace")


class CPMInstructionLimit(TimeoutError):
    """Raised when a run exceeds its instruction limit; ``result`` holds the partial run."""

    def __init__(self, message: str, result: CPMResult) -> None:
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class CPMProgress:
    """Snapshot passed to a progress callback."""

    instructions: int
    pc: int
    output_bytes: int
    t_states: int | None
    elapsed_seconds: float
    cycles: int = 0  # the CPU's own cycle count: T-states for the Z80, instructions on MCS-80

    @property
    def instructions_per_second(self) -> float:
        return self.instructions / self.elapsed_seconds if self.elapsed_seconds > 0 else 0.0


class CPMRunOptions(TypedDict, total=False):
    """Keyword options shared by the ``run_com`` wrappers (see ``run_com_image``)."""

    stack_pointer: int
    max_instructions: int
    stop_predicate: Callable[[Any], bool] | None
    raise_on_limit: bool
    progress: Callable[[CPMProgress], None] | None
    progress_interval: int
    count_t_states: bool
    on_output: Callable[[bytes], None] | None
    checkpoint_path: str | Path | None
    checkpoint_every: int | None
    resume: bool


def load_com(machine: Any, image: bytes, *, address: int = 0x0100) -> None:
    """Load a CP/M COM image into the machine's conventional 0100h origin."""
    if address < 0 or address + len(image) > 0x10000:
        raise ValueError("COM image does not fit in 64 KiB memory")
    for offset, value in enumerate(image):
        machine.memory.write(address + offset, value)


def _encode(value: Any) -> Any:
    """Make machine state JSON-safe (bytes become tagged base64)."""
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes__": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, dict):
        return {str(key): _encode(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__bytes__"}:
            return base64.b64decode(value["__bytes__"])
        return {key: _decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode(item) for item in value]
    return value


class CPMRun:
    """A resumable execution of one CP/M COM image on an MCS-80 machine."""

    def __init__(
        self,
        machine: Any,
        image: bytes,
        *,
        name: str = "CP/M COM program",
        stack_pointer: int = 0xF000,
        count_t_states: bool = False,
        on_output: Callable[[bytes], None] | None = None,
    ) -> None:
        self.machine = machine
        self.name = name
        self.image_sha256 = hashlib.sha256(image).hexdigest()
        load_com(machine, image)
        machine.cpu.pc = 0x0100
        machine.cpu.sp = stack_pointer & 0xFFFF
        self.bdos = CPMBDOS(machine, on_output=on_output)
        self.instructions = 0
        self.cycles = 0
        self.terminated = False
        self.t_states: int | None = 0 if count_t_states else None
        self._elapsed = 0.0
        # Per-opcode T-states, computed once: fixed counts, and (taken, not taken, length)
        # for the conditional instructions whose count depends on the branch outcome.
        self._fixed_states = [0] * 256
        self._conditional_states: dict[int, tuple[int, int, int]] = {}
        if count_t_states:
            cpu = machine.cpu
            if not hasattr(cpu, "instruction_timing"):
                raise ValueError(
                    f"{type(cpu).__name__} has no instruction timing table to count T-states "
                    "from; for the Z80 the cycles field already counts T-states"
                )
            for opcode in range(256):
                timing = cpu.instruction_timing(opcode)
                if timing.conditional:
                    length = 3 if (opcode & 0xC7) in (0xC2, 0xC4) else 1
                    self._conditional_states[opcode] = (
                        cpu.instruction_timing(opcode, taken=True).states,
                        cpu.instruction_timing(opcode, taken=False).states,
                        length,
                    )
                else:
                    self._fixed_states[opcode] = timing.states

    def advance(
        self,
        max_instructions: int,
        *,
        stop_predicate: Callable[[Any], bool] | None = None,
        progress: Callable[[CPMProgress], None] | None = None,
        progress_interval: int = 1_000_000,
    ) -> bool:
        """Run until the program ends, ``stop_predicate`` fires, or the total reaches the limit.

        ``max_instructions`` is a limit on the *total* instruction count, so repeated calls
        with a growing limit run a program in slices. Returns ``True`` when the run is
        finished and ``False`` when the limit stopped it first.
        """
        machine = self.machine
        cpu = machine.cpu
        service = self.bdos.service
        step = machine.step
        peek = machine.memory.peek
        fixed_states = self._fixed_states
        conditional_states = self._conditional_states
        instructions = self.instructions
        cycles = self.cycles
        t_states = self.t_states
        next_report = instructions + progress_interval
        started = time.monotonic()
        base_elapsed = self._elapsed
        finished = self.terminated

        while not finished and instructions < max_instructions:
            if service():
                continue
            if cpu.pc == 0x0000:
                finished = True
                break
            if stop_predicate is not None and stop_predicate(machine):
                finished = True
                break
            if t_states is not None:
                start = cpu.pc
                opcode = peek(start)
                cycles += step()
                conditional = conditional_states.get(opcode)
                if conditional is None:
                    t_states += fixed_states[opcode]
                else:
                    taken_states, skipped_states, length = conditional
                    taken = cpu.pc != ((start + length) & 0xFFFF)
                    t_states += taken_states if taken else skipped_states
            else:
                cycles += step()
            instructions += 1
            if progress is not None and instructions >= next_report:
                next_report = instructions + progress_interval
                self.instructions, self.cycles, self.t_states = instructions, cycles, t_states
                progress(
                    CPMProgress(
                        instructions,
                        cpu.pc,
                        len(self.bdos.output),
                        t_states,
                        base_elapsed + time.monotonic() - started,
                        cycles,
                    )
                )

        if not finished and cpu.pc == 0x0000:
            finished = True  # the limit landed exactly on the warm boot
        self.instructions, self.cycles, self.t_states = instructions, cycles, t_states
        self.terminated = finished
        self._elapsed = base_elapsed + time.monotonic() - started
        return finished

    def result(self, *, limit_reached: bool = False) -> CPMResult:
        cpu = self.machine.cpu
        return CPMResult(
            name=self.name,
            output=bytes(self.bdos.output),
            instructions=self.instructions,
            cycles=self.cycles,
            halted=cpu.halted,
            terminated=self.terminated,
            unsupported_bdos=tuple(self.bdos.unsupported_functions),
            limit_reached=limit_reached,
            t_states=self.t_states,
        )

    def save_checkpoint(self, path: str | Path) -> None:
        """Write the run to ``path`` as JSON, replacing any earlier checkpoint atomically."""
        document = {
            "format": CHECKPOINT_FORMAT,
            "version": CHECKPOINT_VERSION,
            "name": self.name,
            "image_sha256": self.image_sha256,
            "machine_class": type(self.machine).__name__,
            "instructions": self.instructions,
            "cycles": self.cycles,
            "t_states": self.t_states,
            "terminated": self.terminated,
            "bdos": {
                "calls": self.bdos.calls,
                "output": _encode(bytes(self.bdos.output)),
                "unsupported": list(self.bdos.unsupported_functions),
            },
            "machine": _encode(self.machine.save_state()),
        }
        target = Path(path)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(json.dumps(document), encoding="utf-8")
        os.replace(temporary, target)

    def load_checkpoint(self, path: str | Path) -> None:
        """Restore a checkpoint made for the same program on the same kind of machine."""
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        if document.get("format") != CHECKPOINT_FORMAT:
            raise ValueError(f"{path} is not an Intellectual CP/M checkpoint")
        if document.get("version") != CHECKPOINT_VERSION:
            raise ValueError(f"unsupported checkpoint version: {document.get('version')}")
        if document["image_sha256"] != self.image_sha256:
            raise ValueError("checkpoint was made for a different program image")
        if document["machine_class"] != type(self.machine).__name__:
            raise ValueError(
                f"checkpoint is for {document['machine_class']}, not {type(self.machine).__name__}"
            )
        if (document["t_states"] is None) != (self.t_states is None):
            raise ValueError("checkpoint and run disagree about T-state counting")
        self.machine.load_state(_decode(document["machine"]))
        self.instructions = document["instructions"]
        self.cycles = document["cycles"]
        self.t_states = document["t_states"]
        self.terminated = document["terminated"]
        self.bdos.calls = document["bdos"]["calls"]
        self.bdos.output = bytearray(_decode(document["bdos"]["output"]))
        self.bdos.unsupported_functions = list(document["bdos"]["unsupported"])


def run_com_image(
    machine: Any,
    image: bytes,
    *,
    name: str = "CP/M COM program",
    stack_pointer: int = 0xF000,
    max_instructions: int = 100_000_000,
    stop_predicate: Callable[[Any], bool] | None = None,
    raise_on_limit: bool = True,
    progress: Callable[[CPMProgress], None] | None = None,
    progress_interval: int = 1_000_000,
    count_t_states: bool = False,
    on_output: Callable[[bytes], None] | None = None,
    checkpoint_path: str | Path | None = None,
    checkpoint_every: int | None = None,
    resume: bool = False,
) -> CPMResult:
    """Run a COM image on ``machine`` and return its result.

    When the instruction limit is reached first, ``CPMInstructionLimit`` is raised (it is a
    ``TimeoutError`` and carries the partial result) unless ``raise_on_limit`` is false, in
    which case the partial result is returned with ``limit_reached`` set. With
    ``checkpoint_path`` and ``checkpoint_every`` the run is saved every that many
    instructions and again when it stops; ``resume`` continues from an existing checkpoint.
    """
    run = CPMRun(
        machine,
        image,
        name=name,
        stack_pointer=stack_pointer,
        count_t_states=count_t_states,
        on_output=on_output,
    )
    if resume and checkpoint_path is not None and Path(checkpoint_path).is_file():
        run.load_checkpoint(checkpoint_path)
    while True:
        slice_limit = max_instructions
        if checkpoint_path is not None and checkpoint_every:
            slice_limit = min(max_instructions, run.instructions + checkpoint_every)
        finished = run.advance(
            slice_limit,
            stop_predicate=stop_predicate,
            progress=progress,
            progress_interval=progress_interval,
        )
        if checkpoint_path is not None:
            run.save_checkpoint(checkpoint_path)
        if finished or run.instructions >= max_instructions:
            break

    if not run.terminated:
        result = run.result(limit_reached=True)
        if raise_on_limit:
            raise CPMInstructionLimit(f"{name} exceeded {max_instructions} instructions", result)
        return result
    return run.result()
