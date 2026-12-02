# Z80 resumable BUSREQ execution

## Current implementation

The Z80 functional executor is still instruction-oriented for most opcodes.
The resumable paths currently cover the unprefixed `LD (BC),A` (`02h`),
`LD (DE),A` (`12h`), `LD (nn),A` (`32h`) and `LD (nn),HL` (`22h`)
instructions plus ED `LD (nn),BC/DE/HL/SP`
(`ED 43/53/63/73`) when a BUSREQ sampler is installed and no callback-driven
WAIT sampler is active.

`LD (BC),A` and `LD (DE),A` are advanced as two ordered bus operations: opcode
M1 fetch (4T), followed by the destination write (3T). The address and A value
are captured after the fetch, so a BUSREQ at that boundary suspends before the
write. `LD (nn),A` is advanced as four ordered bus operations: opcode M1 fetch (4T),
low address-byte read (3T), high address-byte read (3T), and destination write
(3T). `LD (nn),HL` adds a second destination write (3T) after the same fetch and
operand-read sequence. The ED absolute pair stores add an ED prefix M1 and an
ED-opcode M1 before the two operand reads and two destination writes, for a
20T nominal sequence.

The BUSREQ callback is sampled after each completed operation. For `LD (nn),A`,
a request after either address-byte read suspends before the store. For
`LD (nn),HL`, a request after the first destination write leaves the low byte
committed and the high-byte write pending. The saved resumable state contains
the current stage, completed machine-cycle count, address bytes, resolved
destination and captured source-register value(s). After BUSREQ is released,
execution resumes at the next uncompleted operation; it does not repeat
completed reads or writes. The state is JSON-serializable and validated on load.

Fixed configured WAIT-state counts are included in the callback's final
T-state value and in the emitted cycle trace. The existing callback-driven
WAIT sampler is not yet combined with this resumable execution path.

## Scope and limitations

- Other base, DD/FD, CB, ED and interrupt operations still use the existing
  instruction-boundary BUSREQ callback behavior.
- The direct `request_bus()` path remains an instruction-boundary interface for
  ordinary instruction execution.
- The external DMA bus-available `Tx` interval is not clocked by the CPU core.
- This implementation is not a general micro-operation engine and does not
  establish full mid-instruction BUSREQ conformance.

## Regression coverage

`tests/cpu/test_z80.py` verifies suspension after the opcode fetch for
`LD (BC/DE),A` and after the second operand byte for absolute stores, absence of
pending destination writes during BUSACK, exact-once completion after release, suspension between the two writes for `LD (nn),HL` and all four ED
pair-store encodings, CPU state round-trip while suspended, address wrap, and
fixed WAIT-state extension.
The full Z80 bus-trace regression suite and project test suite are also run for
this change. These are software regressions, not physical Z80 hardware tests.
