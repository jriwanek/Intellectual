# Unobserved Bus Fast Path

Work item: `BUS-MCS80-002`.

## Why

Profiling a typical instruction mix showed that most of the time per instruction
went into the bus layer rather than the CPU. Every memory access built a
`MemoryTransaction`, passed it through the observer list and re-published it, and
every `Machine.step` subscribed and unsubscribed a timing accumulator and built an
event, whether or not anything was listening.

## What changed

Nothing an observer can see. Each shortcut applies only when there is nothing to
notify:

- `MemoryBus` and `IOBus` keep a running `wait_state_total` (always updated) and
  build and publish a transaction only when an observer is subscribed.
- `Machine.step` measures wait states as the difference of the two totals across
  the CPU step. A machine whose buses have no `wait_state_total` still uses the
  original accumulator observer.
- `Machine.step` builds and publishes the `machine_timing` event only when
  `EventBus.has_handlers("machine_timing")`; the replay recorder subscribes to it
  and still receives it.
- `MCS80Bus` forwards memory and I/O transactions to its own observers only while
  it has some, subscribing to the underlying buses on the first observer and
  unsubscribing on the last. The always-on forwarder used to keep every bus access
  observed.
- `MCS8Bus` (the 8008) does the same: the 8008 machine subscribes a transaction observer
  only temporarily, inside `trace_instruction`.
- `MemoryBus` remembers the last region it matched, so the common case of one large
  RAM region skips the linear search. Unmapped and out-of-range addresses still
  raise the same errors.

## Measured effect

On identical CPUTEST code the 8080 core runs about 226,000 instructions per second,
against about 109,000 before (2.1 times faster). On the table-heavy part of
CPUTEST, where the bus dominates, the gain was 111,000 to 360,000 (3.3 times). The
speed depends on the instruction mix, and machines with bus observers attached run
at the old speed. The 8008 went from about 260,000 to about 490,000 instructions per
second (1.9 times) on a small loop, with the same clock total.

## How it is tested

`tests/test_bus_fast_paths.py` checks that the totals count every access with and
without observers, that stepping leaves nothing subscribed, that observed and
unobserved machines run cycle for cycle identically on both CPUs, the fallback for
buses without a total, negative-cycle and negative-wait-state errors on both paths,
event delivery only to subscribers, lazy forwarding on and off, and that the region
cache never returns a stale or wrong region. The unchanged results were also
confirmed by running `TST8080` and `8080PRE` on both CPUs against a copy of the
emulator from before the change: registers, clock and per-step timing were
identical, and `CPUTEST` gives the same instruction count and T-state total.

## Deferred

- `Z80MemoryIOBus` is a separate class and was not changed.
- A dispatch table for the 8080 `_execute` was measured and rejected: its own time is
  about 8% of an instruction under the profiler, and the chain is already ordered with the
  common instruction classes first, so a table would save a few percent at the price of
  rewriting about 400 lines. The remaining cost is spread over `Machine.step`, the bus
  reads and the fetch path.
