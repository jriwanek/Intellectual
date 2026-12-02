# Intel 8155 / 8155H Port A/B handshake signaling

## Scope

This phase closes the remaining standalone 8155/8155H handshake TODO without
claiming transistor-level timing.

## Implemented

- ALT3 Port A strobed input/output behavior.
- ALT4 Port A and Port B handshake behavior.
- Buffer-full (`BF`) state and interrupt-request (`INTR`) state for both ports.
- Logical active-low strobe state for `STB` inputs.
- External `strobe_input()` and `acknowledge_output()` entry points.
- Handshake status bits in the shared command/status register.
- Port C handshake pin presentation in ALT3/ALT4.
- Save/load and reset preservation of handshake state.

The model follows the documented 8155 control-pin assignments and status-word
layout. The documented ALT3/ALT4 assignments are: PC0/PC1/PC2 for Port A
INTR/BF/STB, with ALT4 additionally assigning PC3/PC4/PC5 to Port B
INTR/BF/STB. citeturn0search24turn1search12

## Fidelity boundary

No propagation-delay, analog pulse-width, electrical drive, or transistor-level
simulation is attempted. A reconstructed target machine can provide external
strobe/acknowledge events through the standalone device API.
