# Intel 8080 stateful T-state execution bridge

Phase 10-6 moves the 8080 timing model beyond a post-execution trace. A timed
instruction can now be opened as a stateful session and advanced one modeled
T-state at a time.

## Execution model

The session uses a planning/replay boundary as an intermediate implementation:

1. The instruction is executed once against a non-observing planning bus.
2. The architectural state is restored immediately after planning.
3. The planned bus transactions are associated with the documented machine
   cycles.
4. Advancing the session reaches each machine-cycle T3 independently.
5. The corresponding transaction is performed on the real MCS-80 bus at T3.
6. After the final T-state, the instruction is replayed against a transaction
   replay bus so that architectural state is committed without performing the
   external bus operations a second time.

This establishes the important externally visible ordering: a memory or I/O
transaction occurs at its T3 rather than being generated only after an atomic
instruction has completed.

## Scope and limitations

This is an intermediate step, not yet the final cycle-accurate 8080 core. The
planning/replay mechanism means that architectural micro-operations are still
committed as one instruction at the end of the session. It also currently
requires non-observing `peek_program`/`peek_port` access for planning.

READY/WAIT handling remains an explicit timing-layer concern. The historical
8080 documentation states that READY is sampled during T2/TW and that low READY
causes TW states to be inserted until READY is sampled high. The next increment
will make that state progression persistent rather than treating a wait as a
trace insertion. Intel 8080 Microcomputer Systems User Manual (1975).

## Validation

The stateful session was tested for:

- instruction fetch occurring at FETCH/T3;
- MVI operand reads occurring at the operand MEMORY READ/T3;
- MOV M,A writes occurring at MEMORY WRITE/T3;
- architectural state remaining unchanged until the final T-state commit;
- preservation of the existing atomic 8080 instruction behavior.

The full project test suite remains the authoritative regression check.
