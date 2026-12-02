# Intel 8008 Phase 4d-3 — HALT/STOPPED and Power-On Startup

## Scope

This checkpoint hardens the distinction between ordinary HLT/STOPPED behavior and the special power-on STOPPED interval of the Intel 8008.

## Implemented behavior

- `HLT` enters `STOPPED` and preserves architectural state.
- Repeated `step()` calls while ordinarily halted do not execute program memory.
- An asserted interrupt releases an ordinary HALT before the interrupt acknowledgement is processed.
- Power-on initialization enters `STOPPED` with `startup_remaining = 16` clock periods.
- Startup clock periods are advanced explicitly through `startup_tick()`.
- `step()` does not consume startup periods implicitly.
- Interrupt assertion during the startup interval does not release STOPPED prematurely.
- Once the sixteen startup clock periods have elapsed, a pending interrupt can release STOPPED and be acknowledged normally.
- Startup state is already included in CPU state serialization.

## Reference behavior

Intel documents that power application forces the 8008 into STOPPED and that the following sixteen clock periods clear the dynamic memories. Intel also documents that an interrupt is required to escape this initial STOPPED state. Ordinary HLT likewise enters STOPPED, but preserves the processor's architectural contents.

## Regression coverage

Phase 4d-3 adds tests for:

1. power-on entry into STOPPED;
2. the complete sixteen-period startup interval;
3. startup counter clamping and invalid input;
4. interrupt behavior during startup;
5. ordinary HLT state preservation and interrupt release.

## Validation

- Intel 8008 test module: **86 passed**
- CPU + framework regression: **127 passed**

Phase 4d-3 remains focused on architectural/hardware-control behavior. Exact electrical timing of the startup interrupt release remains part of the cycle-level model rather than being inferred from the abstract `startup_tick()` API.
