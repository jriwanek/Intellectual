# Intel 8294 / 8294A Data Encryption/Decryption Unit

The arithmetic/peripheral subsystem now includes the Intel 8294 family as a
standalone Data Encryption/Decryption Unit (DEU). The device implements the
Federal Information Processing Standard DES operation used by the historical
8294, with the host-visible byte interface and status/control behavior needed
by MCS-80/MCS-85-class systems.

## Implemented

- `Intel8294` 8294 DEU model.
- `Intel8294A` higher-throughput 8294A variant.
- 56-bit DES key carried in eight parity-bearing bytes.
- Odd-parity key validation and KPE status.
- 64-bit encryption and decryption blocks.
- Enter New Key, Encrypt Data, Decrypt Data, and Set Mode commands.
- Data input/output and command/status register behavior.
- IBF, OBF, CF, DEC, and KPE status indications.
- Four Set Mode enable bits retained for OAV, SRQ, DMA, and CCMP integration.
- Seven-bit user output port.
- Busy timing and deterministic completion behavior.
- State serialization and reset.
- FIPS DES known-answer and encrypt/decrypt round-trip tests.

The implementation intentionally keeps DMA and interrupt signaling as host-
visible mode state rather than inventing a system-specific DMA controller.
Machine integration remains part of the later peripheral-integration work.
