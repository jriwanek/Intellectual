# State and Project Formats

## State serialization

Core state is encoded as deterministic UTF-8 JSON. Dictionary keys are sorted,
JSON separators are canonicalized, and byte strings are represented with a
Base64 marker. Tuples have an explicit tuple marker.

This makes state representation independent of host CPU byte order.

## Project container

A project is a ZIP container with:

- `project.json` — format/version and machine configuration.
- `state.json` — serialized machine state.
- `program.bin` — optional raw program bytes.

The current project format version is 1.

Legacy projects containing `state.pkl` can still be loaded for compatibility,
but new projects use `state.json`. Pickle is not considered a stable
cross-version interchange format.

## Binary images

- `.tap` — raw bytes, no integer byte order.
- `.cass` — explicit little-endian 16-bit header length plus raw bytes.
- WAV — standard RIFF/WAVE representation with little-endian PCM samples.
- `program.bin` — raw bytes.
