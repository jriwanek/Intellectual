# Intel 8080 native register/control timing

This increment extends the native per-T-state 8080 executor to the register-pair and register-transfer instructions that do not require external memory transactions:

- DAD B/D/H/SP
- PCHL
- SPHL
- XCHG

The implementation keeps the existing stateful timing-session interface and performs the architectural operation at an explicit internal T-state. PCHL uses an architectural PC override so the normal instruction-completion PC increment does not overwrite the transferred address.

DAD updates only CY; S/Z/AC/P remain unchanged. PCHL transfers HL to PC, SPHL transfers HL to SP, and XCHG exchanges DE with HL. These semantics agree with Intel's 8080 programming documentation. The published timing table gives DAD 10 T-states, PCHL/SPHL 5, and XCHG 4.

Stack memory operations and conditional/direct control-flow instructions remain for subsequent native-timing increments.

## Validation

Dedicated timing tests cover DAD carry behavior, preservation of the other flags, PCHL, SPHL, and XCHG. The complete project test suite is run before packaging.
