# Intel 8008 Phase 4d-4 — READY/WAIT, INTERRUPT, and STOPPED Interaction

## Scope

Phase 4d-4 validates the interaction between the 8008 READY input, WAIT state,
interrupt recognition, ordinary HALT/STOPPED, and the power-on STOPPED interval.

The Intel 8008 documentation states that READY is acknowledged at T3 and that
WAIT may be indefinite. STOPPED is also indefinite and has no memory/data-bus
activity. An interrupt is acknowledged by T1I, which replaces T1; recognition is
at an instruction-fetch boundary rather than as a mid-instruction preemption.

## Implemented behavior

- READY low causes WAIT states before T3 in the emulator's deterministic bus model.
- READY high permits normal T1/T2/T3 progression; configured test WAIT states remain
  available for deterministic conformance testing.
- An interrupt asserted while a current instruction is in its WAIT portion does not
  replace that instruction. It is serviced at the following instruction-fetch boundary.
- READY low does not prevent an interrupt from being acknowledged at that boundary;
  the interrupt cycle begins with T1I.
- Ordinary STOPPED/HALT does not generate WAIT states, regardless of READY.
- The sixteen-period power-on STOPPED interval likewise does not generate WAIT states.
- An interrupt pending after the power-on interval is serviced from STOPPED.

## Regression coverage

The Phase 4d-4 tests cover:

1. READY-low WAIT insertion.
2. READY-high no-WAIT operation.
3. Configured deterministic WAIT counts.
4. Interrupt assertion during WAIT and deferred recognition.
5. Interrupt acknowledgement with READY low.
6. STOPPED behavior with READY low.
7. Power-on STOPPED behavior with READY low.
8. T1I generation after a completed WAIT-containing instruction.

## Hardware reference

The November 1973 Intel 8008 manual describes READY as the memory synchronization
input, WAIT as a potentially indefinite state, STOPPED as the state entered by HALT,
and T1I as the interrupt acknowledgement state replacing T1.

Source: Intel 8008 User's Manual, November 1973.
