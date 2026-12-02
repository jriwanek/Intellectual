# 8080 HOLD internal completion

Phase 10-20 corrects the native HOLD implementation so that HLDA does not
prematurely freeze the CPU's internal execution.

Intel's 8080 documentation states that HOLD is acknowledged at the beginning
of T3 for read/input cycles and after T3 for write/output cycles. It also
specifies that when HOLD is acknowledged at T3 during a machine cycle requiring
four or more states, the processor continues through T4 and T5 before coming to
rest.

## Implementation

- HLDA is asserted at the documented read/input T3 boundary.
- The completed T3 bus transaction is never replayed after HOLD release.
- T4/T5 internal processing continues while HLDA is asserted when the current
  machine cycle requires those states.
- The explicit HOLD state is inserted only after the current machine cycle has
  completed.
- Short write/output cycles still enter HOLD at the post-T3 boundary.
- HOLD release resumes at the next machine-cycle state without repeating the
  completed cycle.

## Validation

Regression coverage includes long direct-memory cycles and stack cycles, with
checks that internal completion occurs before the HOLD state and that memory
writes occur exactly once.
