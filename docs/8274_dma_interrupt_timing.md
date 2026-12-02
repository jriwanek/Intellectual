# Intel 8274 DMA and Interrupt Behavior

This document records the portion of the 8274 model implemented in Intellectual that can be stated from the Intel 8274 documentation without claiming pin-level timing that has not yet been reconstructed.

## WR2 interrupt/DMA mode selection

*WR2 D2:D0 mode encoding*

| D2:D0 | Channel A | Channel B | Modelled request outputs |
| --- | --- | --- | --- |
| 000 | Interrupt | Interrupt | No DMA request |
| 001 | DMA | Interrupt | A RX/TX DMA requests; B uses interrupt path |
| 010 | DMA | DMA | A and B RX/TX DMA requests |
| 100 | Interrupt | Interrupt | Interrupt-mode variant |
| 101 | DMA | Interrupt | A RX/TX DMA requests; B uses interrupt path |
| 110 | DMA | DMA | A and B RX/TX DMA requests |

The Intel table also assigns the physical pins RDY/RxDRQ, RDY/TxDRQ and the IPI/IPO pins according to the selected mode. Intellectual currently exposes the logical request state rather than reproducing those electrical pin waveforms.

## DMA request state

| Request | Logical condition |
| --- | --- |
| RX DMA | Channel is configured for DMA and receive data is available. |
| TX DMA | Channel is configured for DMA, transmitter is enabled, CTS permits transmission, and the transmit path is ready for another DMA byte. |

## Interrupt acknowledge

The 8274 can respond to vectored interrupt-acknowledge sequences; its behavior depends on processor mode and the IPI/mode-selection inputs. The model now exposes `interrupt_acknowledge()` for the documented logical sequence and tracks in-service state. Non-vectored operation deliberately remains outside this method.

| Processor mode | Logical sequence represented | Current model boundary |
| --- | --- | --- |
| 8085 mode | Three acknowledge stages, including the fixed first-stage opcode/vector-prefix behavior and final in-service transition. | Logical data values and state only; bus-level INTA timing is deferred. |
| 8086 mode | Two acknowledge stages with the vector supplied on the second stage. | Logical data value and in-service transition only. |

## Timing boundary

The model exposes the published 8274A AC timing limits as `Intel8274.timing_ns`. These are device-boundary values, not a fabricated universal CPU-cycle count; the actual bus-cycle duration depends on the processor and target interface.

| Parameter | Limit | Unit |
| --- | --- | --- |
| CLK period | 250 min / 4000 max | ns |
| RD pulse width | 250 min | ns |
| WR pulse width | 250 min | ns |
| Write data setup to WR rising | 150 min | ns |
| Data float delay | 120 max | ns |
| RD/WR to DRQ | 150 max | ns |
| CS/A0/A1 to RDYA/RDYB | 140 max | ns |
| Control recovery | 300 max | ns |
| TxC to TxD in x1 mode | 300 max | ns |
| RxD hold after RxC rising | 140 max | ns |
| TxC to INT | 4–6 tCY | clock cycles |
| RxC to INT | 7–10 tCY | clock cycles |

The metadata is deliberately separate from the existing byte-level `tick()` transport. Exact serial bit-cell waveforms, electrical DMA handshake timing, and target-specific wiring remain deferred.

## Sources

- Intel 8274 Multi-Protocol Serial Controller data sheet, including the interrupt/DMA mode table and interrupt-acknowledge response table.
- Intel 80286 Hardware Reference Manual, 210760-002, section 5.4: 8274 MPSC interface and bus timing.
- Intel 80186 Microprocessor Application Note AP-186, section 4.9.2: 8274 serial communication interface and DMA interface.
