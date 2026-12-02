# Intel 8008 Phase 4c-3 — READY/WAIT Behavior

## Scope

Phase 4c-3 adds a deterministic external READY/WAIT model to the 8008 timing and bus-cycle trace layer. It does not attempt to model analog pin timing or clock-edge setup/hold constraints; those remain outside the Python architectural model.

## READY behavior

The MCS-8 bus model exposes `ready`, defaulting to `True`.

When `ready` is false at the T2-to-T3 boundary, the trace inserts a `WAIT` state before T3. The 8008 state code for WAIT is `S0/S1/S2 = 000`.

The bus model also exposes `wait_states` for deterministic emulation and testing. A positive value inserts that many WAIT states in every machine cycle. If `ready` is false with `wait_states == 0`, one WAIT state is inserted so the trace still represents the stalled cycle.

## Bus behavior during WAIT

WAIT occurs after T2 and before T3. T1 and T2 retain their cycle/address information; T3 does not occur until the wait interval has completed.

WAIT is represented by `Intel8008BusEvent` with:

- `state = WAIT`
- the current cycle type
- the current address
- no data transfer
- no direction

The corresponding `Intel8008StateEvent` has `wait=True`.

## Serialization

`MCS8Bus.save_state()` now preserves `ready` and `wait_states`, allowing deterministic timing state to survive a machine snapshot.

## Validation

The Phase 4c regression suite verifies:

- a single READY-low WAIT before T3;
- multiple deterministic WAIT states;
- WAIT insertion in both opcode-fetch and immediate-operand cycles;
- timing-trace WAIT reporting;
- READY/WAIT bus-state serialization.

Checkpoint result: **108 tests passed** across the 8008, 4004, 4040, and framework regression suites.

## Hardware reference

Intel's 8008 documentation defines the state code `000` as WAIT and describes READY as the mechanism that synchronizes the processor with slow memory, with WAIT occurring between T2 and T3. The documentation also states that a typical machine cycle contains T1, T2, T3, with T4/T5 used for instruction execution as required.
