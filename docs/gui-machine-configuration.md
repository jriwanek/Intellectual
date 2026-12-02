# Machine Configuration and Program Management

Phase 5-6 adds a usable machine-creation/configuration path to the shared PyQt6 workbench.

## Configuration

The GUI can recreate any supported CPU with:

- Intel 4004
- Intel 4040
- Intel 8008
- 4004/4040 RAM-bank count (1–8)
- CPU clock frequency

Recreating a machine intentionally starts a fresh machine and does not preserve the previous program or state.

## Program loading

Binary loading now prompts for a hexadecimal load address. The controller validates that the image fits the selected CPU's program address space and sets the PC to the load address.

## Architecture

Configuration is implemented through `EmulatorController.configure_machine()`. The GUI does not construct CPU or bus objects directly. Existing machine composition roots remain responsible for assembling CPU, buses, devices, and clock.

## Validation

The Phase 5-6 targeted regression suite passed 184 tests, covering the three CPU families, GUI controller, debugger, buses/devices, and framework components.
