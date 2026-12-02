# Intel 8008 Phase 4e-4 — Lifecycle and State Integration

Phase 4e-4 integrates the 8008-specific external bus controls with the generic machine lifecycle and state manager.

## Changes

- `Intel8008Machine.reset()` now resets the CPU, mapped memory/I/O devices, clock, and 8008 bus controls.
- 8008 bus controls restored to reset defaults: `READY=1`, `wait_states=0`, `interrupt_opcode=0x05`.
- `Intel8008Machine.save_state()` includes the 8008 bus-control state without duplicating generic memory or I/O state.
- `Intel8008Machine.load_state()` restores CPU, mapped devices, clock, and bus controls as one machine snapshot.
- Generic memory/I/O maps remain owned by their respective buses; the 8008 bus only serializes its CPU-facing control state.

## Validation

The integration tests verify:

1. Reset clears mutable RAM and I/O device state.
2. Reset restores 8008 bus-control defaults.
3. Save/load restores CPU registers, mapped device contents, clock count, and bus controls.
4. Memory map metadata remains outside the 8008 bus state, avoiding duplicated storage.

The Intel 8008 hardware exposes READY and INTERRUPT as external control inputs, while its processor state includes STOPPED and T1I behavior. The generic machine therefore keeps those external controls at the 8008 bus boundary rather than embedding them in generic memory or I/O devices. citeturn0search1turn0search13
