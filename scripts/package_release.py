#!/usr/bin/env python3
# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Create a clean Intellectual release archive."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

EXCLUDED_DIRS = {"__pycache__", ".pycache_test", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def excluded(path: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in path.parts) or path.suffix in EXCLUDED_SUFFIXES


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument(
        "--version", required=True, help="release version to write to pyproject.toml"
    )
    args = parser.parse_args()
    root = args.source.resolve()
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        raise SystemExit("source tree does not contain pyproject.toml")
    text = pyproject.read_text(encoding="utf-8")
    updated, count = __import__("re").subn(
        r'(?m)^(version\s*=\s*)"[^"]+"$', rf'\g<1>"{args.version}"', text, count=1
    )
    if count != 1:
        raise SystemExit("could not locate project version in pyproject.toml")
    pyproject.write_text(updated, encoding="utf-8")
    with zipfile.ZipFile(args.archive, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_dir() or excluded(path.relative_to(root)):
                continue
            archive.write(path, path.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
