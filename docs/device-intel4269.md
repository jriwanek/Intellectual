# Intel 4269 programmable keyboard/display

## Scope

This phase adds a standalone functional model of the Intel 4269 Programmable
Keyboard/Display device for the MCS-40 ecosystem.

Contemporary Intel-era descriptions identify the 4269 as a general-purpose
man-machine interface device. It can scan an 8 × 8 keyboard or sensor matrix,
accept encoded keyboard input, generate an interrupt when a character enters
its buffer, and buffer up to eight characters. Its display section can refresh
up to 128 display elements and supports configurations including 16 × 8 and
32 × 4 displays and Burroughs Self-Scan-type gas-discharge displays.

Sources:

- Intel MCS-40 technical material: https://www.bitsavers.org/components/intel/MCS40/
- 1976 Electronic Design coverage: https://www.worldradiohistory.com/Archive-Electronic-Design/1976/Electronic-Design-V24-N12-1976-0607.pdf
- 1976 Byte coverage: https://vintageapple.org/byte/pdf/197609_Byte_Magazine_Vol_00-13_Bicentennial.pdf
- Intel vintage component reference: https://www.cpushack.com/wp-content/uploads/2018/06/VintageIntelMicrochipsRev4.pdf

## Implemented

`emulator/devices/mcs40.py` now contains `Intel4269` with:

- seven logical four-bit CPU-visible ports;
- `SRC`-style port selection and logical `RDR`/`WRR` access;
- encoded keyboard input;
- an eight-entry keyboard character FIFO;
- interrupt-pending indication while buffered input is available;
- 8 × 8 keyboard and sensor matrix state;
- deterministic scan/debounce behavior;
- 128 display elements;
- selectable display organization metadata;
- display load/read helpers;
- reset and state save/load;
- non-consuming inspection.

## Deliberate limits

The 4269 model is functional rather than transistor/electrical-level emulation.
The implementation does not claim exact reproduction of the internal scan
oscillator, debounce timing, proprietary software mode encoding, or CM/X2 bus
waveforms. Those details require reconstruction from the dedicated 4269 data
sheet/application material and the eventual historical MCS-40 machine
schematic.

The seven CPU-visible ports are therefore represented as a stable logical API,
without claiming a pin-for-pin software register map that has not yet been
independently reconstructed.

No direct 4040/MCS-40 bus attachment is added in this phase. Machine wiring,
interrupt routing, and exact phase-level timing remain later topology work.

## Regression coverage

`tests/test_4269.py` verifies:

1. seven logical ports and port selection;
2. encoded keyboard FIFO behavior, interrupt indication, and eight-entry limit;
3. scanned keyboard debounce and repeated-key suppression;
4. 128-element display storage;
5. non-consuming inspection and state save/load.

## Validation

Dedicated 4269 tests: **5 passed**.

Full regression suite: **1125 passed, 3 skipped**.

No physical-hardware validation is claimed.

## Phase 10-109 functional-boundary correction

The standalone model now distinguishes the documented encoded-input mode from
the matrix-scanning modes: selecting encoded keyboard input disables local
8 × 8 matrix scanning, while sensor mode scans the sensor matrix rather than
the keyboard matrix. This keeps the functional modes from silently combining
two different input paths.

The correction does not claim the proprietary 4269 software command encoding
or exact CM/X2 scan timing; those remain deferred pending primary-device
material.
