# Intellectual — Scope, Goals, and Long-Term Roadmap

## Project identity

**Intellectual** is intended to be an early-Intel computer laboratory: an
emulator for the early Intel microprocessor ecosystem and the historically
plausible systems built around it, rather than a generic collection of CPU
cores.

The important target is the combination of processor, memory, buses, I/O,
interrupts, timing, development hardware, peripherals, software, and external
devices.

## Current status

The project is pre-1.0 (see [TODO.md](TODO.md) for the current version and the
detailed work-item history). In summary:

- **CPUs implemented:** Intel 4004, 4040, 8008, 8080 and 8085, and a
  Zilog Z80-family core (Z80, Z80A, Z80B, Z80H).
- **Timing:** the 8008, 8080 and 8085 have T-state/bus-cycle timing models.
  The Z80 has machine-cycle and per-T-state traces; its timing conformance is
  still in progress (CPU-Z80-002).
- **Machines:** `Intel4004Machine`, `Intel4040Machine`, `Intel8008Machine`,
  `Intel8080Machine`, `Intel8085Machine`, `IntelISBC544Machine` and a
  `GenericMachine` composition root. There is no Z80 machine yet.
- **Peripherals:** roughly one hundred logical device models covering the
  MCS-4, MCS-8 and MCS-80/85 support-chip families, serial and storage
  devices, and related parts. See [peripherals.md](peripherals.md).
- **Front ends:** the PyQt6 workbench, the assemblers and the disassemblers
  cover all six processors. The Z80 runs in the workbench inside a generic
  machine with 64 KiB of RAM, because it has no machine class yet.
- **Validation:** an automated test suite plus optional hooks for historical
  8080/8085 software. No physical-hardware validation has been performed (see
  [Validation philosophy](#validation-philosophy)).

## Core CPU scope

The core CPU scope is:

- Intel 4004
- Intel 4040
- Intel 8008
- Intel 8080
- Intel 8085

The Zilog Z80 family is the single deliberate exception, and it is bounded;
see [Z80 family (bounded scope)](#z80-family-bounded-scope).

No general 8086-and-later CPU roadmap is planned. Those processors and their
systems are already well served by established emulators and are outside
Intellectual's intended domain.

## Primary historical targets

The main historical-system targets are:

- Intel MCS-4 systems
- Intel MCS-8 systems
- Intel MCS-80 systems
- Intel MCS-85 systems
- Intellec development systems
- iSBC 80/10B-class systems
- iSBC 80/30-class systems
- other sufficiently documented early Intel development systems

The exact historical family designation should be treated according to the
period documentation rather than forced into a single modern naming scheme.

## Peripheral and expansion scope

Intellectual should emulate historically relevant hardware used with the
supported systems, whether manufactured by Intel or by a commercial or
hobbyist third party.

Potential categories include:

- RAM and ROM expansion
- serial and parallel I/O
- USARTs and UARTs
- programmable timers
- interrupt controllers
- DMA controllers
- floppy and other storage interfaces
- cassette interfaces
- paper-tape readers and punches
- displays and display adapters
- Teletype and terminal equipment
- development boards and evaluation hardware
- documented third-party expansion hardware
- hobbyist expansion hardware where sufficient technical evidence exists

The governing question is whether a device is historically relevant to a
supported early-Intel/MCS/Intellec system, not whether Intel manufactured the
device.

Standalone device models are built to the documented *logical* and digital
timing boundary. Analog electrical behavior, and target-specific board wiring,
are added only when a documented target system requires them. Each device's
documentation states what is deferred.

## Architecture goals

The machine architecture should eventually make a historical system
configurable as a topology rather than as a pile of special cases:

```text
Machine
 ├── CPU
 ├── Memory bus
 │    ├── RAM
 │    ├── ROM
 │    └── mapped devices
 ├── I/O bus
 ├── Interrupt topology
 ├── DMA topology
 ├── Clock sources
 └── External peripherals
```

This architecture should support functional accuracy, cycle/bus timing where
practical, deterministic execution, complete state save/restore, and useful
hardware-visible debugging.

Much of this exists today: the machine, clock, event, timing and state layers
in `emulator.core`; the shared memory, I/O and MCS-80/85 bus-cycle layers in
`emulator.bus`; deterministic replay; and `GenericMachine`. Interrupt and DMA
topologies, and complete historical system topologies, are still being built
out. See [architecture.md](architecture.md).

## Current development priorities

This list reflects the open work recorded in [TODO.md](TODO.md) and the
current state of the code. Update it when priorities change.

1. Complete Z80 timing and conformance (CPU-Z80-001 and CPU-Z80-002):
   exhaustive opcode/prefix conformance, the remaining interrupt/control-cycle
   edge cases, and consistency between the instruction-level and
   machine-cycle-level timing paths.
2. Complete the validation that depends on external evidence: historical
   8080/8085 software runs and comparison against independent hardware
   traces.
3. Strengthen the common MCS-80/85 machine and bus architecture, and
   reconstruct complete historical Intellec and iSBC systems from documented
   topologies. Target-specific wiring waits until a documented target is
   selected.
4. Deepen the workbench for the 8080, 8085 and Z80: the READY/WAIT,
   interrupt-opcode and bus-trace views are 8008-only today, and the Z80 has no
   interrupt request control.
5. Complete historically useful display integration and the paper-tape and
   cassette workflows for the MCS-80/85 systems, beyond the teletype console
   that the workbench now maps onto I/O ports.
6. Expand common regression/conformance infrastructure and deterministic
   replay.
7. Add documented commercial and hobbyist expansion hardware where it helps
   reproduce those systems.
8. Consider the Z80 CMOS family (CPU-Z80-003) only after the NMOS core and
   timing boundary are validated.
9. Add a Z80 machine class for a documented CP/M system once a target is
   selected; until then the workbench hosts the core in a generic machine.

## Z80 family (bounded scope)

A Zilog Z80 implementation was originally proposed as a **bounded stretch
goal** because of the Z80's direct relationship to the 8080 software ecosystem
and its importance in CP/M. That core now exists: the Z80, Z80A, Z80B and Z80H
share one implementation with documented and well-characterized undocumented
NMOS behavior, machine-cycle and per-T-state traces, WAIT insertion and
BUSREQ/BUSACK handling. See [z80_cpu_family.md](z80_cpu_family.md) and
[z80_timing.md](z80_timing.md).

The justification and the limits are unchanged:

- The Z80 *CPU core* is in scope because it is the natural extension of the
  8080 ecosystem and is what CP/M-era software actually exercises. It is held
  to the same conformance standard as the Intel cores.
- Z80 *systems* are in scope only for documented CP/M environments that are
  relevant to this ecosystem. This is not a commitment to become a generic Z80
  emulator.
- Z80 support peripherals (CTC, PIO, SIO, DMA) are not planned unless an
  in-scope CP/M system requires them.
- Z80-based systems such as the Commodore 128, MSX, ZX Spectrum, TRS-80,
  Amstrad CPC, arcade systems, and other unrelated Z80 architectures are
  explicitly outside scope unless the project scope is formally reconsidered
  later.
- The CMOS Z84C00 family is planned (CPU-Z80-003) but secondary.

## Explicit anti-feature-creep rule

A proposed CPU, peripheral, or machine should be evaluated by asking:

> Does this help reproduce the early Intel/MCS/Intellec ecosystem or a
> historically relevant system built around it?

If not, it should normally remain outside Intellectual's scope.

The project does not need another major CPU family merely to increase the
number of supported processors. Depth, historical fidelity, system topology,
and useful development/debugging facilities are preferred over breadth.

## Validation philosophy

Validation should distinguish among:

- architectural/software tests
- independent documentation-derived tests
- timing/bus conformance
- historical software execution
- emulator-to-emulator comparison
- physical-hardware comparison

Passing an automated test suite must not be described as physical-hardware
validation unless actual hardware evidence exists.

Historical binaries and other third-party test media should remain external
when redistribution rights are uncertain; the project may provide reusable
harnesses and optional execution hooks instead. The 8080 and 8085 historical
software tests are such hooks: they are skipped unless
`INTELLECTUAL_8080_TEST_DIR` / `INTELLECTUAL_8085_TEST_DIR` point at a
directory containing the programs, so a normal test run does not exercise
them.
