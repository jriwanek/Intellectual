# Intel 8275 programmable CRT controller

## Scope

This phase adds a logical Intel 8275 programmable CRT controller model for
MCS-80/MCS-85 systems. The model follows the documented two-port CPU interface:
A0=0 selects the parameter port and A0=1 selects the command/status port.
The 8275 accepts the eight documented commands, with reset requiring four
parameters and load-cursor/read-light-pen using two parameter bytes.

## Implemented

- PREG and CREG/SREG CPU interface.
- Reset, start display, stop display, read light pen, load cursor, enable
  interrupt, disable interrupt and preset counters commands.
- Reset screen-composition parameters and programmable DMA burst fields.
- Display enable and interrupt-enable state.
- Vertical-retrace interrupt request hook.
- Light-pen position registers and status indication.
- Cursor X/Y registers.
- Logical dual-row character buffering.
- DMA-underrun and FIFO-overrun reporting hooks.
- Non-consuming `peek()` and state serialization.
- Configurable 8085 machine attachment.

## Fidelity boundary

The 8275's actual hardware also generates character/raster timing, HRTC/VRTC,
character-code and visual-attribute outputs, and requests DMA from an 8257.
Those electrical and cycle-level behaviors are not represented by this logical
model. Exact character-generator timing and 8257 bus handshaking should be
implemented only when a documented target machine requires them.

The model therefore should not be described as cycle-accurate CRT hardware.
It is a CPU-visible functional foundation for historical MCS-80/MCS-85 display
systems.

## Validation

Dedicated tests: **8 passed**.

Full regression suite: **1201 passed, 3 skipped**.

## Sources

- Intel 8275 Programmable CRT Controller data sheet / programming description.
  citeturn2search3turn2search4
- Intel 1984 Application Note AP-62, 8275 CRT system application information.
  citeturn2search2
