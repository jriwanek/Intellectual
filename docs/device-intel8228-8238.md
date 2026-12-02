# Intel 8228 / 8238

## Scope

Implement the documented logical boundary of the Intel 8228 system controller and bus driver, plus the 8238 advanced-write variant. Intel documentation describes the 8228/8238 as the controller/bus-driver companion for the 8080A. The 8228 latches the 8080 status word on STSTB and combines it with DBIN, WR and HLDA to produce MEMR, MEMW, IOR, IOW and INTA; BUSEN disables the bus/controller outputs. The 8238 provides advanced MEMW/IOW timing for larger systems. citeturn0search18turn2search0turn2search13

## Implemented

- Eight-bit status latch using the documented D0-D7 status assignments.
- Logical active-low MEMR, MEMW, IOR, IOW and INTA outputs.
- DBIN, WR and HLDA qualification.
- BUSEN high-impedance boundary.
- Bidirectional CPU/system data-bus drive representation.
- Optional automatic RST 7 vector (`0xFF`) during interrupt acknowledge.
- 8238 advanced MEMW/IOW distinction.
- Save/load and non-consuming inspection.

## Fidelity boundary

This is a functional pin/control model, not a transistor/electrical simulation. Propagation delays, output-current limits, analog high-impedance contention and exact nanosecond waveform timing remain deferred.

## Validation

Seven dedicated tests cover status decoding, memory/I/O writes, interrupt acknowledge, RST 7, HLDA, BUSEN, 8238 advanced writes and state restoration.
