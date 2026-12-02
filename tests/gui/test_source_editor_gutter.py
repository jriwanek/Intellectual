# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from emulator.gui.main_window import SourceEditor

_APP: QApplication | None = None


def _shown_editor(text=""):
    global _APP
    _APP = QApplication.instance() or QApplication([])  # keep the application alive
    editor = SourceEditor()
    editor.resize(400, 300)
    editor.setPlainText(text)
    editor.show()
    QApplication.processEvents()
    return editor


def test_the_gutter_sits_in_the_margin_and_does_not_cover_the_text_area():
    editor = _shown_editor("NOP\n" * 120)
    gutter, viewport = editor._gutter.geometry(), editor.viewport().geometry()
    assert gutter.width() == editor.line_number_area_width() > 0
    assert gutter.right() < viewport.left()
    assert viewport.left() >= gutter.width()
    editor.close()


def test_the_gutter_widens_with_the_number_of_digits():
    editor = _shown_editor("NOP\n" * 5)
    narrow = editor._gutter.width()
    editor.setPlainText("NOP\n" * 2000)
    QApplication.processEvents()
    assert editor._gutter.width() > narrow
    assert editor.viewport().geometry().left() >= editor._gutter.width()
    editor.close()


def test_clicking_a_line_number_reports_that_line():
    editor = _shown_editor("NOP\nNOP\nNOP\n")
    clicked = []
    editor.gutterClicked.connect(clicked.append)
    rect = editor.blockBoundingGeometry(editor.document().findBlockByNumber(1))
    y = int(rect.translated(editor.contentOffset()).center().y())
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(3, y),
        QPointF(3, y),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    editor._gutter.mousePressEvent(event)
    assert clicked == [2]
    editor.close()


def test_clicking_the_text_area_does_not_toggle_a_breakpoint():
    editor = _shown_editor("NOP\nNOP\n")
    clicked = []
    editor.gutterClicked.connect(clicked.append)
    QApplication.processEvents()
    editor.setFocus()
    point = QPoint(editor.viewport().width() // 2, 5)
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(point),
        QPointF(point),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    editor.mousePressEvent(event)
    assert clicked == []
    editor.close()
