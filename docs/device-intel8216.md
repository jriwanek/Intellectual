# Intel 8216 bidirectional bus driver

Phase 10-93 adds a standalone functional model of the Intel 8216 four-bit
non-inverting bidirectional bus driver.

## Documented device boundary

The Intel 8216 provides four channels with separate `DI0-DI3` input pins and
`DO0-DO3` output pins on one side and a shared `DB0-DB3` bidirectional bus on
the other. `CS` is the chip-select input and `DIEN` selects the active data
direction. With the device selected (`CS=0`), `DIEN=0` drives `DI` onto `DB`;
`DIEN=1` drives `DB` onto `DO`. When `CS=1`, both driven sides are high
impedance. The 8216 is non-inverting. citeturn494512search24turn494512search4

The device was intended for microprocessor system data-bus buffering. Intel
documentation explicitly describes direct use with the 8080 and 8008, and
documented early systems use 8216 devices between memory/I/O and the processor
bus. citeturn873888search17turn873888search5

## Implementation

`emulator/devices/bus8216.py` adds `Intel8216` with:

- four-bit packed `DI` input and `DB` input state
- active-low `CS` selection
- `DIEN` direction control
- `db_output` for the driven `DB` side, or `None` when high impedance
- `do_output` for the driven `DO` side, or `None` when high impedance
- deterministic reset
- non-consuming `peek()` of the two driven output groups
- save/load state

The model deliberately does not attempt to reproduce analog output voltage,
current-drive limits, propagation delay, or electrical bus contention. Those are
not required for the current standalone functional boundary.

No machine-specific adapter is added in this phase. This keeps the component
reusable between historically documented 8008/MCS-8 and MCS-80/85 topologies
without prematurely choosing a particular board-level wiring scheme.

## Tests

`tests/test_8216.py` covers:

1. DI-to-DB direction.
2. DB-to-DO direction.
3. Chip-select disabling of both driven sides.
4. Direction-control transitions.
5. Non-inverting transfer for all sixteen four-bit values.
6. Non-consuming inspection.
7. State round-trip.
8. Invalid-value rejection.

Focused validation: **8 passed**.

Full regression: **1155 passed, 3 skipped**.

## Deferred work

- machine-specific 8216 wiring for a documented MCS-8/8008 or MCS-80/85 board
- explicit electrical contention and drive-strength simulation
- 8216 propagation-delay timing model
- separate Intel 8226 inverting-driver model
