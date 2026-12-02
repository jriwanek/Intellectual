# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Z80TimingEvent:
    """Nominal Z80 machine-cycle trace entry."""

    cycle: int
    kind: str
    tstates: int
    address: int | None = None
    data: int | None = None
    signals: tuple[str, ...] = ()
    refresh_address: int | None = None
    wait_states: int = 0
    intrinsic_tstates: int = 0


@dataclass(frozen=True)
class Z80TState:
    """One T-state within a traced Z80 machine cycle.

    ``signals`` are the externally asserted active-low Z80 control lines at
    the modeled phase boundary.  ``wait`` marks an inserted WAIT state.
    ``high_impedance`` identifies a BUSACK interval where the CPU releases
    its address/data/control buses.
    """

    cycle: int
    tstate: int
    signals: tuple[str, ...] = ()
    wait: bool = False
    address: int | None = None
    data: int | None = None
    high_impedance: bool = False
    internal: bool = False


# Declarative fixed base-opcode M-cycle profiles. Runtime-dependent control
# flow and ED block-repeat outcomes are selected separately by the planner.
def _build_z80_fixed_base_timing_profiles() -> dict[
    tuple[int | None, int], tuple[tuple[str, int], ...]
]:
    profiles: dict[tuple[int | None, int], tuple[tuple[str, int], ...]] = {}
    groups = (
        (
            (
                0x00, 0x07, 0x08, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F,
                0x76, 0xAF, 0xD9, 0xE9, 0xEB, 0xF3, 0xFB,
            ),
            (("opcode_fetch", 4),),
        ),
        ((0x09, 0x19, 0x29, 0x39), (("opcode_fetch", 4), ("internal", 4), ("internal", 3))),
        ((0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B), (("opcode_fetch", 6),)),
        ((0xC5, 0xD5, 0xE5, 0xF5), (("opcode_fetch", 5), ("memory_write", 3), ("memory_write", 3))),
        ((0xC1, 0xD1, 0xE1, 0xF1), (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3))),
        (
            (0xCD,),
            (
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 4),
                ("memory_write", 3),
                ("memory_write", 3),
            ),
        ),
        ((0xC9,), (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3))),
        (
            (0xE3,),
            (
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 4),
                ("memory_write", 3),
                ("memory_write", 5),
            ),
        ),
        (
            (0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF),
            (("opcode_fetch", 5), ("memory_write", 3), ("memory_write", 3)),
        ),
        ((0x01, 0x11, 0x21, 0x31), (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3))),
        ((0x02, 0x12), (("opcode_fetch", 4), ("memory_write", 3))),
        ((0x0A, 0x1A), (("opcode_fetch", 4), ("memory_read", 3))),
        (
            (0x22,),
            (
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 3),
                ("memory_write", 3),
                ("memory_write", 3),
            ),
        ),
        (
            (0x2A,),
            (
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_read", 3),
                ("memory_read", 3),
                ("memory_read", 3),
            ),
        ),
        (
            (0x32,),
            (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3), ("memory_write", 3)),
        ),
        (
            (0x3A,),
            (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3), ("memory_read", 3)),
        ),
        ((0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x3E), (("opcode_fetch", 4), ("memory_read", 3))),
        ((0x36,), (("opcode_fetch", 4), ("memory_read", 3), ("memory_write", 3))),
        (
            (0xC3, 0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA),
            (("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3)),
        ),
        ((0xDB,), (("opcode_fetch", 4), ("memory_read", 3), ("io_read", 4))),
        ((0xD3,), (("opcode_fetch", 4), ("memory_read", 3), ("io_write", 4))),
        (
            (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE),
            (("opcode_fetch", 4), ("memory_read", 3)),
        ),
        ((0xF9,), (("opcode_fetch", 6),)),
    )
    for opcodes, profile in groups:
        for opcode in opcodes:
            profiles[(None, opcode)] = profile

    for opcode in range(0x40, 0x80):
        if opcode == 0x76:
            continue
        destination, source = (opcode >> 3) & 7, opcode & 7
        if destination == 6:
            profile = (("opcode_fetch", 4), ("memory_write", 3))
        elif source == 6:
            profile = (("opcode_fetch", 4), ("memory_read", 3))
        else:
            profile = (("opcode_fetch", 4),)
        profiles[(None, opcode)] = profile

    for opcode in range(0x80, 0xC0):
        profile = (
            (("opcode_fetch", 4), ("memory_read", 3))
            if (opcode & 7) == 6
            else (("opcode_fetch", 4),)
        )
        profiles[(None, opcode)] = profile

    for opcode in (
        0x04, 0x05, 0x0C, 0x0D, 0x14, 0x15, 0x1C, 0x1D, 0x24, 0x25, 0x2C, 0x2D, 0x3C, 0x3D
    ):
        profiles[(None, opcode)] = (("opcode_fetch", 4),)
    profiles[(None, 0x34)] = (
        ("opcode_fetch", 4), ("memory_read", 3), ("internal", 1), ("memory_write", 3)
    )
    profiles[(None, 0x35)] = profiles[(None, 0x34)]
    return profiles


_Z80_FIXED_BASE_TIMING_PROFILES = _build_z80_fixed_base_timing_profiles()


def _build_z80_prefixed_timing_profiles() -> dict[
    tuple[int, int], tuple[tuple[str, int], ...]
]:
    """Build fixed DD/FD, CB and ED M-cycle profiles.

    Runtime-dependent branch and block-repeat decisions deliberately remain
    outside these tables.  The prefix byte is part of the key, so DD and FD
    share timing where appropriate without conflating their decode semantics.
    """
    profiles: dict[tuple[int, int], tuple[tuple[str, int], ...]] = {}

    # DD/FD forms which have a fixed timing profile.  An otherwise ignored
    # index prefix still contributes its own 4T M1 fetch before the base form.
    for prefix in (0xDD, 0xFD):
        for opcode in range(256):
            base = _Z80_FIXED_BASE_TIMING_PROFILES.get((None, opcode))
            if base is not None:
                profiles[(prefix, opcode)] = (("opcode_fetch", 4),) + base

        # Index-register operations have M-cycle lengths distinct from the
        # corresponding unprefixed HL/register-pair operations.
        for opcode in (0x09, 0x19, 0x29, 0x39):
            profiles[(prefix, opcode)] = (
                ("opcode_fetch", 4), ("opcode_fetch", 4), ("internal", 4), ("internal", 3)
            )
        for opcode in (0x23, 0x2B):
            profiles[(prefix, opcode)] = (
                ("opcode_fetch", 4), ("opcode_fetch", 4), ("internal", 2)
            )
        profiles[(prefix, 0xE3)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
            ("memory_read", 4), ("memory_write", 3), ("memory_write", 5),
        )
        profiles[(prefix, 0xE5)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 5),
            ("memory_write", 3), ("memory_write", 3),
        )
        profiles[(prefix, 0xE1)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4),
            ("memory_read", 3), ("memory_read", 3),
        )
        profiles[(prefix, 0xE9)] = (("opcode_fetch", 4), ("opcode_fetch", 4))
        profiles[(prefix, 0xF9)] = (("opcode_fetch", 4), ("opcode_fetch", 6))
        profiles[(prefix, 0x36)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
            ("memory_read", 5), ("memory_write", 3),
        )
        for opcode in (0x34, 0x35):
            profiles[(prefix, opcode)] = (
                ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
                ("internal", 5), ("memory_read", 4), ("memory_write", 3),
            )
        for opcode in range(0x40, 0x80):
            if opcode == 0x76:
                continue
            destination, source = (opcode >> 3) & 7, opcode & 7
            if source == 6:
                profiles[(prefix, opcode)] = (
                    ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
                    ("internal", 5), ("memory_read", 3),
                )
            elif destination == 6:
                profiles[(prefix, opcode)] = (
                    ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
                    ("internal", 5), ("memory_write", 3),
                )
        for opcode in range(0x80, 0xC0):
            if (opcode & 7) == 6:
                profiles[(prefix, opcode)] = (
                    ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
                    ("internal", 5), ("memory_read", 3),
                )

    # CB register and (HL) forms. DDCB/FDCB is separately keyed by DD/FD.
    for opcode in range(256):
        if (opcode & 7) == 6:
            profile = [("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3)]
            if (opcode >> 6) == 1:
                profile.append(("internal", 1))
            else:
                profile.extend((("memory_write", 3), ("internal", 1)))
        else:
            profile = [("opcode_fetch", 4), ("opcode_fetch", 4)]
        profiles[(0xCB, opcode)] = tuple(profile)

    # ED's undefined encodings are two 4T M1 fetches (NONI+NOP).  Override
    # defined families; block operations remain runtime-dependent below.
    for opcode in range(256):
        profiles[(0xED, opcode)] = (("opcode_fetch", 4), ("opcode_fetch", 4))

    for opcode in range(0x40, 0x80):
        if opcode in (0x70, 0x78) or (opcode & 0xC7) == 0x40:
            profiles[(0xED, opcode)] = (
                ("opcode_fetch", 4), ("opcode_fetch", 4), ("io_read", 4)
            )
        elif (opcode & 0xC7) == 0x41:
            profiles[(0xED, opcode)] = (
                ("opcode_fetch", 4), ("opcode_fetch", 4), ("io_write", 4)
            )

    for opcode in (0x42, 0x52, 0x62, 0x72, 0x4A, 0x5A, 0x6A, 0x7A):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("internal", 4), ("internal", 3)
        )
    for opcode in (0x44, 0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C):
        profiles[(0xED, opcode)] = (("opcode_fetch", 4), ("opcode_fetch", 4))
    for opcode in (0x45, 0x4D, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4),
            ("memory_read", 3), ("memory_read", 3),
        )
    for opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x76, 0x7E):
        profiles[(0xED, opcode)] = (("opcode_fetch", 4), ("opcode_fetch", 4))
    for opcode in (0x47, 0x4F, 0x57, 0x5F):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("internal", 1)
        )
    for opcode in (0x67, 0x6F):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
            ("internal", 4), ("memory_write", 3),
        )
    for opcode in (0x4B, 0x5B, 0x6B, 0x7B):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
            ("memory_read", 3), ("memory_read", 3), ("memory_read", 3),
        )
    for opcode in (0x43, 0x53, 0x63, 0x73):
        profiles[(0xED, opcode)] = (
            ("opcode_fetch", 4), ("opcode_fetch", 4), ("memory_read", 3),
            ("memory_read", 3), ("memory_write", 3), ("memory_write", 3),
        )

    # LDI/R, CPI/R and IN/OUTI/R require an explicit repeat decision and are
    # intentionally omitted from the fixed ED table.
    for opcode in (0xA0, 0xA1, 0xA2, 0xA3, 0xA8, 0xA9, 0xAA, 0xAB,
                   0xB0, 0xB1, 0xB2, 0xB3, 0xB8, 0xB9, 0xBA, 0xBB):
        profiles.pop((0xED, opcode), None)
    return profiles


_Z80_PREFIXED_TIMING_PROFILES = _build_z80_prefixed_timing_profiles()


def _build_z80_indexed_cb_timing_profiles() -> dict[
    tuple[int, int], tuple[tuple[str, int], ...]
]:
    """Build fixed DDCB/FDCB profiles, keyed by index prefix and final opcode."""
    profiles: dict[tuple[int, int], tuple[tuple[str, int], ...]] = {}
    for prefix in (0xDD, 0xFD):
        for opcode in range(256):
            profile = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("memory_read", 3),  # displacement
                ("memory_read", 3),  # final CB opcode
                ("internal", 2),
                ("memory_read", 3),  # indexed operand
                ("internal", 1),
            ]
            if opcode >> 6 != 1:
                profile.append(("memory_write", 3))
            profiles[(prefix, opcode)] = tuple(profile)
    return profiles


_Z80_INDEXED_CB_TIMING_PROFILES = _build_z80_indexed_cb_timing_profiles()
