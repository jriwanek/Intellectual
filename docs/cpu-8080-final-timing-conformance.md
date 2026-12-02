# Intel 8080 Final Timing Conformance Audit

Phase 10-30 is the final planned 8080 timing pass. It closes the timing work
with a cross-check of architectural preservation, bus ownership, status/control
signals, and the previously implemented READY/WAIT, HOLD/HLDA, RESET, HALT,
and interrupt paths.

## Final invariants

- RESET occupies three externally visible T-states and does not commit the
  instruction that was in progress.
- RESET clears PC, HALT, interrupt-enable/pending state, and HLDA while
  preserving working registers, flags, and SP.
- HOLD release is an explicit state transition and never replays a completed
  T3 bus transaction.
- HLDA implies a floating-bus condition in the timing trace.
- READY-low WAIT states never assert DBIN or WRITE.
- DBIN and WRITE are mutually exclusive.
- T1 machine-cycle events expose SYNC except for control sequences that do not
  represent an ordinary machine-cycle status byte, such as RESET/HOLD.
- Interrupt acceptance remains blocked while HLDA is active and is retained for
  the next eligible instruction boundary.

## Scope boundary

The model represents the digital CPU-side timing/control interface and the
8080 machine-state sequence. It does not attempt to model analog two-phase
clock-generator delays, propagation delays, or electrical bus contention.

## Result

The 8080 timing implementation has completed the planned feature and
cross-combination passes. Further work should be driven by newly discovered
hardware-reference discrepancies or validation data rather than additional
roadmap subdivision. The next CPU target is Intel 8085, with reusable MCS-80
bus infrastructure retained for that implementation.
