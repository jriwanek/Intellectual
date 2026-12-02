# CPU Technical Reference

## Common CPU contract

The GUI and generic machine layer use the common CPU interface rather than
assuming a particular register set or address width. CPU-specific details are
exposed through capabilities, register enumeration, tracing, and the relevant
machine/bus boundary.

## Intel 4004

The 4004 has a 12-bit program counter, sixteen 4-bit index registers, a
4-bit accumulator, carry/link state, and a three-level return stack. Its MCS-4
boundary models program ROM, RAM banks, RAM registers/status/ports, and the
relevant I/O latches.

The core implements the full architectural instruction set: JCN, FIM, FIN, JIN,
JUN, JMS, INC, ISZ, ADD, SUB, LD, XCH, BBL, LDM, the I/O and RAM instructions,
the accumulator-group instructions, TEST, DCL and SRC state. The `MCS4Bus`
provides 4 KiB of program memory, configurable RAM banks, 4002-style
main/status/port storage, and 4001-style I/O latches.

Instruction timing is represented at instruction granularity: one-word
instructions consume 8 clock periods and two-word instructions consume 16.
The core intentionally does not claim native WPM support; that operation is a
programmable-memory bus extension.

## Intel 4040

The 4040 extends the 4004 execution model with a 13-bit effective ROM address,
eight-level stack, interrupt shadow registers, bank-selection controls,
additional control/logic instructions, interrupt enable/disable, and the RPM
bus hook. Specifically:

- 13-bit effective ROM addressing through two 4 KiB banks (DB0/DB1 select the
  ROM bank);
- sixteen index registers shared with the 4004 plus eight interrupt shadow
  registers, with SB0/SB1 register-bank selection;
- HLT/BBS interrupt control and EIN/DIN interrupt enable;
- LCR, OR4/OR5 and AN6/AN7.

The bus is kept separate from the CPU so the 4289 and program-memory behavior
can be refined without coupling it to the instruction core. The extension
opcodes (`01` to `0E`; `0F` is unused) are listed in
`emulator/cpu/intel4040/instructions.py`.

## Intel 8008

The 8008 provides A/B/C/D/E/H/L registers, a 14-bit program counter, a
seven-level stack, four condition flags, 16 KiB of address space, and 32 I/O
ports. The timing layer models external T-state behavior including T1/T1I,
T2, WAIT, T3, T4, T5, and STOPPED states, plus READY/WAIT and interrupt bus
behavior. Instructions are one, two or three bytes long.

`Intel8008.trace_next_instruction()` returns the architectural T-state schedule
for the next instruction. The external bus trace reconstructs PCI, PCR, PCC and
PCW cycles for the implemented instruction families, including operand reads,
memory accesses and I/O cycles. Interrupt traces expose T1I, preserve the
interrupted address, show the externally supplied instruction at T3,
reconstruct additional operand cycles, and apply READY/WAIT behavior to the
interrupt cycle. The detailed notes are in
[8008-4c-1-timing-state-foundation.md](8008-4c-1-timing-state-foundation.md),
[8008-4c-5-interrupt-bus-cycles.md](8008-4c-5-interrupt-bus-cycles.md) and
[8008-4c-6-final-timing-validation.md](8008-4c-6-final-timing-validation.md).

## Intel 8080

The 8080 core provides A/B/C/D/E/H/L registers, a 16-bit program counter and
stack pointer, the Sign/Zero/Auxiliary Carry/Parity/Carry flags, 64 KiB of
memory, and 256 I/O ports. It covers the full instruction set, including seven undocumented one-byte
NOPs and the undocumented `CB`/`D9`/`DD`/`ED`/`FD` JMP/RET/CALL aliases,
interrupt acceptance with EI-delay semantics,
wake-up from HLT, and RST/CALL interrupt entry.

The timing layer executes per T-state (T1, T2, TW, T3, T4, T5) with documented
status-word encoding, READY/WAIT insertion, HOLD/HLDA bus ownership, external
RESET, and interrupt acknowledge. Timing and bus behavior are checked against
the Intel documentation by automated tests; they have not been compared with
physical hardware.

## Intel 8085

The 8085 reuses the 8080 core and adds SIM/RIM, serial input/output, and the
five-input interrupt system. Its timing layer provides 8085-specific state
counts (including the conditional-fetch optimization and extended internal
states), IO/M and S1/S0 status, ALE with multiplexed AD0-AD7 address/data
phases, RD/WR timing, READY wait states, HOLD/HLDA, and interrupt-acknowledge
and RESET timing.

## Zilog Z80 family

The Z80, Z80A, Z80B and Z80H share one implementation; the speed grade is model
metadata. The core provides the main and alternate AF/BC/DE/HL register sets,
PC, SP, IX, IY, I and R, IFF1/IFF2, and interrupt modes 0, 1 and 2. It covers
the base, CB, ED, DD/FD and DDCB/FDCB instruction groups, including the
undocumented NMOS behavior that CP/M-era software can depend on (X/Y flag
behavior, Q-factor tracking, WZ/MEMPTR, IXH/IXL/IYH/IYL, and `ED70`/`ED71`).

`step_timed()` returns the machine-cycle sequence for an instruction and
populates per-T-state `Z80TState` entries, with deterministic WAIT insertion,
BUSREQ/BUSACK handling, and NMI and maskable-interrupt acknowledge cycles.
Clocks that the CPU generates itself are kept separate from externally
inserted WAIT states. Timing conformance is still in progress; see
[z80_cpu_family.md](z80_cpu_family.md) and [z80_timing.md](z80_timing.md). The
Z80 has no machine class yet; the workbench runs it in a generic machine with 64
KiB of RAM, and it has an assembler and disassembler (`emulator/cpu/zilogz80/instructions.py`
is the shared instruction table). The CMOS Z84C00 family is not implemented.
