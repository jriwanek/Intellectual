# Intel 8155 / 8155H RAM, PPI and timer

## Scope

Phase 10-82 adds a dedicated functional Intel 8155/8155H model. The device is
particularly relevant to compact MCS-85/8085 systems because it combines:

- 256 × 8 static RAM;
- two programmable 8-bit ports, PA and PB;
- a six-bit Port C;
- a 14-bit timer/counter;
- the command/status register and timer programming registers.

Intel documentation describes the 8155 as a 256 × 8 RAM, 22-line programmable
I/O device and 14-bit timer. The six I/O registers are command/status, PA, PB,
PC, timer low and timer high. citeturn0search12turn1search35

## Implementation

Added `emulator/devices/io8155.py`:

- `Intel8155`
- `Intel8155H`
- `Intel8155IOAdapter`
- `Intel8155MemoryAdapter`

The core provides:

- 256-byte internal RAM with explicit non-consuming memory inspection;
- programmable PA/PB input/output direction;
- Port C simple input/output modes;
- command/status register access;
- timer count programming with the documented 14-bit count plus two mode bits;
- timer commands NOP, stop, stop-after-terminal-count and start;
- timer modes 0–3;
- terminal-count status latching and clear-on-status-read behavior;
- timer output observers;
- save/load state.

The timer modes follow the documented 8155 behavior: mode 0 is a single square
wave, mode 1 is a continuous square wave, mode 2 is a single terminal-count
pulse, and mode 3 repeats the terminal-count pulse. citeturn2search0turn2search2

`Intel8155H` shares the logical model. Its CE polarity is an electrical
pin-level distinction and is not represented by the generic memory/I/O bus
adapter; this avoids pretending that the logical model is transistor- or
pin-level emulation.

## 8085 machine integration

`Intel8085Machine.attach_8155()` now maps both portions of the device:

- six consecutive I/O ports for command/status, PA, PB, PC and timer registers;
- a configurable 256-byte memory window for the internal RAM.

The address decoding remains configurable because the 8155 does not impose one
universal system address assignment. The Intel iSBC 80/05 documentation, for
example, identifies the 8155 as its parallel I/O interface and timer. citeturn0search15

The machine integration is intentionally a logical topology boundary rather
than a claim of complete 8155 electrical bus timing. ALE, CE, IO/M, RD and WR
pin-level behavior is represented by the existing memory/I/O bus transactions.

## Validation

Dedicated 8155 tests cover:

- internal RAM;
- PA/PB direction and external inputs;
- timer status latching and non-consuming `peek()`;
- timer modes 1–3;
- adapter state sharing;
- save/load state;
- 8155H logical compatibility;
- 8085 machine attachment of RAM and I/O.

Full regression result:

```text
1094 passed, 3 skipped
```

No physical 8155/8155H hardware validation was performed.
