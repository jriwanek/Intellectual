# 8080 native timing conformance

Phase 10-22 adds exhaustive regression coverage for the native Intel 8080
T-state executor and corrects the bus-control flags on generated memory and
stack write T3 events.

## Native timing coverage

All 256 opcode values are exercised through the stateful native timing entry
point. The regression suite verifies that each opcode produces the documented
number of T-states and that its first machine state is a synchronized T1.

The suite also checks the T3 bus-control vocabulary:

- FETCH, memory-read, stack-read, input, and interrupt cycles assert DBIN.
- Memory-write, stack-write, and output cycles assert WRITE.
- Read and write cycles do not assert both controls simultaneously.

HLT is additionally checked as the two machine-cycle sequence exposed by the
native executor: the four-state instruction fetch followed by the three-state
HALT cycle.

## Fix

The shared `_fetch_events()` helper previously emitted `DBIN` on every T3,
including memory and stack writes. It now derives DBIN/WRITE from the machine
cycle class, so native write traces expose the same digital control-signal
semantics as the documented 8080 bus interface.

This is a digital timing model. It does not attempt to reproduce the analog
propagation delays of the original two-phase clock generator.
