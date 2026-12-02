# MCS-80/85 transaction commitment session

## Scope

Phase 10-74 formalizes the commitment side of the common MCS-80/85 bus
transaction model introduced in Phase 10-73.

The transaction plan already separated non-consuming planning from real bus
access. This phase adds a stateful commitment session so a timed executor can
advance through the planned memory/I/O operations without maintaining its own
transaction cursor.

## Implementation

`emulator/bus/mcs80_transaction.py` now provides `MCS80TransactionSession`.

The session owns:

- the transaction plan;
- the real MCS-80 transaction bus;
- the current transaction index;
- `remaining` and `complete` state;
- incremental `commit_next()` operation;
- `assert_complete()` validation.

`MCS80TransactionPlan.commit_all()` now uses the same session machinery rather
than maintaining a separate commitment loop.

The 8080 timed instruction executor now uses this session for its T3
commitment boundary. The existing `_8080PlanningBus` and `_8080ReplayBus`
compatibility classes remain unchanged at the public/import level.

The 8085 timing implementation continues to retain its 8085-specific timing
translation and state-count adaptation. It therefore does not acquire an
unjustified second 8085-specific transaction implementation.

## Important boundary

The session does not perform architectural execution. Its responsibilities are
limited to committing already-planned bus operations in order. Architectural
replay remains a separate step.

This preserves the project-wide distinction:

```text
peek / plan
    -> transaction plan
    -> timed commitment
    -> architectural replay
```

A plan cannot silently finish with uncommitted operations: the timed 8080
session asserts completion before the instruction is considered complete.

## Validation

Added regression coverage for:

- incremental commitment;
- transaction cursor/remaining count;
- completion state;
- incomplete-plan detection;
- existing transaction ordering and replay behavior.

Full suite:

```text
1054 passed, 3 skipped
```

## Phase result

**Phase 10-74: PASS**

The common transaction boundary is now stateful on both sides of the
planning/commitment separation, while the 8085-specific timing layer remains
free to retain its documented timing adaptations.
