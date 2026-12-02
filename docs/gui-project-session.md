# Project and Session Management

Phase 5-7 turns the GUI workbench into a persistent multi-machine development environment.

## Project container

Projects use the `.reproj` container format. It is a ZIP archive containing:

- `project.json` — format version, CPU family, RAM-bank count, clock rate, program path, and load address.
- `state.pkl` — complete machine state at the save point.
- `program.bin` — complete program-memory image.

The configuration is applied before state restoration, so 4004, 4040, and 8008 projects can be reopened into the appropriate machine type.

## Recent projects

The GUI maintains up to ten recent project paths through `QSettings`. Entries are de-duplicated and most-recent-first.

## GUI behavior

The File menu now provides New Project, Open Project, Save Project, Save Project As, and Recent Projects. The current project name is shown in the window title.

The existing raw state and binary-file workflows remain available separately.

## Validation

The complete non-exhaustive test suite passes, including all existing CPU, framework, debugger, GUI-controller, and machine integration tests.
