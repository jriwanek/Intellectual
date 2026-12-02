#!/usr/bin/env python3
# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""List the test groups of a CP/M instruction exerciser, or build an image that runs only some.

8080EXM, ZEXDOC and ZEXALL are built from the same macros: a table of pointers (ending in a zero
word) to fixed-size test groups, each of which carries its name as a ``$``-terminated string. A
full run takes billions of instructions, so being able to run one group (and compare its CRC with
the one the program carries) is how these are practical on a slow emulator::

    python scripts/exerciser_subset.py cpu_tests/8080EXM.COM --list
    python scripts/exerciser_subset.py cpu_tests/8080EXM.COM --select daa -o /tmp/daa.com
    python scripts/run_com.py /tmp/daa.com --checkpoint daa.json --resume --time-limit 270

``--select`` takes a 1-based number or a case-insensitive part of a group's name, and may be
repeated; the selected groups run in their original order.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ORIGIN = 0x0100  # CP/M loads a COM image here
NAME_OFFSET = 0x41  # the name string's offset from the start of a group
MIN_TABLE_ENTRIES = 3


def find_table(image: bytes) -> tuple[int, list[int]]:
    """Return (file offset of the table, group addresses) for the longest valid pointer run."""
    best: tuple[int, list[int]] | None = None
    for start in range(0, len(image) - 5):
        entries: list[int] = []
        offset = start
        while offset + 1 < len(image):
            word = image[offset] | image[offset + 1] << 8
            if word == 0:
                break
            if not ORIGIN <= word < ORIGIN + len(image) - NAME_OFFSET:
                entries = []
                break
            if entries and word <= entries[-1]:
                entries = []
                break
            entries.append(word)
            offset += 2
        else:
            entries = []  # ran off the end of the image without a terminator
        strides = {b - a for a, b in zip(entries, entries[1:])}
        if len(entries) >= MIN_TABLE_ENTRIES and len(strides) == 1:
            if best is None or len(entries) > len(best[1]):
                best = (start, entries)
    if best is None:
        raise ValueError("no exerciser test table found")
    return best


def group_name(image: bytes, address: int) -> str:
    offset = address - ORIGIN + NAME_OFFSET
    end = image.find(b"$", offset)
    if end < 0 or end - offset > 40:
        return "?"
    return image[offset:end].decode("ascii", errors="replace")


def select_groups(names: list[str], selectors: list[str]) -> list[int]:
    """Resolve numbers and name fragments to 0-based group indexes, in table order."""
    chosen: set[int] = set()
    for selector in selectors:
        if selector.isdigit():
            index = int(selector) - 1
            if not 0 <= index < len(names):
                raise ValueError(f"group number {selector} is out of range (1-{len(names)})")
            chosen.add(index)
            continue
        matches = [i for i, name in enumerate(names) if selector.lower() in name.lower()]
        if not matches:
            raise ValueError(f"no group name contains {selector!r}")
        chosen.update(matches)
    return sorted(chosen)


def build_subset(image: bytes, selectors: list[str]) -> bytes:
    """Return a copy of ``image`` whose table lists only the selected groups."""
    table_offset, addresses = find_table(image)
    names = [group_name(image, address) for address in addresses]
    picked = [addresses[i] for i in select_groups(names, selectors)]
    patched = bytearray(image)
    for slot, address in enumerate([*picked, 0]):
        patched[table_offset + 2 * slot] = address & 0xFF
        patched[table_offset + 2 * slot + 1] = address >> 8
    return bytes(patched)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("image", type=Path, help="exerciser .COM image")
    parser.add_argument("--list", action="store_true", help="list the test groups")
    parser.add_argument("--select", action="append", default=[], metavar="GROUP")
    parser.add_argument("-o", "--output", type=Path, help="where to write the subset image")
    args = parser.parse_args(argv)

    image = args.image.read_bytes()
    table_offset, addresses = find_table(image)
    names = [group_name(image, address) for address in addresses]
    if args.list or not args.select:
        print(f"test table at {ORIGIN + table_offset:04X}h, {len(names)} groups")
        for number, name in enumerate(names, 1):
            print(f"{number:3d}  {name}")
        return 0
    if args.output is None:
        parser.error("--select needs -o/--output")
    args.output.write_bytes(build_subset(image, args.select))
    chosen = [names[i] for i in select_groups(names, args.select)]
    print(f"wrote {args.output}: {', '.join(chosen)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
