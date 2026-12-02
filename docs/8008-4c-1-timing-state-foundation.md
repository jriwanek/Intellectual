# Intel 8008 Phase 4c-1 — Timing-State Foundation

## Scope

Phase 4c begins the transition from instruction-level timing to an explicit
Intel 8008 external timing model. This subphase establishes the processor
state definitions and a trace API without yet claiming complete pin-level bus
accuracy.

## Implemented

- Added the eight documented processor states:
  - T1
  - T1I
  - T2
  - WAIT
  - T3
  - STOPPED
  - T4
  - T5
- Added the corresponding S0/S1/S2 state codes.
- Added explicit cycle-type definitions:
  - PCI — instruction cycle
  - PCR — memory read
  - PCC — command I/O
  - PCW — memory write
- Added `Intel8008.trace_next_instruction()` to expose the architectural
  T-state schedule associated with the existing functional executor.
- Added timing event dataclasses for future bus-level tracing.
- Marked the 8008 CPU capability as cycle-accurate at the timing-model layer.

## Validation

- Dedicated 8008 tests: **60 passed**.
- 4004 + 4040 + 8008 CPU regression: **93 passed**.
- Framework + CPU regression: **101 passed**.

## Remaining Phase 4c work

This is intentionally not the final cycle-accurate 8008 implementation.
The next subphases must add:

1. Exact T1/T2/T3 bus transfer placement.
2. Correct PCI/PCR/PCC/PCW cycle sequencing for every instruction family.
3. READY sampling and WAIT-state insertion.
4. Accurate STOPPED/HALT behavior at the external state level.
5. Interrupt T1I sequencing and bus behavior.
6. Per-state bus/address/data callbacks suitable for hardware-level emulation.

Intel's 8008 documentation specifies T1/T1I/T2/WAIT/T3/STOPPED/T4/T5 and
identifies PCI, PCR, PCC, and PCW as the machine-cycle types. The documentation
also states that READY is acknowledged at T3 and INTERRUPT replaces T1 with
T1I. These details are the basis for the subsequent 4c work.
