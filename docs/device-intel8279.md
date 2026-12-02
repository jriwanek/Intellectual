# Intel 8279 programmable keyboard/display interface

## Scope

This phase adds a functional Intel 8279 model for MCS-80/MCS-85 systems. The 8279 is a programmable keyboard/display interface with CPU-visible data and command/status registers, keyboard FIFO, display RAM, sensor RAM, scan-mode selection, and interrupt output. Intel documentation and contemporary application material identify the eight command classes and the 8/16-position display and keyboard/sensor modes. citeturn0search17turn0search20turn1search3

## Implemented

- Two CPU-visible registers through A0: data at offset 0 and command/status at offset 1.
- All eight documented command classes:
  - keyboard/display mode set
  - clock programming
  - FIFO/sensor RAM read
  - display RAM read
  - display RAM write
  - display write inhibit/blanking
  - clear
  - end interrupt/error mode
- Four display modes: 8/16 character, left/right entry selection.
- Eight keyboard modes: encoded/decoded 2-key lockout, encoded/decoded N-key rollover, encoded/decoded sensor matrix, and strobed input.
- 16-byte display RAM with programmable read/write address and auto-increment.
- Eight-entry keyboard FIFO with status count, overrun and underrun flags.
- Eight-byte logical sensor RAM with sensor-change IRQ signaling.
- Logical keyboard and strobed-input injection helpers.
- Display write inhibit controls and selectable clear/blank codes.
- Interrupt observer interface and configurable 8085 attachment.
- Save/load state and non-consuming inspection.

The command layout is documented as `000` through `111` in the upper three bits, with the mode, clock, FIFO/display addressing, inhibit/blank, clear, and end-interrupt fields occupying the remaining bits. citeturn1search3turn1search2

## Fidelity boundary

This is a logical functional model, not a cycle-accurate 8279 implementation. The following remain deferred:

- scan-line electrical waveforms and exact scan cadence;
- keyboard debounce timing and exact 2-key-lockout/N-key-rollover state machines;
- display multiplex timing, blank-display waveform, and segment timing;
- exact clock-divider timing from the programmed prescaler;
- pin-level Shift/CN-ST/RL/SL behavior;
- target-specific interrupt routing and board decoding.

Those behaviors can be added when a documented target machine requires them rather than being assumed to be universal. The SDK-85 is direct evidence of an 8279 used with an 8085, while the I/O address remains board-specific and therefore configurable here. citeturn0search20

## Validation

Dedicated 8279 tests: **9 passed**.

Full project suite: **1210 passed, 3 skipped**.

## Sources

- Intel 1979 Peripheral Design Handbook, 8279 data-sheet section and CRT/keyboard application material. citeturn0search17
- Intel SDK-85 User's Manual, documenting the 8279 in an 8085 system. citeturn0search20
- Intel 8279 command/interface references covering command classes, display RAM, FIFO, sensor modes, and IRQ behavior. citeturn1search3turn1search2
