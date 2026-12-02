# Intel 8080 READY/TW persistence

Phase 10-7 tightens the stateful 8080 timing session established in Phase 10-6.

## Changes

- `Intel8080TimedInstruction.step()` now accepts `ready=None` to use the attached
  MCS-80 bus `ready` input by default.
- A low READY sampled at T2 enters TW.
- READY remaining low while the session is in TW now produces additional TW
  states rather than implicitly advancing to T3.
- READY becoming high permits the pending machine cycle to continue to T3.
- `run()` supports the same bus-driven READY default.
- Explicit `ready=` still overrides the bus input for deterministic tests and
  external timing control.

This matches the documented 8080 behavior: READY is sampled during the machine
cycle and a low indication inserts TW states until READY returns high. The Intel
manual describes the wait interval as an integral number of TW states and allows
it to be of indefinite duration.

## Scope boundary

The architectural instruction is still planned and replayed around the timing
session. This step therefore does **not** claim full cycle accuracy. The next
step is to remove that planning/replay bridge and execute instruction
micro-operations at their actual T-state boundaries.
