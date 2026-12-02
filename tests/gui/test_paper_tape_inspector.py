# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication

from emulator.gui.main_window import MainWindow


def test_paper_tape_inspector_renders_hex_and_ascii():
    _app = QApplication.instance() or QApplication([])  # keep the application alive
    window = MainWindow()
    window.controller.paper_tape.load_reader(b"HELLO\x00\x7f")
    window._refresh_tape_inspector()
    assert window.tape_inspector.rowCount() == 1
    assert window.tape_inspector.item(0, 0).text() == "0000"
    assert window.tape_inspector.item(0, 1).text().startswith("48 45 4C 4C 4F 00 7F")
    assert window.tape_inspector.item(0, 2).text() == "HELLO.."
    window.close()
