# Z80 opcode, prefix, Q and WZ conformance audit

## Scope of this audit

This note records additional regression coverage added on top of the existing
Z80 core tests. It is not a claim that every NMOS undocumented behavior has
been physically verified.

## Supplied opcode-matrix audit

The supplied `Z80 OPCODES.htm` reference contains seven 256-cell matrices:
base, CB, DD, DDCB, ED, FD and FDCB. Every documented/non-alias instruction
cell maps to the emulator's `INSTRUCTIONS` metadata; the only unmatched cells
are the four base prefix markers and the DD/FD DDCB/FDCB prefix markers. The
metadata includes all 256 CB, DDCB and FDCB final opcodes, the ED instruction
and alias set, and the documented DD/FD substitutions plus their implemented
undocumented aliases. Existing `tests/test_z80_disassembler.py` checks table
shape, ED implementation coverage, ignored-prefix equivalence, execution of
register/ALU/condition/indexed/ED forms, and assembler round-tripping for every
metadata entry.

## DD/FD register substitution

The regression matrix now exercises every `LD r,r'` encoding from `40h` through
`7Fh`, excluding `76h` (HALT), under both DD and FD. The expected substitution
rules are applied per instruction:

- H/L references without an indexed-memory operand select IXH/IXL or IYH/IYL.
- An `(IX+d)` / `(IY+d)` operand adds the displacement and keeps any other H/L
  operand on the ordinary H/L register pair.
- A destination encoded as `(HL)` writes the indexed effective address; a
  source encoded as `(HL)` reads it.

The tests include the existing immediate IXH/IXL/IYH/IYL load cases and the
mixed H/L plus indexed-memory exception cases.

## Q-factor and prefix edges

The added tests cover mixed and repeated DD/FD chains immediately before SCF
and CCF. Each index prefix is a flag-neutral edge for this specific Q
calculation, so the previous flag-writing instruction must not leak its Q
value through the prefix chain. The tests also cover repeated DD/FD cancellation
before an ED flag-writing instruction and Q clearing across the flag-neutral
`EX AF,AF'` exchange.

Existing tests continue to cover flag-writing ALU, rotate, bit, ED, and block
operations; flag-neutral instructions; `POP AF`; and the IM 0 supplied-opcode
path.

## DDCB/FDCB undocumented result-register behavior

The indexed-CB regression now sweeps all 256 final opcodes under both DD and
FD. It checks the memory result for rotate/shift, RES and SET groups; the
undocumented register copy for every non-memory target encoding; the absence
of a register copy for BIT; and the ordinary H/L destination behavior for
register codes 4 and 5. The sweep independently computes the rotate/shift
S/Z/X/Y/PV/C result and checks that indexed BIT takes X/Y from the effective
address high byte. It also checks Q and WZ after every form.

## WZ/MEMPTR producers

The expanded boundary tests include low-byte and full-word wraparound for
indirect and absolute accumulator transfers, immediate I/O, and a not-taken
conditional CALL. Repeating block I/O now has explicit MEMPTR checks for INIR,
INDR, OTIR and OTDR on both the repeat and terminal iterations, distinguishing
pre-decrement BC for input from post-decrement BC for output. Existing
regressions cover 16-bit arithmetic, absolute 16-bit transfers, indexed
effective addresses, stack exchange, return/call/jump targets, RST, ED I/O and
decimal rotates, block search/I/O, and taken relative branches including DJNZ.

## Interrupt acknowledge refresh interaction

The NMI acknowledge regression now checks the refresh phase directly, not only
its total 5T duration and R-register increment. With `I=A5h` and `R=FFh`, the
acknowledge increments only R0-R6, preserves R7, and presents `A580h` during
both RFSH T-states. The same test verifies the NMI state transition: IFF1 is
cleared while IFF2 retains its pre-NMI value. RETN (including its undocumented
aliases) restores IFF1 from IFF2. If IFF1 and IFF2 differed before RETN, as they
do after an NMI that interrupted code with maskable interrupts enabled, a
pending maskable interrupt is inhibited at the RETN boundary and one complete
instruction must execute before INT can be accepted. RETN with matching IFF
states does not add this delay. RETI is distinct: it returns and signals
interrupt completion to compatible daisy-chain peripherals, but does not
restore IFF1 from IFF2. The EI; RETI sequence remains protected by EI's
one-instruction delay, so a pending INT is accepted only at the boundary after
RETI. These cases are covered independently.

## Timing-prefix interaction

The timing sweep now combines repeated DD/FD prefixes with all final opcode
bytes, including conditional control-flow and ED block-opcode values. It also
covers repeated DDCB/FDCB sequences and compares the instruction total, ordered
M-cycle trace, and per-T-state trace.

## References and limits

The uploaded Z80 opcode table is used for the documented instruction and
prefix matrix. The NMI acknowledge refresh phase and RETN/RETI interrupt-enable
behavior are checked against Zilog's [Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf),
including Figure 10 and the RETN/RETI instruction descriptions; the manual also
documents the seven-bit automatic R increment and the use of I for the upper
refresh-address byte. Undocumented DDCB/FDCB result-register copies are cross-checked
against [The Undocumented Z80 Documented](https://www.z80.info/zip/z80-documented.pdf).
The Q-prefix exception is cross-checked against the
[Z80Decoder undocumented-flags notes](https://github.com/hoglet67/Z80Decoder/wiki/Undocumented-Flags),
including the September 2026 DD/FD-before-SCF/CCF finding. WZ/MEMPTR producer
rules are cross-checked against the
[Z80 MEMPTR reference](https://github.com/redcode/Z80/wiki/MEMPTR), whose
instruction table was updated on 2026-11-30.

These are documentation- and reference-derived regressions, not physical
hardware validation. Ambiguous undocumented behavior remains explicitly
subject to further evidence; the current sweep does not claim exhaustive
coverage of every NMOS/CMOS/second-source silicon difference.
