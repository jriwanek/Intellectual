# Native 8080 data-path T-state expansion

This increment extends the native per-T-state 8080 executor beyond the initial
NOP/MOV/MVI slice.

## Native instructions added

The stateful timing session now executes these additional instruction families
without the planning/replay bridge:

- `INR r` / `DCR r`
- `INR M` / `DCR M`
- register and memory ALU operations (`ADD` through `CMP`)
- immediate ALU operations (`ADI` through `CPI`)

For memory forms, the operand is transferred at the MEMORY READ T3, the
architectural operation is performed at the appropriate internal boundary, and
writes occur at the MEMORY WRITE T3.

## Timing-state coverage

The native event sequences now account for the documented T4/T5 states where
required, so the emitted state count matches the instruction timing metadata
for the converted slice. READY/TW insertion remains persistent and can occur
before each native machine-cycle T3.

## Architectural behavior

The native path reuses the established 8080 arithmetic/flag helpers, including
auxiliary carry, sign, zero, parity, and carry handling. `CMP` updates flags
without modifying the accumulator.

The program counter is committed only after the final T-state. Bus-visible
memory changes occur at their machine-cycle T3 rather than being replayed from
an instruction-level transaction plan.

## Remaining work

The planning/replay path is still retained for instruction families that have
not yet been converted to native micro-operations. This increment therefore
improves cycle accuracy for a larger instruction subset but does not yet make
the entire 8080 cycle accurate.

Historical timing basis: Intel MCS-80 Microcomputer Systems User's Manual,
September 1975, timing chapter and state-transition discussion.
