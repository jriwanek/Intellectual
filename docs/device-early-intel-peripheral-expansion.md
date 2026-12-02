# Early Intel Peripheral Expansion

## Scope

Phase 9 extends the existing 8212/8214 work with the Intel 8254 PIT, 8255 PPI,
8259 PIC, 8237 DMA controller, and 8257 DMA controller.

The devices are exposed as configurable MCS-80 I/O components rather than being
hard-wired to one commercial machine. This follows the project rule that a
historical address assignment is only claimed when documentation supports it.

Intel's peripheral documentation describes the 8254 as a three-counter PIT and
the 8255 as a 24-line programmable I/O device. The 8254 is a superset of the
8253. The 8255 provides Mode 0, Mode 1, and Mode 2 operating configurations.

## Implemented devices

### 8254

`Intel8254` extends the existing 8253 timing implementation with the 8254
readback/latch interface while retaining the documented 16-bit counters and
8253-compatible timing modes already used elsewhere in the emulator.

### 8255

`Intel8255` provides:

- Port A, Port B, and Port C;
- programmable input/output direction;
- mode-control programming;
- Port C bit set/reset;
- external input latches and output observers.

Mode 1 and Mode 2 configuration state is retained so machine-specific handshake
plumbing can be layered on without changing the register model.

### 8259

`Intel8259` provides the principal programmable interrupt-controller state:

- IRR, IMR, and ISR;
- ICW initialization sequence;
- vector-base selection;
- masking;
- priority selection;
- non-specific EOI;
- interrupt acknowledgement producing an 8080-compatible `RST` opcode.

### 8237 / 8257

Both DMA controllers expose four programmable channels with address/count
registers, masking, requests, the controller command surface, and transfer
observers. `Intel8257` uses the shared four-channel engine because the two
controllers have the same basic four-channel programming model needed by the
current machine abstraction.

The DMA model deliberately reports a transfer through an observer rather than
inventing a device-specific memory/peripheral endpoint. Future disk, cassette,
and other bus devices can consume that callback when their historically
appropriate DMA wiring is added.

## Historical integration

`historical_peripherals.py` provides configurable MCS-80 reference profiles:

- 8080 + 8254 + 8255 + 8259;
- 8080 + 8237;
- 8080 + 8257.

These are peripheral reference configurations, not claims that those exact
port addresses formed one specific commercial system.

## Validation

`tests/test_mcs80_support_peripherals.py` covers:

- 8254 counter programming and count latch;
- 8255 Mode 0 I/O and Port C bit set/reset;
- 8259 initialization, IRQ selection, vector generation, and EOI;
- 8237 transfer callback behavior;
- 8257 availability as a distinct controller type;
- all Phase 9 reference machine profiles.
