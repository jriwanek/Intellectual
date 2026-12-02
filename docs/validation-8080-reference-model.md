# 8080 Reference Model and Differential Tests

Work item: `CPU-8080-002`.

## Why

The 8080 auxiliary-carry rules for `DCR`, `SUB`/`SBB`/`CMP` and `ANA`/`ANI` were
wrong in the emulator for a long time, and the `DAA` high-digit correction was
wrong for any low nibble above 9. Hand-written unit tests did not notice because
they had been written from the emulator's own behaviour and asserted the same
mistakes. The historical programs found some of them (`CPUTEST.COM` stops at the
first wrong flag) but only for the inputs they happen to use; none of them
exercises `DAA` on a low nibble above 9 with no carries.

A second implementation written separately from the emulator removes that blind
spot: a rule has to be wrong in the same way twice to survive.

## What is implemented

`tests/cpu/reference_8080.py` defines `Reference8080`, a small functional 8080
interpreter over a 64 KiB `bytearray`. It imports nothing from `emulator`.

- Flag rules follow the Intel 8080 manual: addition AC is the carry out of bit 3;
  subtraction adds the one's complement, so AC is set when there is no borrow
  from bit 3 and CY is the borrow; `INR` sets AC when the low nibble becomes 0
  and `DCR` when it does not become 0Fh; `XRA`/`ORA` clear AC and CY.
- `ANA`/`ANI` set AC to bit 3 of (accumulator OR operand) on the 8080. The model
  takes `ana_sets_ac=True` for the 8085, which always sets AC for AND.
- `DAA` adds 06h for a low nibble above 9 or AC, and 60h only when the original
  accumulator is above 99h or CY is set.
- Undocumented 8080 opcodes behave as their aliases (`CB`, `D9`, `DD`, `ED`, `FD`
  as `JMP`/`RET`/`CALL`; the other undocumented bytes as NOP).

The model was checked against `TST8080.COM`, `8080PRE.COM` and `CPUTEST.COM`
(`CPU TESTS OK` after 33,970,946 instructions, the same count as the emulator).
That makes it an independent second opinion, not hardware validation.

## How it is tested

`tests/cpu/test_8080_reference_differential.py` loads an emulator machine and the
model with identical state, steps both, and compares the eight registers, the
five flags, PC, SP, the halted state and the exact set of memory writes. Each
test runs for the 8080 core and for the 8085 core (with `ana_sets_ac=True`):

- every opcode from 60 seeded random states, mixing boundary values with random
  ones and including PC and SP wrap-around cases;
- every accumulator value against 14 nibble/sign boundary operands and both
  carry inputs for `ADD ADC SUB SBB ANA XRA ORA CMP`, plus the immediate forms;
- `INR`, `DCR`, `DAA`, the four rotates, `CMA`, `STC` and `CMC` exhaustively over
  every value and every CY/AC input;
- 40,000 instructions of seeded random machine code executed in lockstep,
  compared after every instruction.

The suite takes about 7 seconds and runs in the normal CI job. Re-introducing the
old `DCR` rule or the hardwired `ANA` auxiliary carry makes it fail.

## Result

It found the `DAA` defect on its first run: 5 + 5 followed by `DAA` returned 70h
with carry instead of 10h, and 29 + 03 returned 92h instead of 32h. After the fix
nothing else differed.

## Deferred

- `IN`, `OUT`, `EI`, `DI` and interrupts are outside the model (they depend on the
  I/O map and interrupt logic), as are `RIM`/`SIM`.
- The undocumented 8085 opcodes stay NOPs in the emulator by design and are
  excluded from the 8085 comparison.
- The model is functional only; cycle and bus timing are covered by the timing
  tests and by the T-state totals described in
  [validation-historical-run-tooling.md](validation-historical-run-tooling.md).
- A comparable independent model for the Z80 does not exist yet.
