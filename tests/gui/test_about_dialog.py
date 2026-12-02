# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QMessageBox

from emulator.about import get_version
from emulator.gui.main_window import MainWindow


def _help_menu(window):
    menus = [action.menu() for action in window.menuBar().actions() if action.menu() is not None]
    (menu,) = [m for m in menus if m.title().replace("&", "") == "Help"]
    return menu


def test_help_menu_offers_about_actions():
    _app = QApplication.instance() or QApplication([])  # keep the application alive
    window = MainWindow()
    texts = [action.text().replace("&", "") for action in _help_menu(window).actions()]
    assert texts == ["About Intellectual", "About Qt"]
    window.close()


def test_about_dialog_reports_version_license_and_supported_cpus(monkeypatch):
    _app = QApplication.instance() or QApplication([])  # keep the application alive
    window = MainWindow()
    shown = {}

    def fake_about(parent, title, text):
        shown.update(parent=parent, title=title, text=text)

    monkeypatch.setattr(QMessageBox, "about", staticmethod(fake_about))
    window.show_about()
    assert shown["parent"] is window
    assert shown["title"] == "About Intellectual"
    assert f"Intellectual {get_version()}" in shown["text"]
    assert "GPL-2.0-or-later" in shown["text"]
    for cpu in ("Intel 4004", "Intel 4040", "Intel 8008"):
        assert cpu in shown["text"]
    assert "PyQt" in shown["text"]
    window.close()
