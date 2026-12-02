# MCS-80/85 Bus-State Persistence Boundary

## Scope

This phase closes a machine-layer state-management gap in the common `MCS80Bus` used by the Intel 8080 and 8085 machine compositions.

The bus exposes externally meaningful controls that are not part of the CPU register file:

- `READY`
- `HOLD`
- `RESET`
- configured bus wait-state count

The bus state must survive a machine save/load operation when an execution snapshot is taken at a bus boundary.

## Implementation

`MCS80Bus` now:

- serializes `HOLD` in addition to its existing external-control state;
- provides `reset_bus()` to restore external controls to their inactive defaults;
- preserves backward compatibility with older saved states that do not contain `HOLD`.

The Intel 8080 and Intel 8085 machine compositions now:

- reset the shared MCS-80 bus controls as part of machine reset;
- include the shared bus state in machine save state;
- restore the shared bus state during machine load state.

The bus object is the same object supplied to the CPU, so restoring this state does not create a second or detached bus model.

## Regression coverage

`tests/cpu/test_mcs80_bus_state.py` verifies:

1. direct `MCS80Bus` state round-trip for READY/HOLD/RESET/wait-state controls;
2. direct bus reset behavior;
3. 8080 machine save/load preservation of bus controls;
4. 8085 machine save/load preservation of bus controls;
5. 8080 and 8085 machine reset clearing of bus controls.

## Validation result

Full suite:

```text
1030 passed, 3 skipped in 14.28s
```

This is emulator-level state/persistence validation. It does not constitute physical-hardware timing validation.
