# 8080 native miscellaneous accumulator operations

## Scope

This step moves the remaining one-byte accumulator/control operations in the
8080 miscellaneous group onto the native per-T-state executor:

- `RLC` (`07h`)
- `RRC` (`0Fh`)
- `RAL` (`17h`)
- `RAR` (`1Fh`)
- `DAA` (`27h`)
- `CMA` (`2Fh`)
- `STC` (`37h`)
- `CMC` (`3Fh`)

Intel's 8080 instruction tables specify four clock states for each of these
instructions. citeturn0search11turn0search12

## Native execution

Each instruction now has the normal FETCH `T1/T2/T3` sequence followed by an
architectural operation at `T4`. No additional memory or I/O machine cycle is
introduced.

The native path reuses the functional `DAA` implementation so decimal-adjust
behavior does not diverge between functional and T-state execution. `CMA`,
`STC`, and `CMC` preserve all flags other than the carry flag where the
instruction explicitly changes it; the rotate instructions change only carry.

## PC and timing

All eight instructions are classified as one-byte instructions by the native
session, so completion advances `PC` by one byte. Their timing remains four
T-states.

## Validation

The step adds coverage for:

- all four rotate operations, including carry input/output;
- `DAA` result/flag behavior through the existing functional helper;
- flag preservation for `CMA`;
- carry-only effects for `STC` and `CMC`;
- four-state native traces and one-byte `PC` advancement.

HLT, interrupt acknowledge, and HOLD/HLDA remain separate timing work because
they are CPU/bus-state mechanisms rather than ordinary four-state instruction
execution.
