# Intel 8205 decoder

Phase 10-92 adds a standalone functional model of the Intel 8205 high-speed
one-of-eight binary decoder.

## Implemented boundary

- A0-A2 three-bit binary address input.
- Eight mutually exclusive outputs O0-O7.
- Active-low decoded output: exactly one output is low when enabled.
- E1 and E2 active-low enable inputs.
- E3 active-high enable input.
- Documented mixed-polarity enable condition: `not E1 and not E2 and E3`.
- Non-consuming output inspection through `peek()`.
- Deterministic reset and save/load state.

The model is intentionally combinational. The Intel documentation specifies
Schottky TTL logic and a maximum propagation delay, but Phase 10-92 does not
attempt transistor-level or analog timing emulation.

## Historical use

The 8205 is documented as an I/O-port or memory selector and was used for
address/state decoding in Intel MCS-8/8008 and MCS-80/85 systems. A documented
iSBC 80/20 configuration, for example, uses two 8205 devices for I/O address
decoding.

A documented iSBC 544 I/O decode boundary is now modeled by
`IntelISBC544IODecoder`. It represents the Intel A50 PROM chip-select codes
feeding the A32 8205 and includes the standard D0-DF and E4-EF I/O decode
entries from the board manual. This is a device-level topology model rather
than a claim that the entire iSBC 544 machine has been implemented.

The modeled boundary is now used by `IntelISBC544Machine`, which composes the
8085A with four 8251A USARTs, two 8253 PITs, an 8259 PIC, and an 8155 PPI.
The machine exposes the documented I/OACK, IOBA, and ONBD states and the E4/E5
master-mode latch. Multibus arbitration and the 8202 dynamic-RAM controller
remain outside this functional composition.

## Validation

Dedicated tests cover all eight decoded addresses, enable polarity, exclusive
outputs, direct address-pin setting, non-consuming inspection, state round-trip,
reset, and argument validation.

## Validation result

Focused validation: **12 passed** for the standalone 8205 plus iSBC 544 decode
boundary.

The project environment did not have `ruff` installed, so no Ruff lint run was
performed.
