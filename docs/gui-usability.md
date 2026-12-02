# GUI Usability and Polish

## Scope

Phase 5-5 turns the multi-CPU GUI into a practical desktop workbench while keeping the emulator core independent of Qt.

## Changes

- Added File, Run, and View menus with keyboard shortcuts.
- Persisted window geometry and dock/window state through `QSettings`.
- Added editable debugger register values for 4004, 4040, and 8008 architectural state exposed by `registers()`.
- Register edits are width-checked and routed through the controller rather than directly coupling widgets to CPU implementation details.
- Memory and debugger address formatting now follows the selected CPU address width instead of assuming 16-bit addresses.
- Existing breakpoints, binary loading, state save/load, hardware controls, and 8008 bus tracing remain available.
- 4004/4040 and 8008 continue to share the same workbench rather than separate GUI implementations.

## Validation

The targeted GUI/controller, debugger, framework, and CPU regression suite passes with 171 tests.

The GUI dependency remains optional; the core emulator and tests do not require PyQt6.
