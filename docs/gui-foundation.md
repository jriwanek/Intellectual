# Usable PyQt6 GUI

Phase 5 begins the desktop frontend expansion without coupling Qt to the emulator core.

## Features

- Intel 8008 register view.
- Live 16x16 memory window centered on PC.
- Step and continuous execution controls.
- Reset.
- Binary program loading into the 16 KiB 8008 address space.
- Save/load emulator state.
- Event/transaction log.
- Cycle count and HALT status.
- 10 ms execution timer for responsive continuous operation.

## Architecture

`emulator.gui.controller.EmulatorController` is the boundary between Qt and the existing framework. The controller owns an `Intel8008Machine` and exposes simple operations to the GUI. The emulator core remains free of PyQt imports.

The first GUI target intentionally uses a RAM-backed 16 KiB 8008 development machine and 32 byte I/O latch device. More elaborate machine configuration, ROM mapping, debugger panes, and device panels can be added without changing the CPU core.

## Dependency

Install the optional GUI dependency with:

```text
pip install -r requirements-gui.txt
```

Launch with:

```text
python -m emulator.gui
```

## State files

GUI state files use Python pickle because the emulator state already contains byte arrays. They should only be loaded from trusted sources.
