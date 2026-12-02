# Intel 8008 Phase 4e-3 — Device-Facing Bus Transactions

## Scope

Phase 4e-3 connects the Intel 8008 bus boundary to the generic memory and I/O device interfaces. Mapped devices continue to implement only the existing `read`, `write`, `reset`, and state methods; the generic buses now expose optional transaction observers.

## Implemented

- Added `MemoryTransaction` records to `MemoryBus`.
- Added `IOTransaction` records to `IOBus`.
- Added subscribe/unsubscribe observers to both generic buses.
- `MCS8Bus` forwards integrated memory/I/O transactions to its own transaction observers.
- `Intel8008Machine` publishes device-facing transactions as framework events through `cpu.8008.transaction`.
- Memory transactions include operation, address, value, and mapped region name.
- I/O transactions include operation, port, value, and mapped port name.
- Added `MCS8Bus.peek_program()` and `MemoryBus.peek()` for timing-trace reconstruction without generating a second device transaction.
- Corrected 8008 trace execution so instruction fetch is performed once rather than once for opcode discovery and once for execution.

## Architectural boundary

The CPU remains independent of the generic event system and concrete devices. Device code is not required to know anything about the Intel 8008. A mapped device reacts through the normal generic bus `read`/`write` calls, while observers receive a separate transaction record.

This distinction is important for peripherals with side effects: timing reconstruction must not perform a second physical device read merely to construct a trace.

## 8008 relationship

The Intel 8008 defines four external machine-cycle classes: PCI instruction fetch, PCR memory read, PCC command I/O, and PCW memory write. The cycle class is presented externally during T2. citeturn0search1

Phase 4e-3 deliberately keeps the generic transaction record independent of those Intel-specific cycle classes. Phase 4e-2 remains responsible for translating 8008 T-state/cycle information into architecture-specific events. The machine adapter can therefore expose both layers without forcing generic devices to depend on the CPU implementation.

## Regression

Targeted integration and framework/CPU regression:

- **147 tests passed**
- 4004 CPU
- 4040 CPU
- 8008 CPU
- MCS-8 integration
- generic memory
- RAM
- clock
- event framework

## Next phase

Phase 4e-4 will integrate the transaction stream with the machine lifecycle/state model and validate reset/save/load behavior for mapped device observers without introducing Qt dependencies.
