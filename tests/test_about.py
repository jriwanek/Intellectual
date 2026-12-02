# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import tomllib
from pathlib import Path

import pytest

from emulator import about


def _declared_version() -> str:
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    return tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]


def test_version_matches_pyproject_in_a_source_checkout():
    assert about.get_version() == _declared_version()


def test_version_reads_the_given_pyproject(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[project]\nname = "intellectual"\nversion = "9.8.7"\n', encoding="utf-8")
    assert about.get_version(path) == "9.8.7"


@pytest.mark.parametrize(
    "content",
    [
        None,  # no file
        "not [valid toml",
        '[project]\nname = "someone-else"\nversion = "1.0"\n',
        '[project]\nname = "intellectual"\n',
    ],
)
def test_version_falls_back_to_package_metadata(tmp_path, monkeypatch, content):
    path = tmp_path / "pyproject.toml"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(about.metadata, "version", lambda name: "4.5.6")
    assert about.get_version(path) == "4.5.6"


def test_version_is_unknown_without_pyproject_or_metadata(tmp_path, monkeypatch):
    def missing(name):
        raise about.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(about.metadata, "version", missing)
    assert about.get_version(tmp_path / "pyproject.toml") == "unknown"


def test_about_text_identifies_the_project_license_and_hardware():
    text = about.about_text(
        cpus=["Intel 4004", "Intel 8008"], runtime=["Python 3.12"], version="1.2.3"
    )
    assert text.startswith("Intellectual 1.2.3")
    assert "Copyright (C) 2026 Jasmine Iwanek" in text
    assert "License: GPL-2.0-or-later" in text
    assert "either version 2 of the License" in text
    assert "WITHOUT ANY WARRANTY" in text
    assert "not affiliated with or endorsed by" in text
    assert "This workbench supports: Intel 4004, Intel 8008." in text
    assert text.endswith("Python 3.12")


def test_about_text_omits_the_hardware_line_when_none_is_given():
    assert "supports" not in about.about_text(version="1.0")


def test_about_text_uses_the_declared_version_by_default():
    assert about.about_text().startswith(f"Intellectual {_declared_version()}")


def test_about_html_escapes_untrusted_text():
    html_text = about.about_html(runtime=["<b>Qt & friends</b>"], version="1.0")
    assert html_text.startswith("<h3>Intellectual 1.0</h3>")
    assert "<p>&lt;b&gt;Qt &amp; friends&lt;/b&gt;</p>" in html_text
    assert "<b>" not in html_text
