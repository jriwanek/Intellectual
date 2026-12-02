# Intel 8008 Phase 4e-1 — Generic Framework Integration

## Scope

Phase 4e-1 connects the Intel 8008 hardware-facing bus model to the emulator's generic `MemoryBus` and `IOBus` framework without removing the standalone MCS-8 bus used by the CPU conformance tests.

## Changes

- `MCS8Bus` now supports two modes:
  - standalone 16 KiB program memory + 32 port latches
  - integrated `MemoryBus(14)` + `IOBus(5)` mode
- Integrated mode delegates program-memory and I/O accesses directly to the generic buses.
- Bus timing controls (`ready`, `wait_states`, and `interrupt_opcode`) remain CPU-facing properties of `MCS8Bus`.
- Added `Intel8008Machine` as a concrete generic-machine composition root.
- The machine factory defaults to the documented 500 kHz MCS-8 clock rate.
- Generic memory mapping can now provide ROM/RAM mixtures across the full 14-bit address space.
- Generic I/O devices can be mapped to the 32 encoded 8008 port numbers.
- Integrated bus state serializes only its CPU-facing control state; memory and I/O device state remains owned by the generic machine buses, avoiding duplicated memory snapshots.

## Compatibility

The original standalone `MCS8Bus()` behavior is retained for existing CPU tests and simple users. The integrated form is opt-in through `MCS8Bus(memory=..., io=...)` or `Intel8008Machine.create()`.

## Validation

The phase-4e-1 integration and regression suite passes:

```text
140 passed in 6.53s
```

The Intel 8008 was designed around a multiplexed external bus with separate memory and I/O control functions, so keeping an architecture-specific bus boundary while delegating storage and device decoding to the generic framework preserves that hardware model. Intel's documentation describes the 8008 as using an 8-bit multiplexed data/address bus with READY and INTERRUPT inputs and state/control outputs. citeturn0search13

## Deliberate non-goals

This checkpoint does not yet replace the CPU's architecture-specific bus protocol with generic bus transactions. Cycle-level 8008 timing remains exposed through the existing `Intel8008` timing/bus trace interfaces. The next integration step can connect those events to generic machine events without changing the CPU execution contract.
