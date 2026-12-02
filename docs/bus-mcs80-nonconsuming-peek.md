# MCS-80/85 non-consuming bus inspection

## Scope

Phase 10-69 established the integrated `IOBus.peek()` entry point. Phase
10-70 closes the next part of that boundary: inspection must not accidentally
perform a state-changing device read.

## Changes

- `Device` now exposes an explicit `peek()` contract for non-consuming bus
  inspection.
- `IOBus.peek()` calls the device's `peek()` rather than its normal `read()`.
- RAM and ROM provide direct non-consuming peeks.
- 8250 and 8251 cores provide non-consuming peeks for their register/data
  interfaces, including RX data and 8250 modem-status inspection.
- 8250, 8251, and 8253 MCS-80 adapters forward the peek operation.
- Regression tests verify that timed-execution planning can inspect a device
  without consuming queued input or clearing read-side state.

A device with a stateful read path must therefore implement explicit peek
semantics before it is used as a timed I/O target. The bus no longer silently
turns inspection into a real device access.

## Boundary rule

`peek()` is for CPU/timing planning and debugger inspection. `read()` and
`write()` are committed bus transactions and are the only paths that publish
`IOTransaction` events.

This does not claim that every peripheral currently has a complete
non-consuming inspection implementation. Unsupported stateful devices should
be added explicitly rather than receiving an unsafe generic fallback.
