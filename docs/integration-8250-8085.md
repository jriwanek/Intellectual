# Intel 8250 integration with an 8085 system

## Scope

Phase 10-44 connects the existing Intel 8250 UART core to the Intel 8085
machine composition. The 8250 register mapping remains configurable because
the 8085 architecture does not prescribe a universal peripheral I/O map.

Intel's 8085 documentation explicitly provides the INTR interrupt input in
addition to the four vectored inputs, making an 8250 interrupt request a
natural use of the existing 8085 `INTR` path. The 8085 also retains the 8080
I/O instruction model, so the existing eight-port 8250 adapter can be reused.

## Implementation

- Added `Intel8085Machine` as the generic 8085/MCS-80 composition.
- Reused `MCS80Bus` for the 8085 memory and I/O boundary.
- Reused `MCS80UART8250Adapter` for the eight processor-visible 8250
  registers.
- Added configurable 8250 I/O base port and UART clock.
- Routed an asserted 8250 interrupt to the 8085 `INTR` input through
  `request_intr()`.
- Preserved configurable externally supplied interrupt opcode for INTR
  acknowledgement; the default remains `RST 7` (`0xFF`).
- Included UART state in normal machine save/restore through the existing
  device-state framework.
- Exported `Intel8085Machine` from `emulator.machines`.

## Historical boundary

No commercial-system I/O address is assumed. A particular 8085 computer can
supply its own decoder and interrupt arrangement later without changing the
8250 core or this generic machine composition.

## Validation

Integration tests cover:

- eight-port 8250 register mapping;
- transmit timing through the 8085 machine clock;
- receive-data interrupt request through 8085 `INTR`;
- configurable INTR opcode plumbing;
- machine state save/restore with an active transmission.
