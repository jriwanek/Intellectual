# Debugger and Assembler Manual

## Assembly

The assembler accepts source for the Intel 4004, 4040, 8008, 8080, 8085 and the
Zilog Z80, selected by name (for example `Assembler("Zilog Z80")`), and returns
the emitted program bytes, symbols and source/address mappings. Any other CPU
name is rejected. The GUI loads the emitted bytes at the selected origin and
moves the program counter to that origin. A source `ORG` positions code within
the image, so leave it out when the load address is what you want.

### 8080, 8085 and Z80 syntax

These three share a two-pass driver and expression evaluator.

- A line is `[label:] [instruction] [; comment]`. Labels and mnemonics are
  case-insensitive. `NAME EQU expression` defines a constant.
- Directives: `ORG`, `END`, `DB`/`DEFB` (bytes and quoted strings), `DW`/`DEFW`
  (little-endian words) and `DS`/`DEFS` (a size and an optional fill byte).
- Numbers: `42`, `0FFH`, `0x2A`, `$2A`, `101B`, `0b101`, `17Q`, and character
  constants such as `'A'`. `$` is the address of the current instruction.
- Expressions: `+ - * / % & | ^ ~ << >>`, parentheses, and `HIGH` and `LOW`.
  Forward references are resolved in the second pass.
- 8-bit values must be in -128..255 and 16-bit values in -32768..65535.

The **8080 and 8085** use Intel mnemonics (`MOV A,M`, `LXI H,1234H`, `RST 7`);
the 8085 adds `RIM` and `SIM`. The twelve undocumented opcodes are not
assembled.

The **Z80** uses Zilog mnemonics (`LD A,(IX+5)`, `EX AF,AF'`, `IM 1`,
`RST 38H`). Relative jumps take the target address, not an offset (`JR NZ,LOOP`,
`DJNZ $+5`). Documented encodings are preferred over undocumented aliases. The
undocumented forms are available: `IXH`, `IXL`, `IYH` and `IYL` as operands,
`SLL` (also written `SL1`), `IN F,(C)`, `OUT (C),0`, and the register-copying
indexed forms such as `RLC (IX+3),B` and `SET 1,(IY+2),C`.

### 4004, 4040 and 8008 syntax

The 4004 and 4040 accept index registers as `R0` to `RF` (or a plain 0-15
value). Register-pair instructions conventionally use `P0` to `P7`; for
compatibility, they also accept the even register name at the start of the pair
(`R0`, `R2`, ... `RE`). `JCN` and `ISZ` take either a page offset (a value up
to `0FFH`) or a full address in the page of the following instruction, so a
label on any page can be used. On the 4040, `JUN` and `JMS` accept a full
13-bit label within the instruction's 4 KiB bank. The 8008 accepts `RST 0`
through `RST 7` for its one-byte restart instructions.

## Disassembly

`emulator.debug` provides table-driven disassemblers for every supported
processor: `Intel4004Disassembler`, `Intel4040Disassembler`,
`Intel8008Disassembler`, `Intel8080Disassembler`, `Intel8085Disassembler` and
`Z80Disassembler`. The GUI disassembly view uses them. Each decodes one
instruction at a time (`decode`) or a window around an address (`window`), with
optional symbolic labels on control-flow targets.

All of them write operands in the syntax the assembler accepts, so disassembled
text can be assembled back: hexadecimal values carry an `H` suffix (`JUN 123H`,
`LXI H,1234H`, `LD (IX+0AH),42H`), with a leading `0` when the first digit would
be a letter (`0AFH`). Jump, call and direct-address operands use a symbol when
one is given for the target; a 16-bit immediate is a constant and keeps its
value. Bytes that are not instructions are shown as `DB`.

- **4004 and 4040.** Registers are `R0` to `RF` and register pairs `P0` to
  `P7`. The 4040 additionally decodes its fourteen extension instructions
  (`HLT`, `BBS`, `LCR`, `OR4`, `OR5`, `AN6`, `AN7`, `DB0`, `DB1`, `SB0`, `SB1`,
  `EIN`, `DIN`, `RPM`). `JCN` and `ISZ` branch within the page of the address
  that follows the instruction (so an instruction in the last two bytes of a
  page branches into the next page), and `JUN` and `JMS` stay within the
  instruction's 4 KiB bank.
- **8080 and 8085.** The seven undocumented 8080 NOP bytes and the five
  undocumented 8080 control-flow aliases are shown as `DB`; the aliases execute
  as `JMP` (`CBH`), `RET` (`D9H`) and `CALL` (`DDH`, `EDH`, `FDH`). The 8085
  treats all twelve as one-byte NOPs. `RIM` and `SIM` decode on the 8085 only.
- **Z80.** All documented and undocumented forms decode, including `IXH`/`IXL`,
  `SLL` and the register-copying `DDCB`/`FDCB` forms. An `ED` opcode the core
  treats as a no-operation is shown as `DB 0EDH,xxH`, and a `DD` or `FD` prefix
  with no effect on the next instruction is shown as `DB 0DDH` (the next
  instruction decodes on its own). Relative jump targets are shown as absolute
  addresses.

## Breakpoints

Breakpoints are CPU-address-width aware. The debugger can stop before an
instruction at a matching address. Conditional breakpoints may use the
restricted architectural-register expression mechanism exposed by the
breakpoint manager.

## Stepping and running

`Machine.step()` is the canonical machine-level instruction step. It includes
CPU cycles and device wait states in unified timing. The GUI controller adds
breakpoint checks around that operation.

## Trace

The GUI controller publishes the unified `cpu.trace` instruction event after
each instruction it steps (all supported processors). The 8008 machine also
publishes detailed external bus, state, and transaction events. The 8080, 8085
and Z80 provide timing traces through their own interfaces; see
[timing-fidelity.md](timing-fidelity.md) and [z80_timing.md](z80_timing.md).
