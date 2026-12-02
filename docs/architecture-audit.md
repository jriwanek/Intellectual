# Final Architecture Audit

## Scope

The final audit checks the generic framework boundary, machine/device state model,
host-portable serialization, GUI/controller separation, documentation, and the
complete automated validation matrix.

## Generic architecture

- `emulator.core` and `emulator.bus` contain no direct Intel 4004/4040/8008 imports.
- `Machine` owns CPU, buses, clock, and attached devices through generic contracts.
- `CPUCapabilities` exposes architectural facts needed by generic tooling without
  selecting a concrete CPU implementation.
- MCS-specific buses remain below the concrete machine composition roots.

## Device lifecycle

`ASR33SerialConsole` and `MCS4SerialAdapter` now implement the common `Device`
contract. `Machine.close()` provides a generic lifecycle hook for devices that own
external observers. Paper-tape and cassette devices expose public `close()` methods
instead of requiring the GUI controller to manipulate private observer fields.

## State serialization

Machine state is now authoritative for serial console and MCS-4 serial-adapter state.
The controller no longer writes duplicate `_serial` and `_serial_adapter` top-level
state when creating new state/project files. Loading those fields remains supported
for older Phase 5 files.

Project state remains deterministic UTF-8 JSON/Base64, with legacy pickle loading
retained only as an explicit backward-compatibility boundary.

## Portability

Defined binary formats use explicit little-endian encoding where required. No
CPU-specific native-endian serialization was found in the generic/core layers.
Python byte and integer operations are host-independent.

## GUI/controller separation

The controller remains the Qt-independent application boundary. CPU-specific
disassembly and register handling stay in the controller because those operations
are debugger presentation services, not generic core responsibilities. The GUI
entry point is now explicit: `emulator.gui.__main__` imports `main()` from
`emulator.gui.main_window`, and `main_window.py` supplies that launcher.

The detailed 8008 trace path remains an intentionally CPU-specific diagnostic path.
It is separate from generic `Machine.step()`, which remains the authoritative path
for unified machine timing and device advancement.

## Documentation

The GUI dependency file referenced by the documentation is now present as
`requirements-gui.txt`. The documentation index includes the historical compatibility
and final architecture audit notes. The root README remains a historical development
record; the `docs/` guides are the current operational documentation.

## Validation

- `python -m compileall -q emulator tests` — passed
- Quick test suite excluding the intentionally long 4004 exhaustive suite — **261 passed**
- PyQt6 widget tests are environment-dependent and remain skipped when PyQt6/pytest-qt
  are unavailable.
- Archive integrity is checked after packaging.

## GUI entry-point fix

The previous `python -m emulator.gui` failure occurred because
`emulator/gui/__main__.py` imported a nonexistent `main` symbol. The launcher now
exists in `main_window.py`, creates/reuses the `QApplication`, shows `MainWindow`,
and returns the Qt event-loop status.
