# Z80 timing-profile dispatch table

## Dispatch coverage

`_refine_instruction_timing()` now selects every fixed instruction profile from
immutable declarative lookup tables. The tables use `(prefix, opcode)` keys:

| Table | Coverage |
| --- | --- |
| `_Z80_FIXED_BASE_TIMING_PROFILES` | All fixed unprefixed base opcodes |
| `_Z80_PREFIXED_TIMING_PROFILES` | All fixed DD/FD, CB and ED forms |
| `_Z80_INDEXED_CB_TIMING_PROFILES` | All 256 final opcodes for each of DD-CB and FD-CB |

The base and DD/FD tables intentionally omit only conditional control-flow
opcodes, prefix bytes, and operations whose cycle sequence depends on a runtime
repeat decision. The CB table contains all 256 sub-opcodes. The ED table
contains all 256 sub-opcodes except the 16 block-transfer, block-search and
block-I/O repeat forms; those are handled by the runtime block-operation
planner. The indexed-CB table distinguishes BIT from read-modify-write forms
so the final memory-write cycle is present only where required.

DD/FD profiles include the effective index-prefix M1 cycle. For repeated
DD/FD prefixes, the decoder's last-prefix-wins rule selects the table row and
each earlier prefix contributes one additional 4T M1 cycle. DD/FD prefixes
before ED are ignored semantically but remain explicit M1 cycles; the ED
profile is still selected from the same table. DDCB/FDCB uses the indexed-CB
table, with the final opcode fetched as an ordinary memory read rather than M1.

## Runtime-dependent profiles

Only the following cases remain outside fixed lookup tables:

- Conditional CALL and RET, selected from the observed taken/not-taken bus
  sequence.
- JR conditions and DJNZ, selected from the executed branch outcome.
- LDIR/LDDR, CPIR/CPDR, INIR/INDR and OTIR/OTDR, selected from the actual
  repeat/termination outcome.

For DD/FD-prefixed control flow, every ignored prefix remains a separate 4T M1
cycle before the same runtime-dependent base instruction profile. For ignored
DD/FD prefixes before ED block instructions, the repeat decision is anchored
to the ED prefix address because repeating ED instructions rewind to that
address, not to an ignored index prefix.

The timing-event applier remains responsible for ordered bus-event matching,
WAIT extension, and intrinsic T-states. A profile mismatch is an error rather
than a silent fallback.

## Validation

`tests/cpu/test_z80_bus_trace_regressions.py` asserts exact lookup-table
coverage and sweeps base, CB, ED, DD, FD, DD/FD-before-ED, DDCB/FDCB, and mixed
repeated-prefix forms. The sweep includes runtime branch and block-opcode
forms in both taken/repeating and not-taken/terminal states. It compares
`step()`, the sum of `step_timed()` events, and the per-T-state trace.
