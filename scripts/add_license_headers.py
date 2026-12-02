#!/usr/bin/env python3
# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Add, or verify, the project license header on Python source files.

Usage:
    python scripts/add_license_headers.py            # add missing headers
    python scripts/add_license_headers.py --check    # exit 1 if any are missing

The tool is idempotent: a file whose first lines already contain an
``SPDX-License-Identifier`` is left untouched. A leading shebang line and any
PEP 263 encoding declaration are preserved above the header.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADER = (
    "# Intellectual - early Intel microprocessor emulator\n"
    "# Copyright (C) 2026 Jasmine Iwanek\n"
    "# SPDX-License-Identifier: GPL-2.0-or-later\n"
)
DEFAULT_ROOTS = ("emulator", "tests", "scripts")
EXCLUDED_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "build",
    "dist",
}
_CODING = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")


def has_header(text: str) -> bool:
    return "SPDX-License-Identifier" in "".join(text.splitlines(keepends=True)[:10])


def with_header(text: str) -> str:
    """Return *text* with the license header inserted, if it is missing."""
    if has_header(text):
        return text
    lines = text.splitlines(keepends=True)
    keep = 0
    if lines and lines[0].startswith("#!"):
        keep = 1
    if len(lines) > keep and _CODING.match(lines[keep]):
        keep += 1
    rest = lines[keep:]
    return "".join(lines[:keep]) + HEADER + ("\n" + "".join(rest) if rest else "")


def python_files(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        candidates = [root] if root.is_file() else sorted(root.rglob("*.py"))
        found.extend(p for p in candidates if not EXCLUDED_DIRS.intersection(p.parts))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="files or directories (default: %s)" % " ".join(DEFAULT_ROOTS),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report missing headers instead of adding them",
    )
    args = parser.parse_args()
    roots = args.paths or [Path(p) for p in DEFAULT_ROOTS if Path(p).exists()]
    missing = 0
    for path in python_files(roots):
        text = path.read_text(encoding="utf-8")
        updated = with_header(text)
        if updated == text:
            continue
        missing += 1
        if args.check:
            print(f"missing license header: {path}")
        else:
            path.write_text(updated, encoding="utf-8", newline="")
            print(f"added license header: {path}")
    return 1 if (args.check and missing) else 0


if __name__ == "__main__":
    sys.exit(main())
