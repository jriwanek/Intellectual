#!/usr/bin/env python3
# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Run a historical CP/M COM program (CPUTEST, 8080EXM, ...) with progress and checkpoints.

Examples::

    python scripts/run_com.py cpu_tests/TST8080.COM --t-states
    python scripts/run_com.py cpu_tests/CPUTEST.COM --checkpoint cputest.json --resume \\
        --time-limit 280        # repeat the same command until it prints DONE

Exit status: 0 when the program finished without printing a failure marker (and, for a known
historical program, printed its expected output), 1 when it reported a failure or the expected
output is missing, and 3 when it stopped at the time or
instruction limit (a checkpoint was written if requested; run the same command again).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine
from emulator.machines.z80 import Z80CPMMachine
from emulator.testing.cpm_com import CPMProgress, CPMRun
from emulator.testing.historical_8080 import HISTORICAL_8080_PROGRAMS
from emulator.testing.historical_z80 import HISTORICAL_Z80_PROGRAMS

FAILED = 1
STOPPED = 3
# Text the exercisers and diagnostics print when a check fails (8080EXM/ZEXALL: "ERROR ****",
# CPUTEST: "CPU FAILED"). Any of it makes the run fail, whether or not the program is known.
FAILURE_MARKERS = ("ERROR", "FAILED")


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("program", type=Path, help="CP/M .COM image to run")
    parser.add_argument("--cpu", choices=("8080", "8085", "z80"), default="8080")
    parser.add_argument("--max-instructions", type=int, default=100_000_000_000)
    parser.add_argument("--time-limit", type=float, help="stop after this many seconds")
    parser.add_argument("--t-states", action="store_true", help="count T-states from the table")
    parser.add_argument("--progress", type=int, default=5_000_000, metavar="N",
                        help="report every N instructions (0 disables)")
    parser.add_argument("--checkpoint", type=Path, help="checkpoint file to write")
    parser.add_argument("--checkpoint-every", type=int, default=20_000_000, metavar="N")
    parser.add_argument("--resume", action="store_true", help="continue from --checkpoint")
    args = parser.parse_args(argv)
    if args.cpu == "z80" and args.t_states:
        parser.error("--t-states is for the 8080/8085; the Z80 core already counts T-states")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    image = args.program.read_bytes()
    if args.cpu == "8085":
        machine = Intel8085Machine.create(clock_hz=3_000_000)
    elif args.cpu == "z80":
        machine = Z80CPMMachine.create(clock_hz=4_000_000)
    else:
        machine = Intel8080Machine.create(clock_hz=2_000_000)
    z80 = args.cpu == "z80"

    def stream(data: bytes) -> None:
        sys.stdout.write(data.decode("ascii", errors="replace"))
        sys.stdout.flush()

    def report(progress: CPMProgress) -> None:
        rate = progress.instructions_per_second
        t_states = progress.cycles if z80 else progress.t_states
        extra = f", {t_states:,} T-states" if t_states is not None else ""
        print(
            f"[{progress.instructions:,} instructions{extra}, pc={progress.pc:04X}, "
            f"{rate:,.0f}/s]",
            file=sys.stderr,
            flush=True,
        )

    run = CPMRun(
        machine,
        image,
        name=args.program.name,
        count_t_states=args.t_states,
        on_output=stream,
    )
    if args.resume and args.checkpoint is not None and args.checkpoint.is_file():
        run.load_checkpoint(args.checkpoint)
        print(f"[resumed at {run.instructions:,} instructions]", file=sys.stderr)
    deadline = time.monotonic() + args.time_limit if args.time_limit else None
    last_saved = run.instructions
    slice_size = min(args.checkpoint_every, 1_000_000) if args.checkpoint else 1_000_000

    while not run.terminated and run.instructions < args.max_instructions:
        run.advance(
            min(args.max_instructions, run.instructions + slice_size),
            progress=report if args.progress else None,
            progress_interval=args.progress or 1_000_000,
        )
        if args.checkpoint and run.instructions - last_saved >= args.checkpoint_every:
            run.save_checkpoint(args.checkpoint)
            last_saved = run.instructions
        if deadline is not None and time.monotonic() >= deadline:
            break
    if args.checkpoint:
        run.save_checkpoint(args.checkpoint)

    result = run.result(limit_reached=not run.terminated)
    counted = result.cycles if z80 else result.t_states
    t_states = f", {counted:,} T-states" if counted is not None else ""
    if not result.terminated:
        print(f"\nSTOPPED after {result.instructions:,} instructions{t_states}", file=sys.stderr)
        return STOPPED
    print(f"\nDONE after {result.instructions:,} instructions{t_states}", file=sys.stderr)
    failures = [marker for marker in FAILURE_MARKERS if marker in result.text]
    if failures:
        print(f"FAILED: the program reported {failures}", file=sys.stderr)
        return FAILED
    programs = (*HISTORICAL_8080_PROGRAMS, *HISTORICAL_Z80_PROGRAMS)
    known = {p.filename.upper(): p for p in programs}.get(args.program.name.upper())
    if known is not None:
        missing = [text for text in known.expected_output if text not in result.text]
        print(
            "expected output:",
            "present" if not missing else f"MISSING {missing}",
            file=sys.stderr,
        )
        if missing:
            return FAILED
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
