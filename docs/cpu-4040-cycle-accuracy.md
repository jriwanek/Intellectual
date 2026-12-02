# Intel 4040 hardening and cycle-accurate timing

## Scope

The Intel 4040 is treated as a cycle-accurate MCS-40 processor at the same
machine-cycle/phase level established for the 4004 and the later 8008 timing
work.

A normal one-cycle instruction consists of A1, A2, A3, M1, M2, X1, X2 and X3
(8 clock periods). Two-cycle instructions produce 16 clock periods.

The MCS-40 documentation additionally describes special interrupt and halt
behavior. Intellectual therefore does not model interrupt acceptance as an
ordinary one-cycle instruction. At the instruction-boundary abstraction used
by the CPU API, interrupt entry is represented by three complete machine
cycles (24 clock periods), with timing events marked `event_type="interrupt"`.

HLT leaves the processor stopped while machine clocks continue to run. Each
subsequent CPU step while halted represents an 8-clock NOP-equivalent timing
cycle without advancing the program counter.

## ROM bank switching

DB0 and DB1 do not change the active ROM bank immediately. The 4040 manual
specifies that the designation takes effect on the third instruction cycle
following execution. Intellectual now keeps the requested bank pending for
three machine cycles. Interrupt, halt and stop recognition is suppressed
while the bank-change delay is active, as required by the MCS-40 timing model.

The pending bank and remaining delay are included in CPU state serialization.

## GUI integration fixes

The generic controller trace path for 4004/4040 now uses `Machine.step()` so
trace execution advances the machine clock and attached devices exactly like
ordinary execution. The GUI T-State Trace action now selects the Bus Trace tab
directly instead of relying on a non-existent widget lookup.

The desktop window/settings branding is now **Intellectual**.

## Validation

Tests cover:

- 4040 cycle-accurate capability declaration
- 8-phase single-cycle timing
- 16-phase double-cycle timing
- HLT's continuing 8-clock cycles
- three-cycle interrupt entry
- delayed DB0/DB1 ROM bank switching
- trace execution through the generic machine timing path

The supplied `errorlog.txt` and `errorlog2.txt` identified two PyQt6 API
compatibility errors in `SourceEditor`: `FullWidthSelection` belongs to
`QTextFormat.Property`, and `ExtraSelection` is provided by `QTextEdit`, not
`QPlainTextEdit`. Both were corrected. The GUI code was also searched for
related Qt5-style API usage; the remaining Qt6 enum/API usage is explicit.
Runtime GUI tests remain conditional because PyQt6 is an optional dependency
and is not installed in the development environment used for this build.
