# Paper-Tape Format and ASR-33 Cleanup

## Canonical image format

The emulator uses `.tap` as a **raw paper-tape image** format:

- one file byte represents one tape character/frame;
- bytes are preserved exactly;
- no implicit text encoding or newline conversion occurs;
- 7-bit ASCII is the normal ASR-33 interpretation, but 8-bit values are preserved so the container can represent raw 8-level tape data;
- application-specific record formats are layered above the raw tape image.

This avoids conflating a physical tape image with an assembler, ROM-programmer, or bootstrap record format.

## Text interchange

Text can be imported/exported separately using an explicit encoding. ASCII is the default. Text conversion is therefore a convenience operation, not part of the `.tap` file format.

## Historical target

The peripheral model targets the **Teletype Model 33 ASR (ASR-33)** as used with Intel development systems. The emulator models its software-visible terminal, reader, and punch behavior rather than electrically simulating the current-loop hardware.

## Next refinements

- Add GUI tape-image preview and hex/ASCII inspection.
- Add explicit application-specific tape codecs where historical formats are identified.
- Preserve leader/trailer/RUBOUT bytes as raw data rather than silently stripping them.
