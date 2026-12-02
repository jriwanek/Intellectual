# Intel 8080 timing foundation

This step establishes the timing vocabulary and instruction-level timing metadata needed for the later cycle-accurate 8080 execution model.

## Machine-cycle taxonomy

The timing layer distinguishes the 8080 machine-cycle classes used by the
processor/system interface:

- `FETCH`
- `MEMORY_READ`
- `MEMORY_WRITE`
- `STACK_READ`
- `STACK_WRITE`
- `INPUT`
- `OUTPUT`
- `INTERRUPT`
- `HALT` / `HALT_INTERRUPT`
- `INTERNAL`

The Intel 8080 manual describes instruction cycles as one or more machine
cycles, with each machine cycle containing three to five active states (`T1`,
`T2`, `T3`, `T4`, `T5`) and optional wait states. The first machine cycle is
always the instruction fetch. citeturn0search1turn0search19

## Instruction timing metadata

`emulator/cpu/intel8080/timing.py` now provides:

- `Intel8080MachineCycle`
- `Intel8080State`
- `Intel8080InstructionTiming`
- `instruction_timing()`

The table covers all 256 opcode values, including the undefined encodings
currently treated as one-byte NOPs by the functional core. It records the
documented baseline machine-cycle count and total state count, with explicit
`taken` variants for conditional CALL and RET.

Representative documented values include 4 states for NOP, 7 for MVI r, 10 for
MVI M, 13 for LDA/STA, 16 for LHLD/SHLD, 17 for CALL, 18 for XTHL, 10 for IN/OUT,
and 7 for HLT. The Intel manual gives 17 states for CALL and 18 for XTHL, and
describes HLT as a 7-state instruction. citeturn2view0

## Scope boundary

This is **not yet the cycle-accurate execution engine**. The functional CPU
continues to execute instructions atomically. The next timing step will drive
individual T-states, sample READY during the appropriate machine-cycle window,
insert `TW` wait states, and expose bus/control transitions. The Intel manual
explicitly specifies READY sampling and wait-state insertion during machine
cycles. citeturn0search1turn0search3
