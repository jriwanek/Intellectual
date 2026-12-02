# Intel 8080 status/control trace conformance

Phase 10-26 tightens the native 8080 timing model around the external status and control interface.

## Status-word decoding

`Intel8080StatusBit` now names the eight status-word bits exposed on the 8080 data bus during SYNC. `decode_status()` provides a direct way for timing consumers and tests to inspect those bits without relying on hexadecimal literals.

The native trace is checked against the documented machine-cycle classes for instruction fetch, memory read/write, stack read/write, input/output, interrupt acknowledge, HALT, and HALT+interrupt status.

## Control-signal invariants

The trace now has explicit regression coverage for the mutually exclusive DBIN and WRITE controls, READY/TW behavior, interrupt acknowledge, HALT status, and RESET. RESET must not leave stale HLDA or bus-floating indications in its three-state trace.

The implementation remains a digital timing model: analog propagation delays and the exact phase-level pin transition delays are outside this emulator's scope. Intel documents the status word as being presented at the beginning of each machine cycle during SYNC, and defines D0 as interrupt acknowledge, D1 as write/read indication, D2 as stack access, D3 as HALT acknowledge, D4 as output, D5 as M1, D6 as input, and D7 as memory read. citeturn1search0turn1search26
