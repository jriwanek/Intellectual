# 8250 / 16450 / 16550 UART family differences

This document records the documented distinctions between the UART models represented by Intellectual's standalone UART family implementation. It deliberately separates documented silicon characteristics from emulator behavior. It does not treat later generic "16550-compatible" parts as if they were identical to the historical devices.

## Model-by-model comparison

| Model | Process / generation | CPU interface / timing distinction | Scratch register | RX/TX buffering | FIFO behavior | DMA / advanced features | Compatibility / notable distinction | Intellectual model |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `INS8250` | Original NMOS-family device. | National documents distinguish it from 8250-B primarily by faster CPU-bus timing. | No documented scratch-register behavior in the original family boundary. | One-byte receiver holding register and one-byte transmitter holding register. | None. | No 16550-class FIFO/DMA feature set. | Original 8250 behavior; interrupt behavior has historical system-level compatibility implications. | One-byte-buffer base class; no scratch register. |
| `INS8250-B` | NMOS-family speed variant. | Slower CPU-bus timing than the original INS8250 according to National's comparison note. | No. | One-byte. | None. | No 16550-class FIFO/DMA. | Functionally close to the original 8250; principal documented distinction is CPU-bus timing. | `Intel8250B`; currently inherits the 8250A scratch-register behavior in code, and does not have the 8250A scratch-register behavior. |
| `INS82C50A` | CMOS counterpart to INS8250A. | Generally follows INS8250A timing/function; CMOS-specific AC/reset behavior applies. | Yes. | One-byte. | None. | No 16550-class FIFO/DMA. | Functionally equivalent to INS8250A for the documented UART model; lower power. | `Intel82C50A`. |
| `NS16C450` | CMOS counterpart to NS16450. | Generally follows NS16450 timing/function; CMOS-specific AC/reset behavior applies. | Yes. | One-byte. | None. | No 16550-class FIFO. | Functionally equivalent to NS16450 for the documented UART model; lower power. | `IntelNS16C450`. |
| `INS8250A` | Revised NMOS/XMOS process. | Improved process and threshold/process-control characteristics; suitable for new designs in National's comparison. | Yes. | One-byte. | None. | No 16550-class FIFO. | Revision of the 8250 family; software-compatible family interface. | `Intel8250A`; scratch register implemented. |
| `NS16450` | Revised 8250A-family device, faster CPU-bus version. | Faster CPU-bus timing than INS8250A; intended for later/higher-speed systems. | Yes. | One-byte. | None. | No 16550-class FIFO; it is the one-byte-buffer predecessor to the 16550 family. | National describes it as compatible with the 8250-family software model. | `Intel16450`; explicit one-byte-buffer model. |
| `NS16550` | Early 16550 generation. | Faster family generation with the 16550 feature set. | Yes. | FIFO-capable architecture. | Nominally 16-byte RX/TX FIFOs, but the original FIFO implementation was essentially non-functional/unreliable. | DMA interface documented by National. | Important historical distinction: do not model it as a reliable 16550A. National specifically recommends the corrected NS16550AF instead. | `Intel16550`; 16-byte FIFO capability marked unreliable and identified separately from 16550A. |
| `NS16550AF / 16550A` | Corrected 16550 generation. | Faster CPU-bus timing and higher maximum baud-rate capability than NS16450 in National's comparison. | Yes. | 16-byte RX/TX FIFOs when FIFO mode is enabled; one-byte-compatible mode on reset. | Functional 16-byte FIFOs; IIR FIFO identification bits indicate FIFO mode. | DMA interface documented; additional FIFO support reduces CPU service overhead. | Software-compatible with NS16450 and with software written for the original NS16550; corrected FIFO implementation is the major historical distinction. | `Intel16550A`; reliable 16-byte FIFO. |
| `16550D` | Later 16550A-family revision/identity. | Later production identity; exact vendor/process/timing differences must be tied to a particular manufacturer's data sheet. | Yes. | 16-byte FIFO. | Functional 16-byte FIFO in the common 16550A-compatible register model. | 16550A-compatible feature boundary. | Should not be used as a blanket synonym for every later 16550-compatible UART; vendor-specific variants can add features. | `Intel16550D`; currently shares the 16550A functional FIFO model while retaining an explicit identity. |
| `TL16C550B` | Texas Instruments 16550-family upgrade. | 16550-compatible CPU interface; TI documents it as a functional upgrade of the TL16C450. | Yes. | 16-byte RX/TX FIFOs; TL16C450-compatible mode after reset. | Functional FIFO mode. | TXRDY/RXRDY DMA signaling. | 16550-family behavior without the TL16C550C automatic-flow-control enhancement. | `TexasInstrumentsTL16C550B`. |
| `TL16C550C` | Later TI 16550-family revision. | Up to 16 MHz clock at 5 V in the current TI data sheet. | Yes. | 16-byte RX/TX FIFOs. | Functional FIFO mode with selectable receive trigger. | TXRDY/RXRDY DMA signaling. | Adds programmable automatic RTS/CTS flow control; MCR AFE enables automatic flow control. | `TexasInstrumentsTL16C550C`; automatic CTS transmit gating and FIFO-level RTS control modeled. |

## Feature matrix

| Feature | 8250 | 8250-B | 8250A | 82C50A | 16450 | 16C450 | 16550 | 16550A / AF | 16550D | TL16C550B | TL16C550C |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Scratch register | No | No | Yes | Yes | Yes | Yes | Yes | Yes | Yes |  |  |
| RX/TX FIFO | No | No | No | No | No | No | 16-byte, unreliable | 16-byte, functional | 16-byte, 16550A-compatible | 16-byte, functional | 16-byte, functional |
| Multiple pending interrupts | INTR pulses | INTR pulses | INTR remains asserted | INTR remains asserted | INTR remains asserted | INTR remains asserted | 16550A-family behavior | INTR remains asserted | 16550A-family behavior |  |  |
| LSR bit 6 (TEMT) | Shift register empty | Shift register empty | Holding + shift empty | Holding + shift empty | Holding + shift empty | Holding + shift empty | Holding + shift empty | Holding + shift empty | Holding + shift empty |  |  |
| FIFO IIR bits when enabled | N/A | N/A | N/A | N/A | N/A | N/A | IIR7=1, IIR6=0 | IIR7=1, IIR6=1 | 16550A-compatible |  |  |
| DMA interface | No | No | No | No | No 16550-class DMA | No 16550-class DMA | Documented | Documented | 16550A-family |  |  |
| CMOS post-reset divisor rewrite | N/A | N/A | N/A | **Required** | N/A | **Required** | N/A | N/A | N/A | N/A | N/A |
| Automatic RTS/CTS flow control | No | No | No | No | No | No | No | No | No | No | **Yes** |
| Maximum input clock in selected TI data sheet | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | Vendor-specific | 16 MHz | 16 MHz at 5 V |
| Typical external clock maximum in AN-493 | 3.1 MHz | 3.1 MHz | 3.1 MHz | 3.1 MHz class | 3.1 MHz | 3.1 MHz class | 8 MHz | 8 MHz | Vendor-specific |  |  |

## Documented AC timing deltas

| Parameter | NS16550AF | NS16450 | INS8250A | INS8250 / 8250-B |
| --- | --- | --- | --- | --- |
| tAR — RD/WR delay from address | 30 ns max | 60 ns max | 80 ns max | 110 ns max |
| tCSW — WR delay from chip select | 30 ns max | 50 ns max | 80 ns max | 160 ns max |
| tCSR — RD delay from chip select | 30 ns max | 50 ns max | 80 ns max | 110 ns max |
| Read cycle delay | 125–175 ns | 500 ns | 1735 ns max | 1735 ns max |
| Write cycle delay | 150–200 ns | 500 ns | 1785 ns max | 1785 ns max |
| tDS — data setup | 30 ns min | 40 ns min | 90 ns min | 175 ns min (8250-B: 350 ns) |
| tDH — data hold | 30 ns min | 40 ns min | 60 ns min | 60 ns min (8250-B: 100 ns) |
| tRD — RD strobe width | 125 ns min | 125 ns min | 175 ns min | 175 ns (8250-B: 350 ns) |
| tWR — WR strobe width | 100 ns min | 100 ns min | 175 ns min | 175 ns (8250-B: 350 ns) |

Values above are transcribed from National Semiconductor AN-493. The document's tables group NS16C450 with NS16450 and INS82C50A with INS8250A for most AC parameters; exact CMOS timing should be taken from the selected manufacturer's data sheet when electrical fidelity matters.

## Important compatibility notes

- National's 1989 Application Note 493 identifies seven then-current devices: INS8250, INS8250-B, INS8250A, NS16450, INS82C50A, NS16C450, and NS16550AF. It describes the original INS8250 and INS8250-B as functionally the same with different CPU-bus timing, and the NS16450 as the faster CPU-bus version of the INS8250A.
- The same document explicitly distinguishes the original NS16550 from the corrected NS16550AF: the original FIFO was essentially non-functional, while the AF is the corrected device. Software written for the NS16550 is described as compatible with the NS16550AF.
- The CMOS `INS82C50A` and `NS16C450` are important members of the broader family but are not currently separate Intellectual classes. They should be added as explicit models if CMOS process/power/electrical behavior becomes part of the target-system scope.
- The Texas Instruments TL16C550B/C are included as later vendor-specific 16550-family examples because their documented FIFO and flow-control differences are relevant to the emulator. The TL16C550C adds automatic RTS/CTS flow control and a documented 16 MHz input-clock limit at 5 V.

## Sources

- [National Semiconductor Application Note 493 — A Comparison of the INS8250, NS16450 and NS16550AF Series of UARTs](https://bitsavers.org/components/national/_appNotes/AN-0493_A_Comparision_of_the_INS8250_NS16450_and_NS16550AF_Series_of_UARTs_Apr89.pdf)
- [Texas Instruments TL16C550C data sheet](https://www.ti.com/lit/ds/symlink/tl16c550c.pdf) — FIFO, automatic RTS/CTS flow control, clock, and interface behavior.
- [Linux 8250 compatibility documentation](https://git.ti.com/cgit/ti-linux-kernel/ti-linux-kernel-next/tree/Documentation/devicetree/bindings/serial/8250.txt) — compatibility cross-check only, not a primary historical source.

Prepared for the Intellectual emulator project. Updated 2026-09-24 for Intellectual v0.95.63.
