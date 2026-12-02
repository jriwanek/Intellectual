# Execution Control

Intellectual now has a unified execution-control model for the 4004, 4040, and 8008 workbench.

## Execution state

The controller exposes explicit `paused` and `running` states. GUI Run/Pause and Continue operations use these states rather than inferring execution state solely from the Qt timer.

## Breakpoints and watchpoints

`BreakpointManager` now uses a common `Breakpoint` record with:

- execution, memory-read, memory-write, I/O-read, and I/O-write kinds;
- enabled state;
- conditional expression;
- hit count;
- ignore count;
- temporary flag;
- access size.

Run-to-cursor creates a temporary execution breakpoint and removes it when the operation completes.

## Call-stack-aware stepping

CPU capabilities explicitly advertise whether call-stack-aware step-over and step-out are meaningful. The current 4004/4040 hardware stacks and the 8008 seven-level call stack all qualify.

Step-over recognizes architectural call instructions and runs through the called routine to the instruction following the call. Step-out runs until the current hardware call-stack depth decreases.

This remains a debugger facility; CPU-specific opcode knowledge stays in the controller/CPU adapters rather than the generic breakpoint model.

## GUI

The main workbench now exposes:

- Run / Pause
- Continue
- Step
- Step Over
- Step Out
- Run to Cursor
- T-State Trace

The existing keyboard/menu execution commands remain available.
