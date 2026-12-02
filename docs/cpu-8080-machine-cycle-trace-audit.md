# 8080 Machine-Cycle Trace Audit

Phase 10-28 closes a gap in the native timing validation: the existing tests
verified total T-state counts and selected control signals, but did not verify
the complete machine-cycle sequence emitted by every opcode.

## Changes

- Audited the T1 machine-cycle sequence for all 256 opcode values.
- Audited both taken and not-taken paths for conditional CALL/RET families.
- Verified that every machine-cycle T1 event asserts SYNC.
- Verified every T1 status word against the named machine-cycle status table.
- Corrected the timing metadata for `LHLD` (`2A`).  `LHLD` performs four
  memory-read machine cycles after its instruction fetch; it does not perform
  the two memory-write cycles used by `SHLD` (`22`).

## Result

The native executor's externally visible machine-cycle ordering now has an
exhaustive regression test against the documented timing metadata.  This is
still a digital CPU/bus model: the original 8080 two-phase clock waveform and
analog propagation delays are outside the emulator's scope.
