# 8080 HLDA and bus-floating trace semantics

Phase 10-21 makes the externally visible HOLD transition explicit in the native
8080 timing trace.

## Changes

- `Intel8080TimingEvent` now exposes `hlda` and `bus_floating`.
- The native HOLD transition reports both signals asserted.
- Releasing HOLD produces an explicit `hlda_release` event.
- Releasing HOLD does not replay the completed T-state or T3 bus transaction.
- Existing architectural state and HOLD serialization remain unchanged.

The Intel documentation describes HLDA as the acknowledgement that the
address/data buses are released to the external bus master, and specifies that
HLDA begins at T3 for read/input cycles and in the clock period following T3
for write/output cycles. It also specifies that normal processing resumes with
the machine cycle following the last cycle executed. The timing model therefore
keeps bus ownership separate from architectural instruction completion.

## Scope

This remains a digital timing model. Analog propagation delays, the original
two-phase clock-generator waveforms, and electrical high-impedance behavior are
not modeled.
