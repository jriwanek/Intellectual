# CPU-Z80-002 — Strict timing-profile application

## Implemented

`Z80._apply_timing_profile()` now consumes the non-internal bus events in
strict sequence. Each external profile entry must match the next bus event;
no forward search or event skipping is permitted. The applier also verifies
that every external bus event was consumed after the profile is applied.

A missing event, kind/order mismatch, or unconsumed trailing event raises a
descriptive `ValueError`. The applier no longer returns the original event list
with an empty per-T-state trace when a profile does not match.

## Validation

Direct regression tests cover truncated event streams, reordered event kinds,
and unexpected trailing events. The complete Z80 opcode-form timing sweep and
full project test suite are run for the patch.

## Deliberately deferred

The large opcode/prefix `if/elif` dispatch in `_refine_instruction_timing()`
is not changed here. Its conversion to a declarative `(prefix, opcode)`
profile table is a separate follow-up so that dispatch restructuring can be
reviewed independently of the stricter failure behavior.
