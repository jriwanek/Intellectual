# Intel 8085 multiplexed bus and ordinary machine cycles

This pass establishes the externally visible 8085 bus phases on top of the
native instruction timing engine.

## Bus phases

- `T1` exposes the complete 16-bit address through `address_bus` and the low
  address byte through `ad_bus`.
- `ALE` is asserted during `T1` for ordinary external bus cycles.
- `AD0-AD7` are represented by `ad_bus`; after `T1` they no longer carry the
  low address and may carry data during the active data phase.
- `A8-A15` are represented by the high byte of `address_bus`.
- `RD` and `WR` are asserted during `T2` and `T3` for their respective cycle
  classes.
- For output/write cycles, the data value is exposed on `ad_bus` during `T2`
  and `T3`.
- For input/read cycles, the returned data is exposed at `T3`, after the
  external device has supplied it.

`address_bus` and `ad_bus` are logical trace representations rather than
individual electrical pins. The model does not attempt to reproduce analog
signal propagation or bus capacitance.

## READY / wait states

A low READY input inserts `TW` states between `T2` and `T3`. The address phase
is not replayed and no memory/I/O transaction is performed until `T3`.

## Machine-cycle status

The 8085 `IO/M`, `S1`, and `S0` outputs remain attached to each event. The
ordinary cycle classes are FETCH, MEMORY_READ, MEMORY_WRITE, STACK_READ,
STACK_WRITE, INPUT, OUTPUT, and INTERRUPT_ACKNOWLEDGE.

## Validation

Regression coverage verifies opcode fetch, direct memory writes, I/O output,
multiplexed address/data phases, ALE boundaries, and READY wait insertion.
