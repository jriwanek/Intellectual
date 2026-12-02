# Intel 8085 HOLD/HLDA boundary validation

## Purpose

Close the software-side 8085 HOLD/HLDA boundary after the completed native
bus/timing implementation and the Phase 10-58 interrupt conformance work.

## Changes

- Added dedicated 8085 HOLD/HLDA timing regression coverage.
- Verified that a HOLD request does not preempt the active read cycle.
- Verified that HOLD is entered at an instruction/machine-cycle boundary and
  exposes a floating bus with HLDA asserted.
- Verified that a HOLD request arriving during a multi-cycle instruction is
  deferred until the current external memory cycle completes.
- Verified that release withdraws HLDA and restores bus ownership.
- Corrected 8085 event translation so the synthetic `hlda_release` transition
  reports `bus_floating=False`, rather than inheriting the floating-bus status
  of the HOLD state itself.
- Verified that HOLD can be asserted through the MCS-80/85 bus interface as
  well as through the CPU request API.

## Validation boundary

These tests establish the emulator's internal sequencing and bus-state
invariants. They do not claim electrical-level equivalence to a physical
8085. Independent hardware traces remain the appropriate final validation for
clock-edge placement and external pin timing.
