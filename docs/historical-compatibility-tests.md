# Historical Compatibility Tests

Phase 5-29 adds end-to-end compatibility tests based on documented Intel/MCS programming examples and period-compatible peripheral usage patterns.

## 4004 reference program

The test `test_4004_historical_bcd_addition_reference_program` implements the compact MCS-4 BCD-addition example:

- initialize R0/R1 with 8 and 7
- add the two digits
- execute DAA
- save the result and decimal carry in a register pair
- enter the terminal loop

This follows the published MCS-4 BCD-addition example and exercises multiple instructions as a program rather than as isolated opcode tests.

## 4040 reference sequence

The test `test_4040_interrupt_save_restore_reference_sequence` exercises the documented 4040 interrupt idiom:

1. enable interrupts
2. accept an interrupt at location 003
3. select the shadow register bank
4. save accumulator and carry/command state
5. restore state
6. execute BBS and return to the interrupted address

This specifically validates the 4040-only banked-register and interrupt-return behavior.

## 8008 reference program

The test `test_8008_historical_memory_search_reference_program` implements the Intel 8008 Users Manual Appendix III search routine for locating a period in a memory range. It covers indirect memory access, comparison, conditional jump, CALL/RET, and the H/L pointer increment subroutine.

## I/O and peripherals

Additional tests cover:

- MCS-8 input/output through an ASR-33/SIM8-style terminal mapping
- paper-tape reader and punch byte preservation
- cassette-to-terminal playback
- deterministic timing for the reference sequences

The physical electrical interfaces are not claimed to be transistor-level models. These tests validate the software-visible interface contracts implemented by the emulator.

## Historical references

- Intel MCS-4 Users Manual, programming examples including BCD arithmetic and RAM-oriented routines.
- Intel 8008/8008-1 Users Manual, Appendix III programming examples and MCS-8 terminal/tape software.
- Intel/MCS-40 4040 documentation for interrupt, bank switching, HLT, and BBS behavior.

The project tests intentionally keep only the portions needed for executable regression coverage rather than copying complete historical listings into the repository.
