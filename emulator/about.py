# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Application identity and the text shown by Help -> About.

This module has no Qt dependency so the content can be tested and reused
(for example by command-line tools).
"""

from __future__ import annotations

import html
import tomllib
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path

PROJECT_NAME = "Intellectual"
DISTRIBUTION_NAME = "intellectual"
TAGLINE = "An emulator and laboratory for the early Intel microprocessor ecosystem."
COPYRIGHT = "Copyright (C) 2026 Jasmine Iwanek"
LICENSE_ID = "GPL-2.0-or-later"
LICENSE_NOTICE = (
    "Intellectual is free software; you can redistribute it and/or modify it under the "
    "terms of the GNU General Public License as published by the Free Software "
    "Foundation; either version 2 of the License, or (at your option) any later version."
)
WARRANTY_NOTICE = (
    "Intellectual is distributed in the hope that it will be useful, but WITHOUT ANY "
    "WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A "
    "PARTICULAR PURPOSE. See the GNU General Public License for more details."
)
TRADEMARK_NOTICE = (
    "Intel, MCS and the names of other products and companies are trademarks of their "
    "respective owners and are used only to identify the historical hardware being "
    "emulated. This project is not affiliated with or endorsed by any of them."
)

_PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _version_from_pyproject(path: Path) -> str | None:
    try:
        project = tomllib.loads(path.read_text(encoding="utf-8")).get("project", {})
    except (OSError, ValueError):
        return None
    if project.get("name") != DISTRIBUTION_NAME:
        return None
    version = project.get("version")
    return str(version) if version else None


def get_version(pyproject: Path = _PYPROJECT) -> str:
    """Return the project version.

    A source checkout reports the version in its ``pyproject.toml``, which is
    always current. An installed copy reports its package metadata. If neither
    is available the result is ``"unknown"``.
    """
    version = _version_from_pyproject(pyproject)
    if version is not None:
        return version
    try:
        return metadata.version(DISTRIBUTION_NAME)
    except metadata.PackageNotFoundError:
        return "unknown"


def about_paragraphs(
    cpus: Iterable[str] = (), runtime: Iterable[str] = (), version: str | None = None
) -> list[str]:
    """Return the About text as a list of paragraphs.

    *cpus* names the processors the front end can create, and *runtime* lines
    describe the host environment (Python and Qt versions, for example).
    """
    paragraphs = [f"{PROJECT_NAME} {version or get_version()}", TAGLINE]
    cpu_list = list(cpus)
    if cpu_list:
        paragraphs.append("This workbench supports: " + ", ".join(cpu_list) + ".")
    paragraphs.append(COPYRIGHT)
    paragraphs.append(f"License: {LICENSE_ID}")
    paragraphs.extend([LICENSE_NOTICE, WARRANTY_NOTICE, TRADEMARK_NOTICE])
    paragraphs.extend(runtime)
    return paragraphs


def about_text(
    cpus: Iterable[str] = (), runtime: Iterable[str] = (), version: str | None = None
) -> str:
    """Return the About text as plain text."""
    return "\n\n".join(about_paragraphs(cpus, runtime, version))


def about_html(
    cpus: Iterable[str] = (), runtime: Iterable[str] = (), version: str | None = None
) -> str:
    """Return the About text as the HTML subset understood by Qt."""
    title, *rest = about_paragraphs(cpus, runtime, version)
    body = "".join(f"<p>{html.escape(paragraph)}</p>" for paragraph in rest)
    return f"<h3>{html.escape(title)}</h3>{body}"
