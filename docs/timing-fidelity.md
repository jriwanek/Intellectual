# Timing and Fidelity

The project distinguishes architectural CPU timing, bus timing, device wait
states, and machine-wide elapsed cycles.

## CPU timing

4004/4040 timing is represented using their MCS-4 eight-phase instruction
cycle model. The 4004 uses 8 clocks for one-word instructions and 16 for
two-word instructions.

The 8008 exposes T-state and external bus-cycle reconstruction, including
READY/WAIT, interrupt, HALT/STOPPED, and startup behavior.

The 8080 and 8085 are modeled per T-state, with READY/WAIT insertion, HOLD/HLDA
bus ownership, RESET, HALT and interrupt-acknowledge behavior; the 8085 adds
its ALE/multiplexed-bus phases. They share the MCS-80/85 machine-cycle and
timing-trace layers in `emulator.bus`.

The Z80 exposes machine-cycle traces and per-T-state entries with WAIT
insertion and BUSREQ/BUSACK. CPU-generated clocks (for example the extra
clocks in an extended M1 or in indexed addressing) are reported as intrinsic
timing rather than as WAIT states. Z80 timing conformance is still in
progress; see [z80_timing.md](z80_timing.md).

## Device timing

Memory and I/O transactions may report deterministic wait states. A
`TimingAccumulator` collects those waits during a CPU operation.

## Unified timing

For each `Machine.step()`:

```text
machine cycles = CPU cycles + observed bus/device wait states
```

Attached devices and the machine clock advance by that combined value. The
`machine_timing` event exposes the split and total.

## Fidelity boundary

The emulator targets deterministic architectural and digital bus behavior. It
does not currently model analog electrical propagation, exact setup/hold
windows, recorder wow/flutter, or other continuous physical effects unless
explicitly represented by a device model.

Timing and bus behavior are validated by automated tests derived from the
manufacturers' documentation. They have not been compared with physical
hardware or independent hardware traces; the open validation items are listed
in [TODO.md](TODO.md).
