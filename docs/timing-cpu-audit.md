# CPU Timing Audit

## Scope

This phase formalizes the timing information already used by the three CPU
cores without changing the machine-wide clock unit. The purpose is to separate
historical timing facts from the current instruction-step API so that the later
memory/device timing phases can introduce a unified clock model without an
implicit unit change.

## Intel 4004

The MCS-4 documentation defines an instruction cycle as **8 clock periods**.
One-word instructions consume one instruction cycle; two-word instructions
consume two instruction cycles, or **16 clock periods**. At the documented
750 kHz clock this corresponds to approximately 10.8 us and 21.6 us.

The core now exposes the eight documented phases:

`A1 A2 A3 M1 M2 X1 X2 X3`

`trace_next_instruction()` returns one event for each phase and includes the
instruction PC and instruction-cycle number. `instruction_clock_periods()`
provides the architectural clock-period count directly.

The implementation does not yet claim pin-accurate 4004 bus timing. The phase
labels provide the documented eight-period instruction schedule; detailed
ROM/RAM/IO bus transactions remain a later device-timing concern.

## Intel 4040

The 4040 inherits the MCS-4 eight-clock instruction-cycle organization. Its
additional HLT, interrupt, register-bank, ROM-bank, and programmable-memory
instructions are currently single-cycle instructions. Two-word instructions
retain the 16-clock timing of the 4004 family.

The 4040 therefore uses the same eight-phase timing representation as the
4004. Interrupt acceptance and stopped-state behavior are architectural CPU
state transitions; their external bus timing is not yet represented as a
separate 4040 pin-level trace.

## Intel 8008

The Intel 8008 documentation defines processor states `T1`, `T1I`, `T2`,
`WAIT`, `T3`, `STOPPED`, `T4`, and `T5`. A processor state lasts **two clock
periods**. A normal machine cycle therefore contains 6, 8, or 10 clock
periods depending on whether the optional T4/T5 execution states are present.
Multi-cycle instructions concatenate machine cycles, and READY can insert
additional WAIT states.

The existing metadata records the number of processor states for each opcode.
The timing layer now also exposes `clock_periods_for_states(states)`, which
converts those architectural states to the underlying two-phase clock-period
count without changing the existing `step()` return-value convention.

The 8008 bus trace remains T-state based. WAIT and STOPPED are represented as
states because their duration can depend on external conditions.

## Definition of “cycle accurate” for this project

For Phase 5-24, timing accuracy is defined as follows:

1. **4004/4040:** correct documented instruction-cycle length and eight-phase
   instruction schedule.
2. **8008:** correct documented T-state sequence, machine-cycle count,
   instruction-state count, interrupt T1I behavior, and READY/WAIT insertion.
3. **Not yet claimed:** analog clock waveform accuracy, setup/hold timing,
   individual RAM/ROM propagation delays, or exact peripheral pin timing.

The machine-wide `Clock` remains an abstract cycle counter for now. Phase 5-26
will establish the unified relationship between CPU clock periods, T-states,
bus transactions, and peripheral/device cycles.

## Historical cross-check

The Intel MCS-4 manual states that one-word 4004 instructions require 8 clock
periods and two-word instructions require 16. The same manual describes the
normal 8-period sequence as three address periods, two instruction-fetch
periods, and three execution periods.

The Intel 8008 Users Manual states that a typical processor cycle consists of
T1, T2, T3, T4 and T5, and that two clock periods are required for each state.
It also documents T1I for interrupt acknowledgement and WAIT for READY-based
memory synchronization.

References used for this audit:

- Intel, *MCS-4 Micro Computer Set 4004 Users Manual* (1973).
- Intel, *8008/8008-1 Microprocessors Users Manual*, November 1973.
