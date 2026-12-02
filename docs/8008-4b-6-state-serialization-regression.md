# Intel 8008 Phase 4b-6 — State Serialization and Regression

## Scope

Phase 4b-6 verifies that the 8008 CPU and MCS-8 bus can save and restore all mutable emulator state without aliasing, loss of information, or changes to deterministic execution.

## CPU state

`Intel8008.save_state()` captures:

- 14-bit program counter
- A, B, C, D, E, H, and L registers
- CY, Z, S, and P flags
- all eight 14-bit stack entries
- stack depth
- HALT/STOPPED state
- pending interrupt state

`load_state()` restores these fields and masks register, address, and flag values to their hardware widths.

The eight-entry address stack matches the 8008 hardware model: one current PC plus seven saved levels. When capacity is exceeded, the oldest level is discarded as the stack pointer recycles. citeturn0search0turn0search14

## Bus state

`MCS8Bus.save_state()` captures:

- all 16 KiB of program memory
- all 32 I/O port latches
- the configured interrupt opcode

Memory and port state is serialized as immutable `bytes`, so modifying the live bus after a snapshot cannot modify the snapshot.

## Conformance tests

The Phase 4b-6 tests verify:

1. Complete CPU state round-trip.
2. Snapshot independence from CPU register/stack lists.
3. 14-bit, 8-bit, and one-bit state masking on restore.
4. Rejection of invalid register and stack sizes.
5. Rejection of invalid stack depth.
6. Deterministic execution after save/restore from the same PC and register state.
7. Complete bus state round-trip.
8. Snapshot independence from program memory and I/O ports.
9. Rejection of invalid program-memory and port sizes.

## Results

Dedicated Intel 8008 test module:

**56 passed in 5.62 seconds**

CPU regression across Intel 4004, Intel 4040, and Intel 8008:

**89 passed in 5.56 seconds**

## Boundary with Phase 4c

This checkpoint verifies logical state persistence, not cycle-by-cycle external bus state. T1/T2/T3/T4/T5 timing, READY/WAIT insertion, and externally observable bus sequencing remain Phase 4c work. The 8008 hardware uses an eight-word, 14-bit internal address stack and a typical five-state instruction cycle, with WAIT and STOPPED states controlled separately. citeturn0search1
