# Intel 8080/8085 undocumented opcode behavior

Work item: `CPU-8080-001`.

## Intel 8080

The undocumented bytes `08h`, `10h`, `18h`, `20h`, `28h`, `30h`, and `38h`
execute as one-byte NOPs. The remaining five bytes are aliases:

| Opcode | Operation | Length | T-states |
| --- | --- | ---: | ---: |
| `CBh` | `JMP a16` | 3 bytes | 10 |
| `D9h` | `RET` | 1 byte | 10 |
| `DDh` | `CALL a16` | 3 bytes | 17 |
| `EDh` | `CALL a16` | 3 bytes | 17 |
| `FDh` | `CALL a16` | 3 bytes | 17 |

The functional core and native timed-execution path implement the same control
flow and stack effects. Regression tests check target loading, return-address
push/pop, stack-pointer changes, and the documented machine-cycle totals.

## Intel 8085

All twelve undocumented bytes remain one-byte NOPs. This is an explicit
compatibility decision for this core; the 8080 aliases are not inherited. Both
functional execution and the stateful timed path preserve one-byte PC advance
and leave the stack unchanged. Its timing metadata also reports one FETCH
machine cycle and four T-states for each byte.

## Deliberate boundary

The assembler/disassembler instruction tables continue to list documented
instructions only. These undocumented bytes therefore remain displayed as data
rather than being given canonical mnemonic spellings. This change does not add
the 8085's separately documented-but-undocumented instruction extensions.
