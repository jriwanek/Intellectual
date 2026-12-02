# Intel 4003 MCS-4/MCS-40 shift register

Implemented the Intel 4003 as a standalone functional peripheral.

## Implemented

- 10-bit static shift register.
- Serial data input.
- Rising-edge clock operation.
- Ten-bit parallel output.
- Active-low parallel-output enable behavior.
- Serial output independent of the parallel-output enable.
- Reset/power-on-clear equivalent state.
- Save/load state.
- Non-consuming inspection through `peek()`.

The model follows Intel's documented functional boundary: the 4003 is a
10-bit serial-in/parallel-out/serial-out shift register with enable logic.
It is intended to be appended to an MCS-40 I/O port and can be cascaded for
longer serial shift chains.

## Deliberate boundary

This is a functional device model, not transistor-level or analog MOS
emulation. The documented electrical timing limits and voltage behavior are
not represented as analog quantities. Integration with a particular 4001,
4002, 4207/4209/4211, or 4289 I/O topology is deferred until a documented
machine topology requires it.
