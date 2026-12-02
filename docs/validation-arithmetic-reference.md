# Arithmetic-processor reference/conformance tests

This checkpoint validates the arithmetic-processing devices independently of
CPU or machine-specific integration. The tests use documented reference
formats, command semantics, status bits, published execution-period examples,
and independent Python arithmetic expectations rather than treating the
implementation's own command tables as the test oracle.

## Intel 8231 / 8231A and AMD Am9511A

Coverage includes:

- documented 8231A/Am9511A 32-bit floating-point encoding and decoding;
- normalized mantissa behavior and signed-value round trips;
- 16-bit fixed-point addition, subtraction, multiplication, and division;
- carry/error behavior for fixed-point arithmetic;
- divide-by-zero reporting;
- `PUPI` and square-root reference results;
- fixed-point/floating-point conversion round trips;
- stack byte order and exchange behavior;
- Am9511A identity, status-bit positions, inheritance, and historical clock;
- Intel 8231/8231A and Am9511A speed-grade defaults.

The historical 8231A reference specifies a 24-bit fractional mantissa with a
7-bit two's-complement exponent, normalized non-zero values, and an 8-level
16-bit-wide stack. Its command descriptions define fixed-point subtraction and
division in terms of TOS/NOS ordering. citeturn1search0turn2search0

## Intel 8232 / Am9512

Coverage includes:

- exact binary32 and binary64 reference encodings for `1.0`;
- all published representative execution periods for SADD/SSUB/SMUL/SDIV,
  CHSS/PTOS/POPS/XCHS, and DADD/DSUB/DMUL/DDIV;
- independent single-precision arithmetic vectors;
- independent double-precision arithmetic vectors;
- SIGN/ZERO and divide-error status behavior;
- stack push/exchange behavior;
- SVREQ/SVACK and ERROR handshake behavior;
- reset state behavior;
- Intel 8232-8, Am9512, and Am9512-1 speed-grade identities.

The published 8232 execution table gives 58, 56, 198, and 228 clock periods
for SADD, SSUB, SMUL, and SDIV, and 578, 578, 1748, and 4560 for DADD, DSUB,
DMUL, and DDIV. citeturn1search1turn1search2

## Scope boundary

The Intel 8294/8294A remains separately classified as a data-encryption unit,
not an arithmetic processor. Its DES known-answer and interface tests remain
covered by `tests/test_8294.py` and are not duplicated here.

CPU integration, machine-specific port maps, interrupt routing, and combined
CPU/peripheral timing remain part of the subsequent integrated validation
checkpoint.

## Validation

Added `tests/test_arithmetic_reference_conformance.py` with **32 tests**.

Full project validation:

```text
966 passed, 1 skipped
```

Phase 10-52: **PASS**.
