# 8080 RESET/HOLD/INT arbitration

## Scope

This step closes the interaction gap between the three externally controlled
8080 states that can supersede ordinary instruction execution: RESET, HOLD,
and INT.

## RESET priority

RESET is checked before interrupt acceptance by both the functional and native
timed entry points. Applying RESET clears the interrupt-enable state, pending
interrupt request, HALT state, and HLDA state while preserving the working
registers and flags established in Phase 10-23.

## HOLD versus INT

Intel documents that an interrupt request is not honored while the CPU is in
the HOLD state. The emulator therefore treats an asserted `hlda` as a bus
ownership state that blocks functional interrupt acceptance and prevents a new
native timed instruction from being started until HOLD is released.

A pending interrupt is retained while HLDA is active. Releasing HOLD does not
clear the request; the next eligible instruction boundary can accept it.

## Native timed behavior

An already-running native timed instruction remains responsible for entering
and leaving its HOLD state. This step does not replay or restart that session.
It only fixes arbitration at the CPU entry boundary and the functional
instruction path.

## Validation

Regression tests cover:

- pending enabled INT while HLDA is active;
- preservation of the pending interrupt during HOLD;
- rejection of a new timed instruction while HLDA is active;
- RESET overriding both HLDA and a pending interrupt;
- execution of the pending interrupt after HOLD is released.
