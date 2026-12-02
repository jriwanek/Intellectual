# Z80 CPU family

## Current status

The Z80 family is implemented as a **CPU core**. The Z80, Z80A, Z80B and Z80H
share one implementation, with the documented clock grade kept as explicit
model metadata. There is no Z80 machine class yet. The workbench runs the core
in a generic machine with 64 KiB of RAM, and the core has an assembler and a
disassembler built on one instruction table
(`emulator/cpu/zilogz80/instructions.py`). Bus access goes through the `Z80Bus`
protocol (`read_program`, `peek_program`, `write_program`, `read_port`,
`peek_port`, `write_port`).

Beyond the initial functional core described below, the implementation now
includes:

- NMOS undocumented behavior: X/Y flag behavior, Q-factor tracking, WZ/MEMPTR,
  undocumented `ED70`/`ED71`, IXH/IXL/IYH/IYL, and DD/FD prefix handling
  (repeated and cancelled prefixes).
- Interrupt modes 0/1/2 with explicit NMI and maskable-interrupt acknowledge
  cycles, including IM 0 supplied opcodes.
- Machine-cycle and per-T-state traces through `step_timed()` and
  `last_tstates`, deterministic WAIT insertion, and BUSREQ/BUSACK handling.
- Rated-clock conversion for the four speed grades.
- ED block-repeat conditions distinguish transfer from compare operations:
  LDIR/LDDR repeat until BC reaches zero, while CPIR/CPDR also stop when a
  comparison matches (Z is set).

Still open (tracked in [TODO.md](TODO.md)):

- CPU-Z80-001: exhaustive opcode and prefix conformance.
- CPU-Z80-002: the remaining exact M-cycle decompositions, interrupt/control
  edge cases, and an external DMA clock-by-clock interface.
- CPU-Z80-003: the CMOS Z84C00 family and its timing differences.
- Z80 peripherals (CTC, PIO, SIO, DMA) and a Z80 machine class. The project
  scope limits these to CP/M systems relevant to the early-Intel ecosystem; see
  [intellectual-scope-and-roadmap.md](intellectual-scope-and-roadmap.md).

Validation is by automated tests only; no comparison against physical hardware
has been made. See [z80_timing.md](z80_timing.md) for the timing model and its
change history.

## Initial implementation (v0.95.98)

The first Z80-family implementation provided a functional execution core for
the Z80, Z80A, Z80B and Z80H speed-grade identities. The family shares the Z80
programming model while keeping the documented clock grade as explicit model
metadata.

Implemented in that release:

- Main and alternate AF/BC/DE/HL register sets.
- PC, SP, IX, IY, I and R registers.
- IFF1/IFF2 and interrupt mode 0/1/2 state.
- Maskable and non-maskable interrupt entry boundaries.
- Base Z80 load, arithmetic/logic, branch, call/return, stack, exchange,
  rotate/flag, I/O, and HALT instructions used by the functional core.
- CB rotate/shift, BIT, RES, and SET groups.
- Indexed IX/IY load, arithmetic, and indexed CB operations.
- Initial ED extended-instruction coverage, including RETI/RETN, LD I/R,
  interrupt-related register operations, and block transfer/search boundaries.
- Save/load state and generic debugger register metadata.

That release was not cycle-accurate. It explicitly deferred the machine-cycle
and T-state model, the complete ED and DD/FD conformance audits, exact
interrupt-acknowledge bus cycles, BUSACK/HALT/control-line waveforms,
variant-specific AC timing limits, the CMOS Z84C00 family, and Z80 peripheral
integration. The timing, interrupt, prefix and undocumented-behavior items have
since been implemented or are in progress as described under "Current status".
