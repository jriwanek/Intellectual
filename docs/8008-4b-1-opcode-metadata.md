# Intel 8008 Phase 4b-1 — Opcode Metadata Conformance

Status: **complete**

## Scope

Phase 4b-1 establishes a machine-readable metadata table for all 256 byte values of the Intel 8008 opcode space. It is deliberately separate from execution logic so later conformance tests can compare execution against an independent description.

Each entry contains:

- opcode
- mnemonic
- instruction length in bytes
- minimum processor states
- flags affected

The original Intel documentation describes one-, two-, and three-byte instruction formats and gives minimum state counts for the instruction families. The 8008's documented processor cycle uses T1/T2 for address output, T3 for instruction/data transfer, and T4/T5 when required for execution. (Intel 8008 CPU manual, April 1972; November 1972 Users Manual.)

## Complete opcode coverage

`INSTRUCTIONS` contains exactly 256 entries, indexed directly by opcode.

The explicitly reserved encodings are:

- `22h`
- `2Ah`
- `32h`
- `38h`
- `39h`
- `3Ah`

The three HLT encodings represented by the implementation are `00h`, `01h`, and `FFh`.

RET has the documented alias encodings `07h`, `0Fh`, `17h`, `1Fh`, `27h`, `2Fh`, `37h`, and `3Fh`.

## Instruction families

| Range | Family | Typical states |
|---|---|---:|
| `00–3F` | HLT, rotate, return, RST, INC/DEC, immediate operations | 3–9 |
| `40–7F` | conditional/unconditional control and I/O | 6–11 |
| `80–BF` | ALU register/memory operations | 5/8 |
| `C0–FE` | register/memory transfers | 5/7/8 |
| `FF` | HLT | 4 |

Conditional control metadata uses `(9, 11)` to represent not-taken/taken timing. Conditional return metadata uses `(3, 5)` in the same order.

## Execution checks completed

The Phase 4b-1 test set verifies:

1. all 256 opcode metadata entries exist;
2. opcode indexes match their table entries;
3. the metadata lookup returns the canonical table entry;
4. all six reserved opcodes trap;
5. representative timing values agree with execution;
6. all RET aliases execute;
7. the previously unguarded `INC/DEC M` encodings (`38h/39h`) are treated as reserved instead of indexing a nonexistent eighth register.

## Result

Current Phase 4b working tree: **321 tests passed**.

This is the completion checkpoint for 4b-1. It does **not** constitute the final Phase 4b archive.

## Primary references

- Intel, *8008 8-Bit Parallel Central Processor Unit*, April 1972.
- Intel, *8008/8008-1 Microprocessors Users Manual*, November 1972.
- Intel, *MCS-8 Micro Computer Set 8008 8 Bit Parallel Central Processor Unit Users Manual*, later revisions.

Intel's historical page identifies the 8008 as the first 8-bit programmable microprocessor and dates its introduction to April 1972. The original manual describes the 14-bit address capability, seven 8-bit data registers, eight 14-bit stack registers, and interrupt capability.
