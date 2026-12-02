# Intel 8212 Parallel I/O Port Core

Phase 7-6 adds a standalone Intel 8212 model. The device is intentionally
implemented at its pin/control boundary rather than being assigned an invented
CPU I/O address.

## Implemented

- 8-bit data latch and external data input
- MD input/output mode
- DS1/DS2 device selection
- Three-state output behavior
- STB falling-edge data latch operation in input mode
- Selection-triggered output-mode latch operation
- Active-low CLR behavior
- Service-request flip-flop
- Active-low INT state
- Output and interrupt observers
- State serialization

Intel's 8212 documentation describes the part as an 8-bit input/output port
with a data latch, three-state output buffers, device-selection logic, and a
service-request flip-flop. It explicitly supports direct interfacing to both
8080 and 8008 CPUs. citeturn1view0

## Deliberate non-scope

No 8212 CPU-bus adapter or machine mapping is included here. The 8212 can be
used in several different arrangements, including input ports, output ports,
gated buffers, and bidirectional bus arrangements. Intel's documentation shows
both 8080 and 8008 system applications, so a generic fixed port address would
not represent the hardware accurately. citeturn1view0turn1search2

Machine-level 8212 integration is therefore deferred until the relevant
historical 8008, 8080, or 8085 machine configuration is selected and its actual
address/control decoding is documented.

## Validation

The unit tests cover output-mode selection, input-mode strobe capture,
three-state behavior, service-request/interrupt behavior, clear, and state
serialization.
