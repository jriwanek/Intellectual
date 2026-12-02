# Intel 8008 Phase 4e-2 — Generic Event Integration

## Scope

Phase 4e-2 connects the Intel 8008 timing/bus model to the emulator's generic
`EventBus`. The CPU itself remains independent of the framework event system.

## Changes

- Added `Intel8008Machine.trace_instruction()` as the framework-facing timing
  execution entry point.
- 8008 architectural timing records are published as `cpu.8008.state` events.
- 8008 external bus records are published as `cpu.8008.bus` events.
- Event payloads contain only plain Python values, so observers do not need to
  import Intel 8008 timing classes.
- Existing CPU tracing APIs remain unchanged.
- Existing `Machine.events` infrastructure is reused; no Qt dependency is
  introduced.

## Event payloads

`cpu.8008.state` contains:

- `state`
- `cycle_type`
- `pc`
- `interrupt`
- `wait`

`cpu.8008.bus` contains:

- `state`
- `cycle_type`
- `address`
- `data`
- `direction`
- `interrupt`
- `sync`
- `cycle`

## Design boundary

The Intel 8008 CPU remains unaware of `EventBus`. The concrete machine acts as
the adapter between architecture-specific timing records and generic emulator
events. A future device can therefore subscribe to `cpu.8008.bus` without
depending directly on the CPU implementation.

This preserves the documented 8008 distinction between processor states and
machine-cycle control codes while exposing those signals to the generic
framework. Intel documents T1/T1I/T2/WAIT/T3/T4/T5 state codes and PCI/PCR/PCC/PCW
cycle coding as externally observable processor behavior. citeturn0search12

## Validation

```text
142 passed in 6.25s
```

The regression set covers the 8008, 4004, 4040, generic buses, RAM, clock,
events, memory framework, and the new event publication layer.
