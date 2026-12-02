# Intel 8080 HOLD/HLDA bus ownership

Phase 10-18 extends the native 8080 T-state executor with the external HOLD/HLDA bus-ownership mechanism.

## Implemented

- Added explicit 8080 HOLD/HLDA state to the timing vocabulary.
- Added `MCS80Bus.hold` as the external HOLD input and `Intel8080.hlda` as the observable acknowledgement state.
- Added `Intel8080.request_hold()` and `Intel8080.release_hold()` helpers.
- HOLD requests are considered only during T2/TW while READY is active, matching the documented 8080 recognition condition.
- The native timing session pauses at a machine-cycle boundary after the current cycle has completed, preserving the existing T3 transaction semantics.
- HLDA persists while HOLD remains asserted. Releasing HOLD resumes the suspended instruction/session at its next machine state.
- HOLD during HALT is supported and preserves the halted architectural state while the bus is released.
- HOLD/HLDA state is included in CPU serialization.

## Hardware timing basis

Intel documents HOLD as being recognized in HALT or in T2/TW with READY active. For memory-read and input cycles the documented acknowledgement point is T3; for memory-write and output cycles it is the state following T3. If acknowledgement occurs at T3 in a machine cycle requiring additional states, the 8080 continues through those states before fully stalling.

The software event model represents the resulting bus-ownership transition at the machine-cycle boundary. This keeps the existing native executor's real T3 transaction behavior intact while exposing HLDA explicitly. The analog clock-phase delays and physical bus float timing are outside this event model.

## Validation

The new HOLD tests cover:

- HOLD during instruction fetch;
- HOLD during memory read;
- HOLD during memory write;
- persistence of HLDA while HOLD remains asserted;
- release/resume;
- READY/TW interaction;
- HOLD while entering HALT.
