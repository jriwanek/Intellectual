# Cassette waveform fidelity

## Scope

The cassette subsystem now has both a deterministic logical image layer and an audio waveform layer. The CPU cores remain independent of cassette hardware; the drive attaches to the shared serial peripheral path.

## Logical image

`.cass` is a portable binary container with:

- `RETCASS1` magic
- versioned JSON metadata
- explicit cassette profile
- explicit data length
- raw byte stream

Multi-byte container fields use little-endian encoding explicitly. Raw `.bin` files remain supported as convenience imports.

## KCS-300 waveform

The initial audio profile is Kansas City Standard compatible:

- 300 baud
- 1200 Hz for binary 1 / mark
- 2400 Hz for binary 0 / space
- 8 data bits, least-significant bit first
- 2 stop bits
- 11 bits per character frame

WAV export defaults to mono, signed 16-bit PCM at 44.1 kHz, with a short silent leader and trailer.

WAV import performs deterministic frequency classification and frame validation. It is intended to decode generated KCS-compatible tapes and clean external recordings; it is not yet an analog-noise-perfect modem.

## Timing

Logical PLAY advances from emulator clock cycles rather than wall-clock timers. The drive preserves fractional cycles-per-frame so non-integral clock/baud ratios do not accumulate systematic timing error.

## GUI

The dedicated Cassette tab provides:

- Load `.cass` / `.bin`
- Import WAV
- Play
- Record
- Stop
- Rewind
- Eject
- Save `.cass`
- Export WAV
- position, motor, mode, profile, baud and duration status

## Compatibility

The cassette drive can be attached to Intel 4004, 4040 and 8008 machines through the existing external serial interface. No CPU-core changes are required.

## Limitations / future work

- analog noise, wow/flutter and amplitude recovery are not modeled
- multiple historical cassette modulation profiles are not yet included
- WAV auto-detection of baud/frequency profiles is not yet implemented
- cassette motor/sense lines are modeled logically rather than electrically
