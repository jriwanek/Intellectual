# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from emulator.core.serialization import dumps_state, loads_state

PROJECT_VERSION = 1


@dataclass(frozen=True)
class ProjectInfo:
    cpu_type: str
    ram_banks: int
    clock_hz: int
    program_path: str | None
    load_address: int


class ProjectFile:
    """Portable project container for emulator configuration and machine state."""

    @staticmethod
    def save(
        path: str | Path, *, info: ProjectInfo, state: dict[str, Any], program: bytes | None = None
    ) -> None:
        path = Path(path)
        manifest = {
            "format": "retro-emulator-project",
            "version": PROJECT_VERSION,
            "cpu_type": info.cpu_type,
            "ram_banks": info.ram_banks,
            "clock_hz": info.clock_hz,
            "program_path": info.program_path,
            "load_address": info.load_address,
            "has_program": program is not None,
        }
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("project.json", json.dumps(manifest, indent=2, sort_keys=True))
            archive.writestr("state.json", dumps_state(state))
            if program is not None:
                archive.writestr("program.bin", program)

    @staticmethod
    def load(path: str | Path) -> tuple[ProjectInfo, dict[str, Any], bytes | None]:
        path = Path(path)
        with zipfile.ZipFile(path, "r") as archive:
            manifest = json.loads(archive.read("project.json"))
            if manifest.get("format") != "retro-emulator-project":
                raise ValueError("not a retro-emulator project")
            if int(manifest.get("version", 0)) != PROJECT_VERSION:
                raise ValueError(f"unsupported project version: {manifest.get('version')}")
            info = ProjectInfo(
                cpu_type=str(manifest["cpu_type"]),
                ram_banks=int(manifest["ram_banks"]),
                clock_hz=int(manifest["clock_hz"]),
                program_path=manifest.get("program_path"),
                load_address=int(manifest.get("load_address", 0)),
            )
            if "state.json" in archive.namelist():
                state = loads_state(archive.read("state.json"))
            elif "state.pkl" in archive.namelist():
                # Backward compatibility with Phase 5-22 and earlier projects.
                import pickle

                state = pickle.loads(archive.read("state.pkl"))
            else:
                raise ValueError("project is missing state data")
            program = archive.read("program.bin") if "program.bin" in archive.namelist() else None
        return info, state, program


class RecentProjects:
    """Small Qt-independent recent-project list with deterministic ordering."""

    def __init__(self, limit: int = 10) -> None:
        self.limit = max(1, int(limit))
        self.paths: list[str] = []

    def add(self, path: str | Path) -> None:
        value = str(Path(path).expanduser().resolve())
        self.paths = [item for item in self.paths if item != value]
        self.paths.insert(0, value)
        del self.paths[self.limit :]

    def remove(self, path: str | Path) -> None:
        value = str(Path(path).expanduser().resolve())
        self.paths = [item for item in self.paths if item != value]

    def to_list(self) -> list[str]:
        return list(self.paths)

    def from_list(self, paths: list[str]) -> None:
        self.paths.clear()
        for path in paths:
            self.add(path)
