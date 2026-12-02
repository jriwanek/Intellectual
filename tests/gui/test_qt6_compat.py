# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest


def test_source_editor_uses_pyqt6_compatible_extra_selection_api():
    pytest.importorskip("PyQt6")
    from PyQt6.QtGui import QTextCharFormat, QTextFormat
    from PyQt6.QtWidgets import QApplication, QTextEdit

    from emulator.gui.main_window import SourceEditor

    app = QApplication.instance() or QApplication([])
    editor = SourceEditor()
    editor.setPlainText("NOP\n")
    editor._highlight_current_line()
    selections = editor.extraSelections()
    assert selections
    assert isinstance(selections[0], QTextEdit.ExtraSelection)
    assert selections[0].format.property(QTextFormat.Property.FullWidthSelection)
    assert isinstance(selections[0].format, QTextCharFormat)
    editor.deleteLater()
    app.processEvents()
