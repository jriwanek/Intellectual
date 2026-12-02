# Unified timing

Phase 5-26 makes machine-level timing the sum of the CPU's architectural cycle
count and wait states reported by generic memory/I/O bus transactions performed
during that CPU operation.

## Contract

`Machine.step()` now produces a `TimingResult` containing:

- `cpu_cycles`: cycles returned by the CPU implementation.
- `wait_states`: the sum of `MemoryTransaction.wait_states` and
  `IOTransaction.wait_states` generated while the instruction executes.
- `total_cycles`: `cpu_cycles + wait_states`.

Attached devices and the machine clock advance by `total_cycles`.

## Important 8008 behavior

The 8008 CPU already exposes its architectural READY/WAIT timing separately.
The generic machine layer does not add those states a second time. Generic
memory/I/O wait states are collected from the transactions produced during the
CPU operation. The 8008's own internal WAIT schedule remains part of its CPU
cycle model.

## Observation

The accumulator is attached only for the duration of one `Machine.step()` and
is removed in a `finally` block. This prevents stale timing observers from
surviving exceptions or accumulating across instructions.

A `machine_timing` event reports CPU cycles, wait states, and total cycles for
frontends and deterministic replay tooling.

## State

`last_timing` is serialized with machine state so debugger/front-end state is
restored consistently. Older state files without this field load as zero timing.

## Scope

This phase does not attempt to infer analog propagation delays, memory chip
access windows, or electrical setup/hold constraints. It provides a deterministic
architectural timing aggregation layer suitable for the emulator's current
functional hardware model.
