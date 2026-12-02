# 8080 HLT and interrupt acknowledge timing

## Scope

This checkpoint moves two non-ordinary 8080 control paths into the native
T-state executor:

- HLT machine-cycle timing and entry into the halt state.
- Interrupt acknowledge timing when a functional interrupt request is
  accepted and the external source supplies a restart or CALL opcode.

The implementation remains deliberately separate from ordinary instruction
FETCH timing because the Intel 8080 exposes HLT and interrupt acknowledge as
distinct machine-cycle/status conditions.

## HLT

The native HLT sequence now consists of the documented seven states:

1. normal FETCH T1/T2/T3;
2. FETCH T4;
3. HALT T1/T2/T3.

The final HALT T3 event commits `cpu.halted = True`. The instruction's program
counter advances by one byte. READY-low behavior continues to insert persistent
TW states at the normal T2/WAIT boundary.

The Intel documentation describes HLT as entering the halt state after the
following machine-cycle timing and identifies interrupt and HOLD as external
ways to leave it. citeturn0search0turn0search12

## Interrupt acknowledge

An accepted interrupt now starts with an `INTERRUPT` machine cycle rather than
a normal memory FETCH. The first three states expose the interrupt status word
(`0x23`), and T3 obtains the opcode from the pending interrupt source instead
of reading program memory.

The native interrupt path supports the two historically important instruction
forms used to enter interrupt handlers:

- RST — pushes the interrupted PC and transfers to the restart vector.
- CALL — reads the target operand from memory without advancing the interrupted
  PC first, pushes the interrupted PC, and transfers to the supplied target.

Interrupt acceptance clears the pending request, clears interrupt enable, and
releases the CPU from HLT. The saved return address is the PC at which the
interrupt was accepted, not the address after the interrupt-supplied opcode.

Intel documents the interrupt acknowledge cycle as a distinct machine cycle in
which the external interrupt logic supplies the instruction opcode while DBIN
is active; the status information identifies the interrupt acknowledge
condition. citeturn1search1turn1search0

## HOLD boundary

HOLD/HLDA is intentionally not folded into this checkpoint. Intel documents
HOLD as an independently synchronized bus-release mechanism whose
acknowledgement point depends on whether the current machine cycle is a read,
input, write, or output cycle. citeturn0search14

That behavior requires explicit bus ownership state and therefore remains a
separate timing task.

## Validation

Dedicated tests cover:

- seven-state native HLT execution;
- HLT READY/WAIT insertion;
- interrupt acknowledgement of RST from HLT;
- interrupted-PC stack preservation for RST;
- interrupt-supplied CALL target acquisition;
- interrupted-PC preservation for CALL;
- interrupt-enable clearing and request consumption.

The full project test suite is used as the regression gate for this checkpoint.
