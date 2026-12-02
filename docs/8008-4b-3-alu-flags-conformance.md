# Intel 8008 Phase 4b-3 — ALU and Flag Conformance

## Scope

This checkpoint exhaustively validates the Intel 8008 accumulator ALU families:

- ADD
- ADC (add with carry)
- SUB
- SBB (subtract with borrow)
- AND
- XOR
- OR
- CMP

The tests cover register, memory, and immediate operands.

## Reference model

For every accumulator value `0x00..0xFF` and operand value `0x00..0xFF`, the test model independently computes the result and flags.

`ADC` and `SBB` are tested with both possible incoming carry states. The other operations are tested with carry initialized to a known value so that incorrect carry clearing/preservation is exposed.

For subtraction, the 8008 carry flag is treated as a borrow indicator: it is set when the mathematical subtraction underflows. The Intel documentation describes subtraction underflow as setting the carry flip-flop. citeturn0search4

Logical operations clear carry and update the result flags. Intel's 8008 manual states that ALU operations affect all flag flip-flops; the exhaustive tests verify the implementation's carry behavior as well. citeturn0search4

CMP performs the same subtraction for flag purposes but leaves accumulator A unchanged. The manual explicitly documents that compare does not modify the accumulator. citeturn0search2

## Exhaustive coverage

Each ALU family is tested for all 65,536 combinations of A and operand.

- ADD/SUB/AND/XOR/OR/CMP: 65,536 cases each per operand form.
- ADC/SBB: 131,072 cases each per operand form because both carry inputs are tested.
- Operand forms: register, memory, immediate.

Thus each of the three operand forms receives the complete ALU Cartesian product.

## Timing checks

The tests verify 5 states for register ALU operations and 8 states for memory/immediate ALU operations, consistent with the 8008 instruction table. citeturn0search2turn0search4

## Result

The Phase 4b-3 implementation passes the exhaustive ALU/flag tests.

At the checkpoint, the dedicated 8008 test module reports:

`26 passed`

The three new exhaustive tests contain the large Cartesian-product loops; the pytest count remains small because each family/operand form is represented by one test function.

## Next

Phase 4b-4: control-flow conformance — conditional/unconditional jumps, calls, returns, restart instructions, stack behavior, and boundary conditions.
