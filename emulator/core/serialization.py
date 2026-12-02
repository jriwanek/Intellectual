# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import base64
import json
from typing import Any

BYTES_TAG = "__retro_emulator_bytes__"
TUPLE_TAG = "__retro_emulator_tuple__"


def _encode(value: Any) -> Any:
    if isinstance(value, bytes):
        return {BYTES_TAG: base64.b64encode(value).decode("ascii")}
    if isinstance(value, bytearray):
        return {BYTES_TAG: base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, tuple):
        return {TUPLE_TAG: [_encode(item) for item in value]}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _encode(item) for key, item in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"unsupported state value: {type(value).__name__}")


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if isinstance(value, dict):
        if set(value) == {BYTES_TAG}:
            return base64.b64decode(value[BYTES_TAG], validate=True)
        if set(value) == {TUPLE_TAG}:
            return tuple(_decode(item) for item in value[TUPLE_TAG])
        return {key: _decode(item) for key, item in value.items()}
    return value


def dumps_state(state: dict[str, Any]) -> bytes:
    """Encode emulator state as deterministic UTF-8 JSON."""
    return json.dumps(
        _encode(state), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def loads_state(data: bytes) -> dict[str, Any]:
    """Decode state JSON produced by :func:`dumps_state`."""
    value = _decode(json.loads(data.decode("utf-8")))
    if not isinstance(value, dict):
        raise ValueError("emulator state root must be an object")
    return value
