# Direct MCS-80/85 Timing Trace Attachment

## Scope

Phase 10-79 attaches the common `MCS80TimingTrace` directly to the existing
8080 and 8085 timed-execution interfaces. The trace is a semantic projection of
the native CPU timing events; native event objects and existing execution
return values remain available to callers.

## 8080

`Intel8080.timed_step()` now accepts an optional keyword-only `trace` argument.
When supplied, every native timing event produced by the instruction is
projected through `to_mcs80_timing_event()` and appended to that trace.

The existing `(result, native_events)` return value is unchanged. Calls that do
not supply a trace behave as before.

## 8085

`Intel8085.begin_timed_instruction()` now accepts an optional keyword-only
`trace` argument. The trace is retained by the resulting timed session and is
updated incrementally as `step()` returns native `Intel8085TimingEvent` objects.

The attachment covers:

- ordinary timed instructions;
- interrupt-acknowledge/vector-entry sessions;
- reset sessions.

The native 8085 electrical event remains the return value of `step()`.

## Common timing vocabulary correction

The common semantic timing-state enumeration now includes `T6`. This is
necessary because native 8085 instruction and interrupt timing contains six-T-
state machine cycles, and those events must be representable without losing
their state identity during semantic projection.

This does not collapse 8080 and 8085 electrical models: CPU-specific signal
fields remain on their native event types, while the common trace retains only
shared semantic fields.

## Bounded traces

The existing `MCS80TimingTrace(max_events=...)` behavior remains in effect.
Direct CPU attachment therefore automatically supports bounded capture and the
existing `truncated` indication.

## Validation

Dedicated Phase 10-79 tests verify:

1. 8080 `timed_step(trace=...)` captures projected events.
2. Native 8080 timing events remain available unchanged.
3. 8080 bounded traces truncate correctly.
4. 8085 ordinary timed sessions attach incrementally.
5. 8085 interrupt and reset sessions attach to the same trace interface.
6. Existing no-trace APIs continue to operate.
7. Six-state 8085 timing projects successfully into the common semantic layer.

Physical 8080/8085 hardware comparison remains deferred because no physical
processors or independent hardware traces are currently available. Automated
and documentation-derived validation must not be described as physical-
hardware validation.
