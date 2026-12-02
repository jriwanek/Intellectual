# Multi-CPU GUI Support

Phase 5-3 extends the GUI workbench from an 8008-only frontend to a shared
Intel 4004, 4040, and 8008 debugger interface.

## Implemented

- `EmulatorController` can select Intel 4004, 4040, or 8008.
- CPU-specific address widths and program-memory sizes are respected.
- Binary loading uses the selected CPU's program-memory limit.
- Common register/flag inspection works with all three CPUs.
- Common stepping, running, breakpoints, reset, and state save/load are retained.
- 4004 and 4040 machine composition roots were added.
- 4004/4040 program memory is exposed through the generic memory bus for GUI tooling.
- 8008 retains its timing/bus trace support.
- The GUI CPU selector switches machines without introducing Qt into emulator core code.
- 4004 and 4040 use the validated MCS-4/MCS-40 execution cores rather than a GUI-specific implementation.

## Compatibility

The debugger remains capability-driven at the controller boundary. The GUI can
therefore hide controls that do not apply to a selected processor instead of
pretending that all three CPUs have identical hardware.

## Validation

The targeted multi-CPU GUI/controller and regression suite passes with **165 tests**.

This phase does not require the 4004 or 4040 to expose the 8008's cycle-level
bus trace. Their existing architecture-specific execution and state models are
preserved; CPU-specific timing visualization can be added independently.
