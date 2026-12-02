# Intel 4265 programmable general-purpose I/O

## Scope

This phase adds a standalone functional model of the Intel 4265 programmable
general-purpose I/O device used with the MCS-40 family. Contemporary Intel
material describes four 4-bit ports, 14 software-selectable operating modes,
synchronous/asynchronous interfaces, buffered input/output, bit set/reset,
and byte-transfer capability. Intel documentation and contemporary technical
material also show the part as an MCS-40 path for standard RAM and MCS-80
peripherals. citeturn663761search25turn992638search36

## Implemented

`emulator/devices/mcs40.py` now contains `Intel4265` with:

- fourteen valid WMP-selected mode values (0 through 13);
- four selectable 4-bit logical I/O ports;
- input and output latches;
- `SRC`-style port selection;
- logical `RDR`/`WRR` operations;
- configurable input/output enable state for board-level configuration;
- input and output strobe state;
- state save/load and reset;
- non-consuming inspection;
- explicit mode-12 memory-interface behavior, including the documented two-bit external page select;

Mode 12 is the historically important memory-interface case. Independent MCS-4
research documents that mode 12 occupies a CM-RAM bank, can interface a 256 x 4
static RAM, and uses the MCS-40 memory instructions for nibble transfers. The
4265 also exposes two external page/chip-select bits, allowing four 256-nibble
pages to be selected when the external memory system uses them as address or
chip-select inputs. The emulator therefore accepts either one 256-nibble page or
a complete 1024-nibble four-page backing store; the RAM remains external to the
4265 rather than being silently made internal device storage.
citeturn759859search0turn236311search1

## Deliberate limits

The 4265's fourteen modes are a real hardware feature, but the exact electrical
control equations for every individual mode have not yet been reconstructed
from sufficiently direct primary documentation. This phase therefore does not
pretend that accepting all fourteen mode numbers is equivalent to full silicon
behavior. Mode 12 has explicit memory-path behavior because that behavior is
documented independently; the remaining modes retain configurable logical port
state for later machine-specific integration.

No direct 4040/MCS-40 bus attachment is added here. Contemporary descriptions
show that the 4265 is selected like an MCS-40 RAM/I/O device and can be used by
up to four devices without external address decoding, but reconstructing the
actual CM/X2 timing and decoder network belongs to the later machine-topology
phase. citeturn992638search36turn663761search25

## Regression coverage

`tests/test_4265.py` verifies:

1. all fourteen mode values are accepted;
2. four-port selection and basic input/output latching;
3. input-strobe capture behavior;
4. mode-12 external-memory access;
5. non-memory behavior outside mode 12;
6. non-consuming inspection and state round-trip.

## Validation

Dedicated related peripheral tests: **17 passed**.

Full regression suite: **1,114 passed, 3 skipped**.

This is standalone functional emulation, not transistor-level equivalence,
complete mode-by-mode electrical emulation, or physical-hardware validation.
