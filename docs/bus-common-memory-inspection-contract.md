# Common memory inspection contract

Phase 10-72 completes the inspection boundary on the memory side of the
MCS-80/85 architecture. `MemoryBus.peek()` now calls the mapped device's
explicit `peek()` method rather than its normal `read()` method.

This makes the memory and I/O buses consistent:

- `read()` / `write()` are committed bus operations.
- `peek()` is an inspection/planning operation.
- A stateful device must implement `peek()` without consuming or otherwise
  advancing state.
- Bus-level transaction observers are not notified by `peek()`.

RAM and ROM already supplied appropriate non-consuming implementations, so no
architectural change was required in those devices. The change prevents future
stateful memory devices from accidentally being consumed during timed planning.

The 8080 planning bus now also declares program and I/O peeks as part of its
explicit bus protocol rather than treating them as optional attributes. This
keeps timed execution from silently falling back to an observing read.

Validation: **1048 passed, 3 skipped**.
