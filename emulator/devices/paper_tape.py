# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class PaperTapeImage:
    """Raw paper-tape image.

    The canonical .tap representation is deliberately simple: one byte in the
    file represents one tape character/frame. No host-native integer packing,
    newline translation, or ASCII decoding is performed by the raw format.
    Applications may interpret those frames as 7-bit ASCII, 8-level tape,
    bootstrap records, or another historical protocol at a higher layer.
    """

    data: bytes = b""

    @classmethod
    def from_file(cls, path: str | Path) -> "PaperTapeImage":
        return cls(Path(path).read_bytes())

    @classmethod
    def from_text(cls, text: str, *, encoding: str = "ascii") -> "PaperTapeImage":
        return cls(text.encode(encoding))

    def save(self, path: str | Path) -> None:
        Path(path).write_bytes(self.data)

    def to_text(self, *, encoding: str = "ascii", errors: str = "replace") -> str:
        return self.data.decode(encoding, errors=errors)

    def __len__(self) -> int:
        return len(self.data)
