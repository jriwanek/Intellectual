# Native 8080 memory and register-pair timing

This increment extends the native per-T-state 8080 executor beyond the byte-wide
ALU/data-path slice.

## Native instruction families

The stateful executor now performs architectural work directly at the relevant
T-state for:

- `LXI` register-pair immediate loads
- `INX` / `DCX`
- `STAX` / `LDAX`
- `LDA` / `STA`
- `LHLD` / `SHLD`

The external memory accesses occur at the corresponding T3 of each machine
cycle. Multi-byte address operands are fetched as separate MEMORY READ cycles,
and the direct-memory instructions expose each data transfer as its own
MEMORY READ or MEMORY WRITE cycle.

## Timing coverage

The native path now exercises the documented instruction lengths for these
families, including:

- `LXI`: 10 states
- `INX` / `DCX`: 5 states
- `STAX` / `LDAX`: 7 states
- `LDA` / `STA`: 13 states
- `LHLD` / `SHLD`: 16 states

READY/TW handling remains shared with the previously implemented native
T-state executor.

## Architectural commit behavior

Register-pair updates and direct-memory transfers are performed during their
actual machine-cycle operations rather than by replaying the completed
instruction through the functional interpreter. The program counter is
advanced only when the complete timed instruction finishes.

## Validation

The dedicated 8080 suite and the complete emulator suite were run after this
increment.

```text
755 passed, 1 skipped
```

`compileall` also succeeds.
