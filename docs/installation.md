# Installation

## Supported runtime

- Python 3.12+
- The emulation core has no mandatory third-party runtime dependency.
- PyQt6 is required only for the desktop GUI.
- pytest, ruff and pyright are development tools; pytest-qt is needed only
  for the GUI tests.

## Editable install

```text
python -m pip install -e .            # core only
python -m pip install -e ".[gui]"     # adds PyQt6 for the desktop GUI
python -m pip install -e ".[dev]"     # adds pytest, ruff and pyright
python -m pip install -e ".[all]"     # everything, including the GUI tests
```

The `test-gui` extra (PyQt6 plus pytest-qt) is available on its own if you
only want to run the GUI tests.

## Windows

Use a python.org (or Microsoft Store) Python 3.12 or newer:

```text
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev,gui]"
```

MSYS2 and MinGW Pythons are not a good fit for the pip extras. PyQt6 and ruff
publish no wheels for their platform (`mingw_x86_64_ucrt_gnu`), so pip tries to
build them from source, which needs Rust or a full Qt toolchain and typically
fails or stalls. Use the MSYS2 packages instead (see `pacman -Ss pyqt6`,
`pacman -Ss ruff` and `pacman -Ss pytest`), or use a python.org Python. A
virtual environment created by an MSYS2 Python has a `bin/` directory rather
than `Scripts\`.

## Validation

```text
python -m pytest
```

This runs the whole suite, including the 4004 conformance tests; there is no
separate long-running suite. Some tests are skipped unless their optional
resources are present:

- GUI tests require PyQt6 and pytest-qt. On a machine without a display, run
  them with `QT_QPA_PLATFORM=offscreen`.
- The historical 8080 and 8085 software tests look in `cpu_tests/` by default
  (sourced from <https://altairclone.com/downloads/cpu_tests/>), or in
  `INTELLECTUAL_8080_TEST_DIR` / `INTELLECTUAL_8085_TEST_DIR` if set.

Static checks:

```text
ruff check emulator tests
pyright
```

## Packaging

The project uses setuptools through `pyproject.toml` and needs setuptools 77 or
newer to build, because the license is declared as an SPDX expression. No
platform-specific native extension is required by the emulator core.

To create a clean release archive (this also writes the version into
`pyproject.toml` of the source tree), put the archive outside the source
directory:

```text
python scripts/package_release.py . ../intellectual_v<version>.zip --version <version>
```

## License

Intellectual is licensed under the GNU General Public License, version 2 or
(at your option) any later version. See `LICENSE.md`.
