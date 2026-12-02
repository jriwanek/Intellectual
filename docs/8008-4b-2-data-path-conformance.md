# Intel 8008 Phase 4b-2 — Data-Path Conformance

Status: **Complete**

## Scope

This checkpoint covers the 8008 data-transfer and basic data-path instruction families:

- Register-to-register loads (`Lr1r2`)
- Register-to-memory loads (`LMr`)
- Memory-to-register loads (`LrM`)
- Immediate register loads (`LrI`)
- Immediate memory load (`LMI`)
- Increment (`INr`)
- Decrement (`DCr`)
- `RLC`, `RRC`, `RAL`, and `RAR`

## Reference behavior

The Intel 8008 documentation specifies:

- Register-to-register loads: 5 states
- Memory-to-register loads: 8 states
- Register-to-memory loads: 7 states
- Immediate register loads: 8 states
- `LMI`: 9 states
- Increment/decrement: 5 states
- Rotates: 5 states
- Loads do not alter the condition flip-flops.
- Increment/decrement alter Z/S/P but preserve carry.
- Rotates alter carry only.

## Test coverage

The test suite now includes:

- All 49 register-to-register encodings.
- Multiple boundary/data patterns for every register-transfer encoding.
- All seven register sources for `LMr` and destinations for `LrM`.
- All seven immediate-load register destinations.
- Every possible 8-bit `LMI` immediate value (256 values).
- Every possible 8-bit input value for `INr`/`DCr`, for B/C/D/E/H/L.
- Both increment and decrement operations.
- Every 8-bit accumulator value and both carry states for all four rotate instructions.
- Verification that load instructions preserve all flags.
- Verification that increment/decrement preserve carry while updating Z/S/P.
- Verification that rotates preserve Z/S/P and update carry correctly.

## Implementation correction found

The exhaustive rotate tests exposed an implementation error in the initial Phase 4 implementation: `RLC` and `RRC` were shifting without wrapping the outgoing bit back into the accumulator.

The implementation was corrected to perform true circular rotation:

- `RLC`: A7 -> carry and A0.
- `RRC`: A0 -> carry and A7.

This is consistent with the Intel 8008 instruction definition.

## Result

After the Phase 4b-2 additions and correction:

**326 tests passed.**

The test count includes all Phase 4b-1 tests and the new Phase 4b-2 data-path tests.

## Sources

- Intel 8008 User's Manual / MCS-8 Instruction Set.
- Intel 8008 Rev. 1 documentation.

The original Intel documentation explicitly states the instruction state counts and the flag behavior of loads, increment/decrement, and rotates.
