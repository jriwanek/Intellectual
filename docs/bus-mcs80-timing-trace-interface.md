# Reusable MCS-80/85 timing trace interface

## Scope

Phase 10-77 builds directly on the common semantic timing-event projection from
Phase 10-76. It provides a reusable ordered trace for tools that need to record,
inspect, compare, or replay MCS-80/85 timing without coupling those tools to the
8080 or 8085 electrical event structures.

## Implementation

`emulator.bus.mcs80_cycle` now provides:

- `MCS80TimingTraceObserver` — observer contract for common timing events.
- `MCS80TimingTrace` — ordered trace storage and notification interface.
- immutable event snapshots through `events` and `snapshot()`.
- incremental `append()` and bulk `extend()` recording.
- observer registration/removal.
- `clear()` without changing registered observers.

Observers receive events only after they have been accepted into the trace.
Both observer objects implementing `timing_event(event)` and plain one-argument
callables are supported.

## Architectural boundary

The trace stores only `MCS80TimingEvent` instances. CPU-specific electrical
signals remain on `Intel8080TimingEvent` and `Intel8085TimingEvent` and are
projected into the common representation by their existing adapters.

This means trace consumers can compare the semantic bus behavior of an 8080 and
8085 while retaining access to the native CPU traces when electrical-level
differences matter.

## Validation

Dedicated tests verify:

- event ordering and immutable snapshots;
- object and callable observers;
- incremental and bulk recording;
- observer removal;
- clearing without removing observers.

Targeted common timing tests: **12 passed**.

The complete project suite is the authoritative validation result for this
checkpoint.
