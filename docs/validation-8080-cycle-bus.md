# Intel 8080 cycle/bus timing validation

## Scope

This checkpoint validates the implemented Intel 8080 timing model against an
independent instruction-timing table derived from Intel documentation. Intel's
MCS-80 manual states that an 8080 instruction takes one to five machine cycles,
that status is presented on the data bus during SYNC, and defines the status
bits for fetch, memory, stack, I/O, interrupt acknowledge, and HALT cycles.
The Intel system hardware reference further describes each machine cycle as
three to five active states and identifies T1 as the state where SYNC and the
status word are issued. citeturn0search22turn0search23

## Validation performed

- Independent expected state counts for all 256 opcode values.
- Independent machine-cycle sequences for all 256 opcode values.
- Both taken and not-taken paths for conditional CALL and conditional RET.
- HALT's separate HALT acknowledge cycle.
- Status-word equality at every externally visible T1.
- SYNC assertion at every external machine-cycle T1.
- DBIN/WRITE direction checks at every T3.
- Existing READY/WAIT, HOLD/HLDA, RESET, interrupt, and detailed timing tests
  remain part of the full regression suite rather than being replaced by this
  checkpoint.

The reference timing values include the documented 8080 distinctions such as
4-state register operations, 5-state register/control operations, 7-state
immediate or register-memory operations, 10-state direct/control operations,
13/16-state direct-memory operations, 17-state CALL, and 18-state XTHL.
Independent published opcode tables agree with these values. citeturn1search0turn1search26

## Result

**Phase 10-51: PASS**

Dedicated validation: **3 tests passed**, covering all 256 opcodes plus both conditional CALL/RET paths and the external status/control invariants.

The full project suite is required before this checkpoint is archived.
