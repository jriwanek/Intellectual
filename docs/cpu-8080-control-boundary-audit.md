# Intel 8080 Control-Boundary Timing Audit

Phase 10-29 is the final substantial 8080 timing audit pass planned after the
machine-cycle and status/control work in Phase 10-28.

## Scope

The audit exercises the interactions among READY/WAIT, HOLD/HLDA, RESET,
HALT, and interrupt acceptance at machine-state boundaries. The tests also
check that a transaction completed at T3 is never replayed after HOLD release.

## Boundary rules covered

- READY-low at T2 produces persistent TW states until READY returns.
- HOLD is eligible for recognition after T2/TW when READY is active.
- Read/input/fetch-style cycles acknowledge HOLD at the T3 boundary.
- Write/output cycles do not duplicate their completed T3 transaction when
  entering and leaving HOLD.
- HLDA exposes a floating-bus state while bus ownership is suspended.
- RESET takes priority over HOLD and pending interrupt acceptance when it is
  asserted during a native timed session.
- HALT remains architecturally halted when HOLD is released without an
  accepted interrupt.
- A pending interrupt remains available until the CPU is eligible to accept it.
- DBIN and WRITE are mutually exclusive; WAIT does not assert either bus
  transfer control.

## Result

The existing native timing implementation is retained; this pass is focused
on cross-combination regression coverage rather than adding another timing
mechanism.
