# Intel 8080 functional instruction coverage

This step completes the functional 8080 instruction set around the Phase 10-1
state and bus foundation. Cycle-accurate timing and interrupt acceptance are
handled in later Phase 10 work.

## Added coverage

- Register-pair indirect `STAX`/`LDAX` operations.
- Direct `LDA`, `STA`, `LHLD`, and `SHLD` transfers.
- `DAD`, `DAA`, `CMA`, `STC`, and `CMC`.
- `PCHL`, `SPHL`, `XTHL`, and `XCHG`.
- `PUSH`/`POP` for register pairs and PSW.
- Unconditional and conditional jumps, calls, returns, and `RST`.
- `IN`/`OUT` and `DI`/`EI`.
- The seven undocumented 8080 NOP encodings (`08h`, `10h`, `18h`, `20h`,
  `28h`, `30h`, `38h`) execute as one-byte NOPs.
- The five remaining undocumented encodings alias control flow on the 8080:
  `CBh` is `JMP a16`, `D9h` is `RET`, and `DDh`, `EDh`, and `FDh` are
  `CALL a16`. Their native T-state sessions use the corresponding JMP/RET/CALL
  bus sequences.
- The 8085 deliberately retains one-byte NOP behavior for all twelve bytes,
  including the five 8080 aliases. Its functional and timed paths are tested
  separately from the 8080 behavior.

## Reuse boundary

The implementation continues to use the shared eight-bit sign/zero/parity
primitive introduced for the 8008. The 8008 instruction decoder itself is not
shared because the two CPUs have materially different encodings, address
spaces, stacks, and flag sets.

## Explicitly deferred

- Interrupt request acceptance and restart sequencing.
- Cycle-accurate machine-cycle/T-state modeling.
- Exhaustive historical software and hardware conformance.
- 8085 implementation and integration.
