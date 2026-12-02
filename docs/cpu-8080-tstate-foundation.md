# Intel 8080 T-state timing foundation

This step extends the Phase 10-4 timing metadata into an explicit 8080 machine-state event model.

## Implemented

- `Intel8080TimingEvent` represents one externally observable machine state.
- The event model exposes:
  - machine-cycle class;
  - T1/T2/TW/T3/T4/T5 state;
  - address and data fields;
  - 8080 status byte;
  - SYNC, DBIN, WR, and WAIT-equivalent control indications;
  - READY state.
- The documented 8080 status-byte encoding is implemented for all machine-cycle classes.
- `iter_timing_events()` generates the baseline state sequence for the existing instruction timing metadata.
- READY is sampled after T2; a low sample inserts one or more TW states before T3.
- T4/T5 are emitted when the instruction-level timing metadata allocates those states.
- The existing functional CPU execution path remains unchanged.

## Transaction integration

The timing layer now includes an integration bridge through `Intel8080.timed_step()`. It executes one instruction using the existing functional core while subscribing to the MCS-80 bus transaction stream. The resulting memory/I/O operations are attached to the appropriate machine-cycle T3 events, including the actual address, transferred byte, and read/write operation. This establishes a single trace vocabulary for architectural bus activity without duplicating transactions.

## Deliberate boundary

This is a timing-engine foundation, not yet a cycle-accurate CPU execution engine. The generated events are not yet responsible for performing the corresponding memory/I/O transaction or architectural micro-operation. In particular, this step does not claim complete cycle accuracy for:

- per-T-state architectural state transitions;
- true per-T-state architectural state transitions;
- direct memory and I/O reads/writes from the T-state engine itself;
- interrupt-acknowledge sequencing;
- HALT/HALT-INTERRUPT state behavior;
- HOLD/HLDA;
- two-phase clock edge behavior.

The native execution path has now been extended through the complete 256-opcode space. The seven undocumented 8080 NOP encodings are four-state FETCH-only operations; the five control-flow aliases use their full native bus sequences. The compatibility/planning bridge is no longer selected by opcode. The 8085 retains one-byte NOP timing for all twelve undocumented bytes.

## Phase 10-54 closure

A dedicated coverage test verifies that every opcode selects `_Intel8080NativeTimedInstruction`. The seven 8080 undocumented NOP encodings (`08h`, `10h`, `18h`, `20h`, `28h`, `30h`, and `38h`) are verified as four-state FETCH cycles with one-byte PC advancement. The five undocumented control-flow aliases use native JMP (`CBh`), RET (`D9h`), and CALL (`DDh`, `EDh`, `FDh`) machine-cycle sequences, with 10T/10T/17T timing respectively.

Validation for this increment: **67 passed** across the new native-coverage tests and the existing 8080 cycle/timing suites.

## Historical basis

Intel's MCS-80/8080 documentation defines machine cycles as sequences beginning with T1/T2/T3, with optional TW wait states and instruction-dependent T4/T5 states. READY is sampled during T2, and a low READY condition causes TW states until READY is available. The same documentation defines the eight-bit status word emitted during SYNC at the start of each machine cycle.

The implementation follows those documented categories while deliberately keeping the current Python model at the digital event level rather than attempting to reproduce analog clock-generator timing.
