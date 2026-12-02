# 8080 HOLD/HLDA cycle-boundary validation

Phase 10-19 refines the native 8080 HOLD implementation to match Intel's documented
HLDA timing relative to T3.

## Behavior

- HOLD is only latched while READY is active in T2/TW.
- For fetch, memory-read, stack-read, input, and interrupt-acknowledge cycles,
  HLDA begins immediately after T3, before any following T4/T5 states.
- For memory-write, stack-write, and output cycles, HLDA begins in the clock
  period following T3.
- T4/T5 architectural work is therefore deferred while HLDA is asserted.
- Releasing HOLD clears HLDA and resumes the suspended timed instruction at its
  next state without replaying the completed T3 transaction.
- HLT retains its halted architectural state while the bus is released.

Intel's MCS-80 documentation specifies that HOLD is recognized in HALT or in
T2/TW with READY active, with HLDA beginning at T3 for read/input operations
and in the clock period following T3 for write/output operations.

## Validation

The HOLD timing tests cover:

- instruction-fetch HOLD;
- memory-read HOLD;
- memory-write HOLD;
- READY/TW interaction;
- release/resume without replaying a transaction;
- HLT plus HOLD.

Additional regression coverage verifies that native timed execution preserves
architectural state while the bus is held.
