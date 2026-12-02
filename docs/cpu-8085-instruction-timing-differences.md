# Intel 8085 instruction timing differences

Phase 10-32 established the 8085 bus-event vocabulary and the basic translation
from the shared 8080 execution engine. This pass makes the timing model
instruction-accurate for the documented 8080/8085 state-count differences.

## 8085-specific state counts

The Intel instruction summary documents these important differences from the
8080:

- Conditional jump: **7/10 T-states** instead of the 8080's fixed 10.
  When the condition is false, the 8085 does not fetch the high address byte.
- Conditional call: **9/18 T-states** instead of 11/17.
  The 8085 uses a six-state opcode-fetch machine cycle and avoids the unused
  high address-byte fetch when the condition is false.
- Conditional return: **6/12 T-states** instead of 5/11.
- CALL: **18 T-states** instead of 17.
- PUSH: **12 T-states** instead of 11.
- RST: **12 T-states** instead of 11.
- INX: **6 T-states** instead of 5.
- PCHL/SPHL: **6 T-states** instead of 5.
- Register-only MOV: **4 T-states** instead of 5.
- Register INR/DCR: **4 T-states** instead of 5.
- HLT: **5 T-states** instead of 7.
- XTHL: **16 T-states** instead of 18.

The Intel 8080/8085 Assembly Language Programming Manual explicitly notes
that 8085 conditional jumps and calls fetch the third instruction byte only
when the condition is satisfied. Intel's instruction summary also lists the
8080/8085 state counts for the affected instruction families.

## Implementation

The architectural instruction engine remains shared with the 8080. The 8085
native timing session now applies a documented 8085 state transformation to
the generated machine-cycle sequence before translating it into 8085 bus
signals.

This keeps the implementation from duplicating the 8080 instruction semantics
while ensuring that the 8085 does not inherit incorrect 8080 state counts.

`Intel8085State` now explicitly includes T1 through T6 and TW. T6 is required
because the 8085 opcode-fetch machine cycle can extend to six states for
instructions such as CALL, PUSH, RST, and conditional control-flow operations.

## Validation

The regression suite covers conditional taken/not-taken paths and the major
8080/8085 timing differences listed above.

Full project validation after this pass:

- 865 passed
- 1 skipped
- `compileall` passed
