# Intel 8250 integration with an 8080 system

## Scope

Phase 10-43 connects the existing Intel 8250 UART core to the Intel 8080
machine composition without inventing a universal historical I/O address.

The 8250 was explicitly advertised as being easily interfaced to the 8080A
and 8085, so an 8080 integration target is historically appropriate. The
National Semiconductor material also documents the INS8250 as an asynchronous
communications element with its own programmable baud-rate divider.

## Implementation

- `Intel8080Machine` provides a generic MCS-80/8080 composition.
- The machine has a full 16-bit memory bus and 8-bit I/O bus.
- `MCS80UART8250Adapter` maps the 8250's eight processor-visible registers to
  eight consecutive I/O ports.
- The base port is configurable; no undocumented commercial-system mapping is
  assumed.
- The adapter delegates serial endpoint attachment to the 8250.
- 8250 interrupt identification is converted into an 8080 external interrupt
  request.
- The interrupt opcode is configurable and defaults to `RST 7` (`0xFF`),
  matching the 8080 CPU's existing external interrupt-request interface.
- UART and adapter state participate in normal machine save/restore.
- UART timing continues through the machine's unified device clock.

## Interrupt behavior

The adapter asserts the CPU request when the 8250 has an enabled interrupt
source. Reading or changing the relevant UART state causes the adapter to
re-evaluate the request, allowing the normal 8250 interrupt-identification
behavior to clear the request after its source is serviced.

A real target board can later replace the direct opcode source with a board
specific interrupt controller/vector path without changing the UART core.

## Validation

Integration tests cover:

- eight-port register mapping;
- transmit timing through the machine clock;
- receive-data interrupt request generation;
- configurable interrupt opcode plumbing;
- machine state save/restore with an active transmission.

The complete suite passes after this phase.
