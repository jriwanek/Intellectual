# Intel 8271 Floppy Disk Controller

The emulator now contains a standalone logical Intel 8271/8271-6/8271-8 floppy
controller model.

## Implemented

- Five logical CPU interface functions corresponding to the 8271 command,
  parameter, reset, and data access paths.
- Status flags for command busy/full, parameter full, result full, interrupt,
  and non-DMA data request.
- Two logical drives with ready, write-protect, current-track, and sector
  storage state.
- Read data, read-deleted-data, write data, write-deleted-data, verify, scan,
  seek, drive-status, specify, special-register, and format-track command
  foundations.
- Non-DMA byte-at-a-time data transfers.
- Result/interrupt completion handling.
- State save/load and non-consuming `peek()` support.
- Configurable five-port `Intel8271IOAdapter`.
- `Intel8085Machine.attach_8271()` for generic MCS-80/85 composition.

## Fidelity boundary

The 8271 is a floppy controller rather than a simple byte-addressable storage
peripheral. Intel documentation describes both DMA and non-DMA transfers, the
physical disk interface, data separation, CRC processing, drive-control lines,
and command/result sequencing. The current model intentionally represents the
CPU-visible command/data behavior and logical sector media, while leaving raw
FM/encoded bit-cell processing, exact data-separator behavior, head/step pulse
timing, and electrical DMA waveforms for a later machine-specific integration.

Intel's documentation identifies the CPU interface as a five-register control
boundary and explicitly supports both DMA and non-DMA transfers. It also
specifies the completion interrupt and the status-register hierarchy.

## Sources

- Intel, *MCS-51 Microcomputer User's Manual*, January 1981, section
  `8271/8271-6/8271-8`, pp. 7-100 onward.
- Intel, *Peripheral Design Handbook*, 1979/1981, 8271 sections covering
  command execution, DMA/non-DMA transfers, and disk interface behavior.

The model does not claim transistor-level or raw magnetic-surface accuracy.


Validation update: the full project suite now passes **1255 tests with 4 skips**. The remaining open work is raw FM/data-separator and exact disk-interface timing, not the existing logical CPU-interface model.
