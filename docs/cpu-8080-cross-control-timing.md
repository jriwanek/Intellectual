# 8080 Cross-Control Timing Validation

Phase 10-27 validates the interaction of the external 8080 control inputs and
state transitions already implemented in the native T-state executor.

## Covered combinations

- READY wait states followed by HOLD recognition on memory reads.
- READY wait states followed by HOLD recognition on memory writes.
- HOLD and a newly asserted interrupt during an active instruction.
- RESET priority over HOLD and pending interrupt state.
- RESET from the HALT/HOLD combination.
- HALT/HOLD release preserving the halted architectural state.
- No duplicate T3 bus transaction when HOLD suspends execution after the
  transaction has completed.

## Hardware basis

Intel documents HOLD recognition while the processor is in T2/TW with READY
active. For read/input cycles HLDA begins at T3; for write/output cycles it
begins in the clock period following T3. A HOLD acknowledged at T3 can still
allow T4/T5 internal work before the processor reaches the hold state. Intel
also specifies that RESET clears PC, INTE, and HLDA while preserving the
working registers, flags, and SP, and that an interrupt is not honored while
HOLD is active. citeturn0search0turn0search4

The emulator intentionally models the externally observable digital state
transitions rather than the original two-phase clock-generator propagation
delays.
