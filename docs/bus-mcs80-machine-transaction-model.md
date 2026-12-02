# MCS-80/85 Machine Transaction Model

## Scope

Phase 10-73 formalizes the memory/I/O transaction boundary used by the
cycle-accurate MCS-80/85 CPU implementations.

The model separates three operations:

1. **Planning** — inspect memory/I/O through non-consuming `peek()` operations
   and record the operations an instruction intends to perform.
2. **Commitment** — perform the real memory/I/O operation at the timed bus
   boundary, publishing the normal `MemoryTransaction` or `IOTransaction`.
3. **Replay** — execute the architectural instruction against the committed
   transaction values without performing the external operation a second time.

## Implementation

`emulator.bus.mcs80_transaction` now provides:

- `MCS80TransactionBus`
- `MCS80TransactionPlan`
- `MCS80PlanningBus`
- `MCS80ReplayBus`

The existing `_8080PlanningBus` and `_8080ReplayBus` names remain as
compatibility wrappers, so existing tests and callers do not need to change.

The shared transaction plan performs address/port and write-value validation
when replaying. This prevents an architectural execution path from silently
consuming a different bus operation than the one that was timed.

The 8080 timed-instruction path now owns an `MCS80TransactionPlan`; its T3
commit point uses the shared commitment routine and its final architectural
execution uses the plan's replay bus.

The 8085 timed path inherits the same native transaction boundary through its
existing 8080-derived execution machinery while retaining its 8085-specific
T-state adaptation and control-line behavior.

## Boundary rules

- `peek_*()` is planning/inspection and must not consume device state.
- `read_*()` and `write_*()` are committed bus operations.
- Committed reads must still return the value observed during planning; a
  change before T3 is treated as a timing/execution error.
- Committed writes are emitted through the normal bus transaction observers.
- Replay is internal architectural execution and emits no second external bus
  transaction.

## Validation

Dedicated tests cover:

- shared planning without commitment;
- ordered commitment of memory and I/O transactions;
- replay address/port validation;
- replay write-value validation.

The full regression suite is required before the Phase 10-73 archive is
considered complete.
