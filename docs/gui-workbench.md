# Emulator Workbench

Phase 5-2 turns the initial PyQt6 frontend into a development/debugging workbench.

## Features

- CPU register and flag inspection.
- Editable 16 KiB 8008 memory view with address navigation.
- Table-driven 8008 disassembly around the program counter.
- Address breakpoints with enable state and hit counts.
- Run/stop and single-instruction execution with breakpoint stopping.
- 8008 T-state/bus trace display, plus per-T-state bus traces for the 8080,
  8085 and Z80.
- READY, WAIT-state and interrupt opcode/vector controls for the 8008, 8080,
  8085 and Z80; the Z80 exposes a maskable INT request/clear control.
- Existing binary and state save/load controls retained.
- Debugger logic is implemented without a Qt dependency, allowing unit testing independently of the GUI.

## Architecture

`EmulatorController` remains the boundary between Qt and the emulator core. Breakpoints and disassembly live under `emulator.debug`, while the PyQt6 widgets only present and manipulate that state.

The 8008 retains its architecture-specific state/bus trace. The 8080, 8085 and
Z80 expose their existing timing models through a shared T-state trace view.
The 8080/8085 trace uses their timed-instruction sessions for configured
WAIT states and bounded READY-low sampling; the ordinary functional run path
is not a persistent external READY-stall session. The Z80 uses its existing
sampled WAIT model. The 4004
and 4040 retain their MCS-4 hardware controls and do not expose these flat-bus
signals.
