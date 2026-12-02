# Z80 BUSREQ/BUSACK execution boundary

## Implemented behavior

`request_bus()` remains an instruction-boundary request for the ordinary
instruction executor. The callback installed by `set_busreq_sampler()` also
retains instruction-boundary sampling for instruction forms that do not yet
have a resumable execution path.

The first per-machine-cycle resumable paths are the unprefixed `LD (nn),A`
and `LD (nn),HL` operations plus ED `LD (nn),BC/DE/HL/SP`. When the callback is
installed and callback-driven WAIT sampling is not active, the CPU samples
BUSREQ after each completed M-cycle. The byte and word stores can suspend before
their first write or between their low- and high-byte writes. Pending operations
resume after `release_bus()` and completed bus operations are not re-executed.
Their execution positions and captured operands are included in serialized CPU
state.

The callback receives the machine-cycle number within the instruction and the
final T-state count for that cycle. Fixed configured WAIT-state counts are
included. The callback itself is not serialized. BUSACK is represented by a
zero-duration timing event and a high-impedance T-state; the external master's
bus-available `Tx` duration remains outside the CPU clock model.

## Why the original trace truncation was incorrect

The original functional executor completed every memory and I/O side effect
inside `step()` before `step_timed()` assembled the bus trace. Truncating the
trace at an intermediate cycle therefore did not suspend execution: later
writes or I/O operations had already happened. The old behavior could show a
store stopping before its write even though memory had already changed.

The resumable store paths address this for `LD (nn),A`, `LD (nn),HL` and ED
`LD (nn),rr` by delaying each write until its actual bus operation. They do not
make the remaining instruction set resumable.

## Deferred work

CPU-Z80-002 remains open. The resumable path must be expanded to the remaining
base, DD/FD, CB, ED, indexed-CB and interrupt operations. Callback-driven WAIT
sampling must also be integrated with the per-cycle suspension path; at present
that combination uses the ordinary instruction-boundary behavior. The external
bus-available `Tx` interval and arbitrary external-master bus activity are not
clocked by the CPU core.

A full claim of Z80 BUSREQ conformance requires tests that prove no later bus
operation occurs before BUSACK, preserve intermediate register/control state,
and resume each pending operation exactly once across memory, I/O, HALT and
interrupt boundaries. The current tests are software regressions, not
physical-silicon validation.

## Regression coverage

- `LD (nn),A` suspends after the high address-byte read without changing the
'target memory, then performs the pending write exactly once after release.
- A suspended `LD (nn),A` survives CPU state save/load with its pending target,
  data and execution stage intact.
- Fixed WAIT-state counts extend each sampled M-cycle and are reflected in the
  callback's final T-state argument and the emitted timing events.
- Other instruction forms retain their complete instruction-boundary traces;
  NMI/INT acknowledge and HALT boundary behavior remain covered by the existing
  Z80 timing tests.
