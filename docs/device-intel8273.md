# Intel 8273 HDLC/SDLC Protocol Controller

## Scope

This phase adds a logical Intel 8273/8273-4/8273-8 programmable HDLC/SDLC
protocol-controller model for the MCS-80/MCS-85 ecosystem.

The Intel documentation describes the 8273 as an intelligent peripheral that
accepts commands and parameters from the CPU, executes frame-level operations,
and reports completion through result registers and separate transmitter and
receiver interrupt paths. The command interface uses the MCS-80/85 bus and
A1/A0 register selection. citeturn2search15turn2search18

## Implemented

- CPU command, parameter, result and status interface.
- Documented status bits for command busy/full, parameter/result buffering and
  Tx/Rx interrupt/result availability.
- Mode-register set/reset commands:
  - one-bit delay;
  - data-transfer mode;
  - operating mode;
  - serial I/O mode.
- General, selective and selective-loop receive command foundations.
- Transmit frame, transparent transmit and loop transmit foundations.
- Transmit abort commands.
- Port A and Port B logical modem-control state.
- Port-B bit set/reset commands.
- Non-DMA byte-at-a-time transmit and receive transfers.
- Logical external frame injection through `receive_frame()`.
- Tx/Rx completion result codes and interrupt observers.
- Deterministic state save/load and non-consuming `peek()` inspection.
- Configurable `Intel8085Machine.attach_8273()` integration.

The 8273 command summary documents General Receive (`C0`), Selective Receive
(`C1`), Selective Loop Receive (`C2`), Transmit Frame (`C8`), Transparent
Transmit (`C9`), Loop Transmit (`CA`), the abort commands, and the modem-control
commands. citeturn4search1turn4search0

## Fidelity boundary

The model intentionally operates on already-decoded frames. It does **not**
yet emulate:

- NRZI encoder/decoder electrical behavior;
- DPLL clock recovery;
- zero-bit insertion/deletion at the serial bit level;
- exact flag/abort bit timing;
- modem clock waveforms;
- electrical Tx/Rx DMA request/acknowledge timing;
- a specific historical board's 8255/8253/8257/interrupt-controller wiring.

The 8273 documentation identifies NRZI, DPLL recovery, automatic FCS handling,
DMA support and 64-Kbaud-class operation as hardware functions; those are
therefore kept as explicit future fidelity work rather than being represented
by a misleading byte-level approximation. citeturn0search24turn0search25

## 8085 integration

`Intel8085Machine.attach_8273()` provides a configurable logical I/O window,
with the common historical IBM PC Portable/SDLC mapping of `0x388` available as
the default. Historical software documentation shows the 8273 status/command
register at `0x388`, result/parameter at `0x389`, and separate Tx/Rx interrupt
result ports at `0x38A`/`0x38B`; the complete IBM adapter also places reset/data
and supporting 8255/8253 circuitry around those ports. citeturn4search0

The current generic attachment intentionally does not claim to reproduce that
entire IBM adapter topology.

## Validation

Dedicated regression coverage: **8 passed**.

Coverage includes command/status sequencing, mode masks, modem-control bit
operations, non-DMA transmit/receive, selective address filtering, state
round-trip, adapter access, and 8085 attachment.


Validation update: the full project suite now passes **1255 tests with 4 skips**. The remaining open work is electrical NRZI/DPLL/bit timing and documented DMA integration.
