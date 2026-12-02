# Common MCS-80/85 Timing-Event Projection

## Scope

Phase 10-75 established common machine-cycle and T-state taxonomy. Phase 10-76
adds a common semantic projection for individual timing events without
flattening CPU-specific electrical signaling.

## Implementation

`emulator/bus/mcs80_cycle.py` now provides `MCS80TimingEvent` and
`timing_event()`.

The common event contains only information useful to shared transaction,
debugging, replay, and inspection infrastructure:

- machine-cycle class
- T-state class
- address/data
- read/write direction
- READY/WAIT state
- interrupt-acknowledge classification
- HOLD/bus-floating state

The 8080 timing layer provides `to_mcs80_timing_event()` from its status-word,
SYNC, DBIN, and WRITE event model. The 8085 timing layer provides the same
projection from its IO/M, S1/S0, ALE, RD/WR, INTA and multiplexed-bus model.

Those CPU-specific electrical signals remain on their native event types.
The common layer therefore does not become an artificial electrical model
shared by two different processors.

## Validation

Dedicated tests verify:

1. 8080 memory-read projection.
2. 8085 memory-write projection.
3. Shared interrupt-acknowledge classification.
4. Rejection of contradictory common read/write direction.

## Result

**Phase 10-76: PASS**
