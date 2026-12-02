# Intel 8250 integration validation with the 8085

Phase 10-44 established the generic 8250-to-8085 machine connection. This
phase closes the remaining Phase 10 peripheral-integration item by validating
the complete 8250 path through the 8085 `INTR` input rather than treating the
port mapping alone as sufficient integration.

## Scope

- Validate the existing eight-port 8250 mapping on an 8085 machine.
- Validate RXRDY/receive-data interrupt generation through the adapter.
- Validate THRE/transmit-ready interrupt generation through the same `INTR`
  path.
- Verify interrupt masking at the 8250's IER boundary.
- Verify that an 8085 accepts the adapter-supplied RST opcode through `INTR`.
- Verify preservation of the configurable port base and interrupt opcode
  across machine state save/load.

No universal historical I/O address is assigned here. The 8250 was used with
8085-class systems, but individual systems used their own address decoding and
interrupt wiring. The machine composition therefore keeps both the I/O base
and interrupt opcode configurable.

Intel's MCS-80 documentation explicitly describes the 8085-compatible MCS-85
peripheral family and its bus interface, while contemporary 8085 systems also
used external UARTs for serial communications. The 8250's register-level
interface and interrupt output make the existing generic adapter suitable for
this machine-level validation, without claiming that every 8085 system used an
8250.

## Implementation

No new peripheral core was introduced. The existing
`MCS80UART8250Adapter` is reused by `Intel8085Machine` and continues to route
its interrupt callback to `Intel8085.request_intr()`.

The new validation covers:

1. TX interrupt generation.
2. RX interrupt masking and subsequent enablement.
3. End-to-end `INTR` acceptance with a supplied RST opcode.
4. Preservation of adapter configuration through state serialization.

## Validation

The Phase 10-48 additions pass together with the complete project suite.

Historical references:

- Intel, *MCS-80 User's Manual* (October 1977), describing the MCS-85 bus and
  compatible 825X-5 peripheral family: https://www.bitsavers.org/components/intel/MCS80/98-153D__MCS-80_Users_Manual_Oct77.pdf
- An 8085 system example using an 8250-compatible UART is documented by the
  MTK-85 material: https://kswichit.net/mtk-85/microc.htm

The historical evidence is used only to justify the class of integration;
port addresses and interrupt-vector choices remain configurable in the
emulator.
