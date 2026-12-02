# Intel iSBC 544 8085 machine composition

Phase 10-119 turns the previously isolated iSBC 544 A50/A32 I/O decode
boundary into a functional board-level 8085 composition.

## Documented board population

The August 1978 Intel iSBC 544 Hardware Reference Manual identifies the board
as an 8085A-based intelligent communications controller with four 8251A
USARTs, two 8253 PITs, an 8259 PIC, and an 8155 PPI. The documented standard
I/O map places the USARTs at D0-D7, the PITs at D8-DF, the master-mode controls
at E4/E5, the PIC at E6-E7, and the 8155 at E8-ED.

## Implemented

- `IntelISBC544Machine` with an Intel 8085 CPU and MCS-80 bus boundary.
- Four separately addressable 8251A USART instances.
- Two separately addressable 8253 PIT instances.
- Four USART baud-clock paths from PIT counter outputs.
- Eight serial interrupt sources routed to the 8259 as RX/TX pairs (IRQ0-IRQ7).
- The documented 8253 counter-5 and 8155 timer interrupt paths routed to 8085 RST 7.5.
- 8259 PIC at E6/E7.
- 8155 PPI at E8-ED and its 256-byte RAM window at 7F00-7FFF.
- E4/E5 master-mode latch behavior.
- Existing A50/A32 `IntelISBC544IODecoder` reused for board decode.
- Explicit `ioack`, `ioba`, and `onbd` board-state properties.
- Board ROM/RAM address regions matching the documented standard memory
  arrangement sufficiently for functional machine execution.

## Deliberate boundary

This is a functional board composition, not a transistor-level reproduction.
The Multibus arbitration, 8202 DRAM controller, dual-port RAM arbitration,
qualified Multibus commands, propagation delays, and exact READY waveform
remain separate work.

## References

Intel, *iSBC 544 Intelligent Communications Controller Hardware Reference
Manual*, 9800616A, August 1978, especially Tables 3-1/3-2 and paragraphs
4-27 through 4-36.

## Validation

Dedicated iSBC 544 tests cover the standard I/O decode/acknowledge boundary,
peripheral population/addressing, and E4/E5 master-mode behavior.
