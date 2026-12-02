# MCS-80 platform control-line API

## Scope

This phase closes a machine-layer interface gap exposed by the common
`MCS80Bus`: external READY, HOLD, RESET, and platform wait-state controls were
stateful but were primarily manipulated through public attributes or directly
through individual CPU objects.

## Implementation

`MCS80Bus` now provides explicit control-line methods:

- `set_ready()`
- `assert_hold()` / `release_hold()`
- `assert_reset()` / `release_reset()`
- `set_wait_states()`
- `reset_bus()` remains the complete inactive-state reset operation

The Intel 8080 and Intel 8085 machine compositions expose corresponding
machine-level methods. This gives future board models and GUI/debugger code a
single platform boundary without requiring knowledge of CPU-specific state
fields.

Machine-level HOLD release also clears the CPU-side `HLDA` and local HOLD
request state so the shared bus is authoritative for subsequent execution.

## Deliberate boundary

The API does not invent electrical timing semantics for the generic
`wait_states` field. CPU-specific READY sampling and T-state insertion remain
in the cycle-accurate CPU timing models. A future historically documented
machine may translate board/device timing into those controls.

Likewise, RESET assertion is exposed as an external line; the CPU's existing
cycle-accurate reset session remains responsible for the documented reset
sequence.

## Validation

Dedicated regression coverage verifies:

1. all four MCS-80 control groups can be driven through the bus API;
2. negative wait-state counts are rejected;
3. both 8080 and 8085 machine compositions route the controls to the shared
   bus;
4. machine-level HOLD release clears stale CPU-side HLDA/request state.

This is emulator architecture validation, not physical hardware validation.
