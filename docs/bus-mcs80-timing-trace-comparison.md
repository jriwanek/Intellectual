# MCS-80/85 Timing Trace Comparison and Bounded Capture

## Scope

Phase 10-78 builds directly on the common timing trace from Phase 10-77. It
adds comparison and bounded-capture infrastructure without collapsing the
native 8080 and 8085 electrical timing models into one representation.

## Implemented

- `MCS80TimingComparison` reports whether two semantic traces match.
- `MCS80TimingDifference` identifies the event index and differing common fields.
- `compare_mcs80_timing_traces()` compares only the common semantic event fields.
- Native 8080 status/SYNC/DBIN and native 8085 IO/M/S1/S0/ALE/RD/WR/INTA are
  deliberately excluded from the common comparison.
- `MCS80TimingTrace(max_events=...)` provides bounded capture.
- Bounded capture preserves the earliest events and sets `truncated` when the
  limit is exceeded.
- `capture_mcs80_timing_trace()` projects native events through an explicit
  CPU-specific projector into a bounded common trace.

## Why this boundary matters

The same semantic operation can legitimately have different electrical
representations on an 8080 and 8085. Common comparison therefore answers
questions such as “did both traces perform FETCH/T1/T2/T3 in the same order?”
without falsely claiming that their pins and status buses were identical.
Native electrical traces remain available for a separate hardware-conformance
comparison.

## Validation

The Phase 10-78 tests cover bounded capture, truncation reporting, semantic
field comparison, length differences, difference limits, and native-event
projection.
