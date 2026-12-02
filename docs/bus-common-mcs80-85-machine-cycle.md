# Common MCS-80/85 Machine-Cycle Abstraction

## Status

**Complete.**

## Purpose

Phase 10-75 adds a small semantic machine-cycle layer shared by the Intel 8080
and 8085 timing implementations.  It is deliberately an abstraction of
*meaning*, not an attempt to make the two processors electrically identical.

## Common layer

`emulator/bus/mcs80_cycle.py` defines:

- `MCS80MachineCycleKind`
- `MCS80TimingState`
- `MCS80MachineCycleDescriptor`
- `machine_cycle_descriptor()`

The common cycle classes are FETCH, MEMORY_READ, MEMORY_WRITE, STACK_READ,
STACK_WRITE, INPUT, OUTPUT, INTERRUPT_ACKNOWLEDGE, HALT, HOLD, RESET, and
INTERNAL.

The common timing states are T1, T2, TW, T3, T4, T5, and TWH.

## CPU-specific boundary

The 8080 keeps its existing machine-cycle taxonomy, including the distinct
`INTERRUPT` and `HALT_INTERRUPT` names.  Its mapping converts `INTERRUPT` to
the common `INTERRUPT_ACKNOWLEDGE` semantic class.

The 8085 keeps its existing `INTERRUPT_ACKNOWLEDGE` taxonomy and its separate
status/control model.  Its mapping converts that cycle directly to the common
semantic class.

The common descriptor records only semantic properties such as whether a
cycle is external, a read, a write, or an interrupt acknowledge.  It does not
contain 8080 status-word bits, 8080 DBIN/WR/SYNC behavior, or 8085 IO/M/S1/S0,
ALE, AD-bus, or INTA behavior.  Those remain CPU-specific.

## Why this boundary matters

The transaction model from Phases 10-73/74 already separates planning,
commitment, and replay.  Phase 10-75 adds the next architectural boundary:
common machine-cycle meaning can now be consumed by higher-level machine and
debugging code without requiring that code to understand either processor's
electrical interface.

This also avoids prematurely flattening the 8080 and 8085 into a single bus
model.  The common layer describes *what kind of machine cycle is occurring*;
the CPU timing adapter still describes *how that processor exposes it*.

## Validation

Added `tests/cpu/test_mcs80_machine_cycle.py` covering:

1. complete common cycle coverage for both CPUs;
2. semantic cycle mapping for both CPU taxonomies;
3. explicit interrupt-acknowledge normalization;
4. descriptor semantics for reads, writes, and internal cycles;
5. common T-state mapping.
