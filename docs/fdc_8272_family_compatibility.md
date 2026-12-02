# Intel 8272 / 8272A and NEC µPD765A Compatibility

This document separates documented family compatibility from claims of electrical or undocumented silicon identity.

| Model | Manufacturer | Relationship | Core command model | Current Intellectual model | Evidence |
| --- | --- | --- | --- | --- | --- |
| 8272 | Intel | Intel floppy disk controller | 15-command logical model, command/execution/result phases | `Intel8272` | Intel technical documentation |
| 8272A | Intel | Later 8272-family part; treated separately by contemporary catalogs | Shared documented command/result model; adjusted VCO Sync timing keeps VCO SYNC high during data fields when Gap 4A is 00 with no IAM | `Intel8272A` | Intel 8272A datasheet (Figure 4A/4B VCO Sync timing) |
| µPD765A | NEC | Contemporary sources identify it as the functional equivalent/replacement associated with Intel 8272/8272A | Shared logical command/result compatibility; electrical identity not assumed | `NECuPD765A` | Cross-reference/catalog evidence |

## Current model boundaries

- CPU register interface, command phases, result phases, sector operations, seek/recalibrate, scan and format are shared through the documented logical model.
- FM/MFM bit-cell encoding, PLL/data-separator waveforms, exact index timing, and electrical DMA bus cycles remain outside the current model.
- The NEC class does not claim pin-for-pin electrical identity with Intel.
- The 8272A class records the primary Intel 8272A datasheet VCO Sync timing fix (`vco_sync_inhibited_in_data_field = False`) without inventing unverified command differences.

## Source notes

Intel technical material describes the 8272 as a single/double-density floppy controller supporting DMA or non-DMA transfers and up to four drives. Contemporary Standard Microsystems catalogs list FDC765A as functionally equivalent to the NEC µPD765A and cross-reference it with the Intel 8272A. NEC's 1982 catalog lists µPD765 as the NEC replacement for Intel 8272.

> **Implementation policy:** compatibility is modeled where documented. Electrical, timing, and undocumented command differences remain explicit research items rather than assumptions.
