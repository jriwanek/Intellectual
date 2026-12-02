# MCS-80/85 Timing Trace Interchange

Phase 10-80 makes the common MCS-80/85 semantic timing trace portable outside
an active emulator process. This is the next layer above Phase 10-79's direct
trace attachment: a captured trace can now be serialized, stored, transferred,
and reconstructed without retaining CPU-specific electrical timing objects.

## Implementation

`MCS80TimingTrace` now provides:

- `to_dict()` / `from_dict()` for a versioned dictionary representation.
- `dumps()` / `loads()` for deterministic JSON interchange.
- preservation of `max_events` and the `truncated` capture indication.
- preservation of all common semantic timing fields.
- validation of the trace format and version during import.
- rejection of malformed event collections and traces exceeding their declared
  bounded capacity.

The interchange format is intentionally semantic. It does not serialize the
8080 status/SYNC/DBIN signals or the 8085 IO/M, S1/S0, ALE, RD/WR, INTA and
related electrical fields. Those remain available through the native timing
models when CPU-specific validation is required.

## Intended use

This provides a stable artifact boundary for:

- emulator-to-emulator timing comparisons;
- regression trace files;
- review of captured timing sequences;
- future independent hardware trace conversion;
- later tooling that compares common MCS-80/85 behavior without requiring the
  original CPU object.

It does not constitute physical-hardware validation. Independent hardware
capture remains a separate future activity requiring suitable hardware and a
known trace format.

## Additional cleanup

Phase 10-80 also corrected the `emulator.bus` export list. The previous
`__all__` entry accidentally combined multiple symbol names into one string,
which made wildcard imports incomplete. Regression coverage now checks that
all public bus exports are actually importable.

## Validation

The complete automated suite passes with:

```text
1079 passed, 3 skipped
```
