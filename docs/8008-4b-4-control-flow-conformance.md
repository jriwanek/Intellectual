# Intel 8008 Phase 4b-4 — Control-Flow Conformance

## Scope

This checkpoint covers program-counter and stack-control behavior in the Intel 8008 core:

- Conditional jumps (`JFc` / `JTc`)
- Conditional calls (`CFc` / `CTc`)
- Unconditional `JMP` and `CAL`
- Conditional returns (`RFc` / `RTc`)
- Unconditional `RET` aliases
- `RST 0` through `RST 7`
- 14-bit program-counter wrapping
- Three-byte control-flow address consumption
- Eight-entry rotating return stack behavior
- Preservation of flags and general registers during control flow

The Intel 8008 documentation specifies 9/11 states for conditional jumps/calls, 3/5 states for conditional returns, 11 states for unconditional jump/call, and 5 states for restart/return. The conditional instruction always consumes its address bytes; only the transfer and stack action depend on the condition. citeturn0search12turn0search17

## Implementation checks

The implementation was checked against the documented 14-bit PC model and eight-entry program-counter stack. The stack is modeled as a rotating eight-entry structure: after eight saved PCs, another call/restart overwrites the oldest saved entry rather than growing the stack. This matches descriptions of the 8008's eight 14-bit program counters and seven saved return levels. citeturn0search2

The instruction metadata was also corrected so register names use the actual 8008 register set `A B C D E H L` rather than treating the final two registers as `F/G`.

## Test coverage

The dedicated 8008 test module now contains **37 passing tests**.

The Phase 4b-4 additions specifically verify:

1. All eight condition codes for both conditional jump and conditional call encodings.
2. Both taken and not-taken outcomes.
3. Correct 9/11-state timing.
4. Correct sequential PC after a not-taken three-byte instruction.
5. Correct return-address push (`PC + 3`) for calls.
6. All unconditional jump/call opcode aliases and boundary addresses through `0x3FFF`.
7. All eight conditional return conditions, including 3/5-state behavior.
8. All unconditional return aliases.
9. All eight restart vectors and their saved return addresses.
10. LIFO stack operation and eight-level overflow/rotation behavior.
11. 14-bit PC wrapping while fetching a three-byte control instruction across `0x3FFF`.
12. Preservation of flags and general registers by control-flow operations.
13. Reserved opcode trapping for `0x22`, `0x2A`, `0x32`, `0x38`, `0x39`, and `0x3A`.

## Result

**Phase 4b-4: PASS**

Command used:

```text
PYTHONPATH=. pytest -q tests/cpu/test_8008.py
```

Result:

```text
37 passed in 6.04s
```

Phase 4c remains responsible for externally visible bus-cycle timing and READY/WAIT behavior; the state counts validated here are instruction-level execution timing rather than a cycle-accurate bus model.
