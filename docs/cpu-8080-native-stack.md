# Intel 8080 native stack timing

Phase 10-13 extends the native per-T-state 8080 executor to the ordinary stack instruction group:

- `PUSH B/D/H/PSW`
- `POP B/D/H/PSW`
- `XTHL`

## Native bus behavior

`PUSH` performs the documented high-byte write at `SP-1`, followed by the low-byte write at `SP-2`, and then updates SP to the final stack address. `POP` reads the low byte at SP followed by the high byte at SP+1 and advances SP by two. `PUSH PSW` stores A as the high byte and the 8080 processor-status byte as the low byte; `POP PSW` restores A and the condition flags.

`XTHL` reads the two bytes at SP and SP+1, then writes the previous L and H values back to those locations. SP itself is unchanged.

These semantics follow the Intel 8080 programming documentation. The documented timings are 11 states for PUSH, 10 states for POP, and 18 states for XTHL. citeturn0search1turn0search15

## Timing implementation

The native timing session now performs stack reads and writes at their actual T3 states using `STACK_READ` and `STACK_WRITE` machine-cycle classifications. The longer final stack machine cycle carries the additional T4/T5 states required by the documented total-state counts.

READY/TW handling remains shared with the existing native timing engine.

## Validation

Dedicated tests cover:

- PUSH high/low byte ordering and SP update
- PUSH PSW flag encoding
- POP register-pair ordering and SP update
- POP PSW restoration
- XTHL exchange ordering and unchanged SP
- native stack transaction addresses/data
- documented total T-state counts

The full suite passes with 765 tests passing and 1 skipped test.
