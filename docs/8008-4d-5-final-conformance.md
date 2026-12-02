# Intel 8008 Phase 4d-5 — Final Interrupt/READY/HALT Conformance

## Scope

This checkpoint is the final Phase 4d validation of the 8008 hardware-facing
interrupt, READY/WAIT, HALT/STOPPED, and power-on startup model.

## Conformance points

- Interrupt recognition occurs at the next instruction-fetch boundary.
- `T1I` replaces `T1` for an accepted interrupt.
- The interrupted program counter is presented without normal PC advancement.
- Releasing the interrupt input before the fetch boundary cancels acknowledgement.
- An ordinary HALT remains in `STOPPED` until an interrupt is accepted.
- READY/WAIT has no effect while STOPPED.
- Power-on enters STOPPED and models the documented 16-clock startup interval.
- Dynamic CPU state is initialized before leaving the startup interval.
- A pending interrupt can release the startup STOPPED state after initialization.
- Interrupt and startup state survives CPU serialization/restoration.
- READY-low does not suppress `T1I` acknowledgement.
- A completed WAIT-containing instruction retains its architectural side effects
  before a later interrupt is accepted.

## Reference basis

The Intel 8008 User's Manual describes `T1I` as the interrupt acknowledgement
state replacing T1, with the program counter not advanced; READY is acknowledged
at T3; WAIT and STOPPED may be indefinite; and power-on initialization holds the
processor STOPPED for sixteen clock periods while internal state is cleared.

The model deliberately stops at hardware-visible functional behavior. Exact
analog clock-edge setup/hold timing and external synchronization remain outside
this phase and are not represented as arbitrary nanosecond-level constraints.

## Validation

The Phase 4d-5 tests are run together with the existing 4004, 4040, 8008, and
framework regression suites. The final package must pass the complete suite
before Phase 4d is considered closed.
