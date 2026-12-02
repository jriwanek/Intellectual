# Intel 8008 Phase 4c-5 — Interrupt Bus-Cycle Reconstruction

Phase 4c-5 completes the interrupt side of the external timing model.

## Scope

- Model `T1I` as the interrupt acknowledgement state replacing `T1`.
- Preserve the interrupted program-counter address on the interrupt cycle.
- Model the externally jammed interrupt instruction at `T3`.
- Reconstruct additional operand cycles for injected multi-byte instructions.
- Preserve `READY`/`WAIT` insertion during interrupt cycles.
- Derive the interrupt timing schedule from the injected instruction metadata.
- Correct the multi-cycle state schedules for 7-, 8-, 9-, and 11-state instructions.

## Interrupt behavior

The Intel 8008 documentation states that an accepted interrupt replaces `T1`
with `T1I`, outputs the current program-counter address without advancing it,
and permits external logic to supply an instruction during the subsequent
instruction-fetch cycle. The supplied instruction may be a restart, HALT,
ordinary instruction, or a multi-byte/multi-cycle instruction.

The emulator now represents that distinction explicitly. `T1I` is marked as
an interrupt event, the interrupted address is retained for the first cycle,
and the injected opcode is the `T3` data value rather than a byte read from
program memory.

## Multi-byte interrupt instructions

For an injected two-byte instruction, the operand is fetched in a subsequent
`PCR` cycle. For an injected three-byte control instruction, both address bytes
are reconstructed as separate `PCR` cycles. This matches the documented model
where the interrupt substitutes for the first instruction-fetch cycle while
subsequent bytes are obtained normally.

## READY / WAIT

The same WAIT insertion mechanism used for ordinary machine cycles applies to
interrupt cycles. WAIT states occur between `T2` and `T3` and are retained in
both architectural timing traces and external bus traces.

## State-sequence correction

The final 4c timing model uses these cycle decompositions:

- 3 states: `T1/T2/T3`
- 4 states: `T1/T2/T3/STOPPED`
- 5 states: `T1/T2/T3/T4/T5`
- 6 states: `3 + 3`
- 7 states: `3 + 4`
- 8 states: `3 + 5`
- 9 states: `3 + 3 + 3`
- 11 states: `3 + 3 + 5`

When the first cycle is an interrupt cycle, its first state is `T1I` rather
than `T1`.

## Validation

The Phase 4c-5 tests cover:

- Restart interrupt `T1I/T2/T3` behavior.
- Jammed opcode visibility on the data bus.
- Interrupt CALL operand cycles.
- Interrupt WAIT insertion.
- Timing schedules for restart, immediate, CALL, and HALT interrupt opcodes.

The combined regression suite passed **112 tests**.

## Reference

Intel 8008 User's Manual / MCS-8 documentation, November 1973. The manual
describes `T1I`, the interrupt acknowledgement sequence, the unadvanced PC
during interrupt address output, and insertion of an externally supplied
instruction.
