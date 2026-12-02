# Hardware-Oriented Workbench

Phase 5-4 extends the shared GUI with CPU-specific hardware controls while keeping the emulator core independent of Qt.

## Intel 8008

The Hardware tab exposes READY, configured WAIT states, interrupt opcode, and an interrupt request control. The values are applied to the existing `MCS8Bus` boundary.

## Intel 4004 / 4040

The Hardware tab exposes the configured MCS-4/MCS-40 RAM-bank/chip topology and renders each selected 4002 RAM chip's four 16-character data registers, status registers, and output port. ROM input latches can be edited as 4-bit values.

The 4040-specific ROM-bank, register-bank, interrupt-enable, and HALT state are available through the common CPU register panel, avoiding duplicate GUI state.

## Validation

- 169 tests passed.
- Existing CPU and framework regressions remain covered.
- Controller hardware operations are directly tested without requiring a Qt runtime.
