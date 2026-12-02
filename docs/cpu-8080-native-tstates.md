# Native 8080 T-state execution slice

Phase 10-8 begins the replacement of the planning/replay timing bridge with
actual per-T-state architectural execution.

## Native instruction slice

The stateful timing session now executes these instructions without planning or
replaying the functional instruction:

- `NOP`
- `MOV r,r`
- `MOV r,M`
- `MOV M,r`
- `MVI r,data`
- `MVI M,data`

For this slice:

- opcode fetch is performed by the real bus at FETCH T3;
- memory reads occur at the corresponding MEMORY READ T3;
- memory writes occur at the corresponding MEMORY WRITE T3;
- register changes are deferred until the instruction's internal completion
  point where appropriate;
- the program counter is committed after the instruction completes;
- READY/TW remains persistent at the individual T-state boundary.

The existing planning/replay implementation remains the fallback for
instructions whose micro-operation sequences have not yet been converted.
This is intentional: the conversion is being performed incrementally rather
than pretending that the entire 8080 is already cycle accurate.

## Architectural boundary

The native executor is a real state machine, not a precomputed transaction
trace. A bus read or write is performed when its T3 state is reached. This is
consistent with the historical 8080 timing model, in which T1 establishes the
address/status information, READY is sampled around T2, and data transfer
occurs during T3. T4/T5 are used only where the instruction requires internal
processing.

Historical reference: Intel MCS-80 Microcomputer Systems User's Manual,
September 1975, timing chapter and state-transition discussion.
