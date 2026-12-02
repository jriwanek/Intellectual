# Intel 8008 Phase 4d — Interrupt, READY, and HALT Hardware Behavior

## Scope

Phase 4d models the hardware-visible behavior that sits above the Phase 4c
cycle reconstruction: interrupt requests, STOPPED/HALT behavior, READY/WAIT
interaction, and the documented power-on clearing interval.

## Implemented

- External interrupt line state is distinct from the pending acknowledgement.
- Interrupt requests are consumed once at an instruction boundary.
- An accepted interrupt clears the external request in the functional model.
- HALT/STOPPED remains indefinitely quiescent until an interrupt is requested.
- READY/WAIT has no effect while STOPPED.
- Power-on reset can be modeled explicitly with `power_on_reset()`.
- The documented sixteen-clock-period initialization interval is exposed through
  `startup_remaining` and `startup_tick()`.
- Interrupt and startup state participate in CPU serialization.

## Hardware basis

The Intel 8008 documentation states that INTERRUPT is acknowledged by T1I,
which replaces T1; the program counter is not advanced during T1I. It also
states that STOPPED acknowledges HALT and remains there until an interrupt is
recognized. READY is acknowledged at T3, while WAIT and STOPPED can be
indefinite in duration. The power-on sequence initially forces HALT and uses
sixteen clock periods to clear the accumulator, scratch pad, program counter,
and stack before normal operation.

The emulator separates the functional request/acknowledge state from the
cycle-accurate T1I trace implemented in Phase 4c. Exact electrical-level
interrupt synchronization remains outside this software model.

## Regression

Phase 4d adds dedicated tests for:

- interrupt-line lifecycle;
- interrupt release from STOPPED;
- HALT state preservation;
- sixteen-clock power-on clearing;
- interrupt release after startup;
- READY while STOPPED;
- interrupt/startup serialization.
