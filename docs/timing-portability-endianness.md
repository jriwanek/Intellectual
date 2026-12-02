# Portability / Endianness

## Scope

This phase audits binary conversions and persistent state for host-endian assumptions.

## Results

- Emulator CPU, bus, RAM, ROM, and peripheral execution uses Python integers and byte-oriented containers; no native-endian `struct`, `ctypes`, NumPy, or `array` representations are used in the emulator core.
- `.tap` images are raw byte streams and therefore have no byte order.
- `.cass` uses UTF-8 JSON metadata followed by raw bytes. Its two-byte header length is explicitly **little-endian** (`<H`). The cassette format version is now validated.
- WAV export/import uses mono 16-bit PCM. Sample packing/unpacking is explicitly little-endian (`<h`), matching the RIFF/WAVE PCM representation.
- Project/state persistence now uses deterministic UTF-8 JSON with Base64 encoding for `bytes`/`bytearray` values. Tuple values are explicitly tagged. This removes Python pickle as the normal state interchange format and avoids Python-object/native-platform serialization dependencies.
- Existing projects containing `state.pkl` remain loadable for backward compatibility. New project files contain `state.json`.

## State format

The JSON state representation is deterministic: dictionary keys are sorted and separators are fixed. Binary values are encoded as Base64 under a reserved tag. This format is intended to be independent of CPU architecture and host byte order.

Direct state files written by the GUI controller use the same JSON representation.

## Supported hosts

The emulator does not depend on host CPU endianness and is intended to run on both little-endian and big-endian Python hosts. The current test environment is little-endian, so the tests validate the **format definitions** explicitly rather than emulating a big-endian interpreter.

Python-version compatibility of the JSON state format is substantially better than pickle, but it is still tied to the emulator's documented state schema. Format versioning should be added before long-term archival interchange is promised.

## Intentional byte orders

| Format | Multi-byte encoding | Reason |
| --- | --- | --- |
| `.tap` | none | byte-oriented frames |
| `.cass` header length | little-endian | explicit file-format definition |
| WAV PCM samples | little-endian | RIFF/WAVE PCM convention |
| JSON state | textual decimal / Base64 | no host byte order |
| `program.bin` | none | raw instruction bytes |

## Verification

Phase 5-23 adds tests for deterministic state encoding, byte preservation, explicit cassette little-endian encoding, cassette version rejection, portable project state, and legacy project loading.
