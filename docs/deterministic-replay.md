# Deterministic Replay

The emulator now has a deterministic replay format for regression and debugging.

## Format

Replay files are UTF-8 JSON with:

- `format`: `retro-emulator-replay`
- `version`: format version
- `initial_state`: complete machine state at recording start
- `events`: external inputs with machine-cycle timestamps and sequence numbers
- `checkpoints`: SHA-256 state hashes at machine instruction boundaries

## Recorded inputs

The controller records:

- serial terminal input
- Intel 8008 READY transitions
- CPU interrupt assertions and clears

Events are timestamped against the machine clock. Peripheral playback remains deterministic because its position/state and machine timing are part of the saved state.

## Replay

`ReplayPlayer` restores the initial state, applies events at their recorded cycle, executes the same machine-level steps, and verifies the resulting state hash after every recorded checkpoint.

A mismatch raises `ReplayMismatch` rather than silently continuing.

## Scope and limitations

Replay is deterministic at the emulator API boundary. It does not attempt to record host GUI timing, wall-clock scheduling, audio-device jitter, or other host-side effects. External input should enter through the controller/device interfaces covered by the recorder.
