# Memory / Device Timing

## Scope

This phase adds a generic, deterministic timing contract for memory and I/O
accesses without changing the existing CPU `read`/`write` APIs.

## Device timing contract

Stateful devices may implement:

```text
access_wait_states(operation, offset) -> non-negative integer
```

`operation` is `read` or `write`. The default `Device` implementation returns
zero wait states. Existing protocol-compatible devices that do not implement
the hook therefore retain zero additional latency.

RAM supports independent read and write wait-state counts. ROM supports a
configurable read wait-state count; writes remain invalid.

## Bus behavior

`MemoryBus` and `IOBus` expose:

- `wait_states(...)` for a non-destructive timing query.
- `MemoryTransaction.wait_states` / `IOTransaction.wait_states` so observers
  can see the latency associated with the completed access.

Wait states are deterministic and are evaluated from the mapped device at the
same access offset/port. No host timing or wall-clock state is involved.

## CPU integration boundary

Phase 5-25 deliberately does **not** silently add device wait states to
`CPU.step()` return values. CPU-specific timing remains authoritative for
instruction execution, particularly the existing Intel 8008 READY/WAIT model.

The new bus timing information provides the required boundary for Phase 5-26,
where CPU bus cycles and device latency can be combined explicitly. This avoids
changing instruction timing merely because a generic memory device happens to
have a configured latency.

## Compatibility

- Existing devices default to zero wait states.
- Existing memory and I/O access methods retain their return signatures.
- Existing transaction observers continue to receive the same transaction
  objects, with `wait_states` defaulting to zero for legacy producers.
- MCS-4/MCS-8 compatibility buses remain usable without implementing the new
  device hook.

## Verification

The Phase 5-25 regression suite covers read/write memory latency, ROM latency,
I/O latency, non-destructive timing queries, and rejection of negative wait
states.
