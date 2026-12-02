# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import platform
import zipfile
from pathlib import Path
from typing import Any, cast

try:
    from PyQt6.QtCore import (
        PYQT_VERSION_STR,
        QT_VERSION_STR,
        QRect,
        QSettings,
        Qt,
        QTimer,
        pyqtSignal,
    )
    from PyQt6.QtGui import (
        QAction,
        QColor,
        QFont,
        QPainter,
        QSyntaxHighlighter,
        QTextCharFormat,
        QTextFormat,
    )
    from PyQt6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QDialogButtonBox,
        QFileDialog,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QSpinBox,
        QSplitter,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - optional GUI dependency.
    raise ImportError("The GUI requires PyQt6; install the GUI dependencies first") from exc

from emulator.about import PROJECT_NAME, about_html
from emulator.devices.serial import TELETYPE_PROFILES, get_teletype_profile

from .controller import EmulatorController
from .session import RecentProjects


class AssemblyHighlighter(QSyntaxHighlighter):
    """Lightweight syntax highlighting shared by all three assembler dialects."""

    def __init__(self, document) -> None:
        super().__init__(document)
        self.comment = QTextCharFormat()
        self.comment.setForeground(QColor("#6a737d"))
        self.directive = QTextCharFormat()
        self.directive.setFontWeight(QFont.Weight.Bold)
        self.label = QTextCharFormat()
        self.label.setFontWeight(QFont.Weight.Bold)
        self.number = QTextCharFormat()

    def highlightBlock(self, text: str) -> None:
        comment_at = text.find(";")
        code = text if comment_at < 0 else text[:comment_at]
        if comment_at >= 0:
            self.setFormat(comment_at, len(text) - comment_at, self.comment)
        stripped = code.lstrip()
        offset = len(code) - len(stripped)
        if stripped.upper().startswith(("ORG ", ".ORG ", "DB ", ".DB ")):
            self.setFormat(offset, len(stripped), self.directive)
        if ":" in code:
            label = code.split(":", 1)[0].strip()
            start = code.find(label)
            if label:
                self.setFormat(start, len(label), self.label)
        import re

        for match in re.finditer(r"(?:0X[0-9A-F]+|[0-9A-F]+H|\$[0-9A-F]+|\b\d+\b)", code, re.I):
            self.setFormat(match.start(), match.end() - match.start(), self.number)


class _Gutter(QWidget):
    """The line-number column of :class:`SourceEditor`.

    It is a child of the editor that sits in the margin the editor reserves to the
    left of its text area, so it never covers the text.
    """

    def __init__(self, editor: SourceEditor) -> None:
        super().__init__(cast(Any, editor))
        self._editor = editor

    def paintEvent(self, event) -> None:
        self._editor.paint_gutter(event)

    def mousePressEvent(self, event) -> None:
        self._editor.gutter_mouse_press(event)


class SourceEditor(QPlainTextEdit):
    """Assembly editor with line numbers and debugger gutter markers."""

    gutterClicked: Any = pyqtSignal(int)  # type: ignore[call-arg]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._gutter = _Gutter(self)
        self._gutter_width = 0
        self.breakpoint_lines: set[int] = set()
        self.current_line: int | None = None
        self.error_line: int | None = None
        self.error_message = ""
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self._update_gutter_width(0)
        self._highlight_current_line()

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self, _count: int) -> None:
        width = self.line_number_area_width()
        self._gutter_width = width
        self.setViewportMargins(width, 0, 0, 0)
        self._position_gutter()

    def _position_gutter(self) -> None:
        area = self.contentsRect()
        self._gutter.setGeometry(area.left(), area.top(), self._gutter_width, area.height())

    def _update_gutter(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter_width, rect.height())
        viewport = self.viewport()
        if viewport is not None and rect.contains(viewport.rect()):
            self._update_gutter_width(self.blockCount())

    def _highlight_current_line(self) -> None:
        self.current_line = self.textCursor().blockNumber() + 1
        extra = QTextCharFormat()
        extra.setBackground(self.palette().alternateBase())
        extra.setProperty(QTextFormat.Property.FullWidthSelection, True)
        self.setExtraSelections([self._selection_for_line(self.current_line, extra)])
        self._gutter.update()

    def _selection_for_line(self, line: int, fmt: QTextCharFormat):
        selection = QTextEdit.ExtraSelection()
        doc = self.document()
        assert doc is not None
        block = doc.findBlockByLineNumber(line - 1)
        cursor = self.textCursor()
        cursor.setPosition(block.position())
        selection.cursor = cursor
        selection.format = fmt
        return selection

    def set_debug_markers(
        self,
        breakpoint_lines: set[int],
        current_line: int | None,
        error_line: int | None = None,
        error_message: str = "",
    ) -> None:
        self.breakpoint_lines = set(breakpoint_lines)
        self.current_line = current_line
        self.error_line = error_line
        self.error_message = error_message
        self._gutter.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_gutter_width(self.blockCount())

    def paint_gutter(self, event) -> None:
        """Draw line numbers, the current line, breakpoints and the error marker."""
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), self.palette().window())
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        digits = max(2, len(str(max(1, self.blockCount()))))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                line = block_number + 1
                if line == self.current_line:
                    painter.fillRect(
                        0, top, self._gutter_width, bottom - top, self.palette().highlight()
                    )
                number_color = (
                    self.palette().highlightedText()
                    if line == self.current_line
                    else self.palette().text()
                )
                painter.setPen(number_color.color())
                painter.drawText(
                    4,
                    top,
                    self._gutter_width - 8,
                    self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    f"{line:>{digits}}",
                )
                if line in self.breakpoint_lines:
                    painter.setBrush(self.palette().highlightedText())
                    painter.setPen(Qt.PenStyle.NoPen)
                    radius = max(3, min(5, (bottom - top) // 3))
                    painter.drawEllipse(
                        2, top + (bottom - top - 2 * radius) // 2, 2 * radius, 2 * radius
                    )
                if line == self.error_line:
                    painter.setPen(self.palette().text().color())
                    painter.drawText(
                        0,
                        top,
                        self._gutter_width - 3,
                        self.fontMetrics().height(),
                        Qt.AlignmentFlag.AlignLeft,
                        "!",
                    )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def gutter_mouse_press(self, event) -> None:
        """Report a left click on a line number as ``gutterClicked(line)``."""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        block = self.firstVisibleBlock()
        while block.isValid():
            top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
            bottom = top + int(self.blockBoundingRect(block).height())
            if top <= event.position().y() <= bottom:
                self.gutterClicked.emit(block.blockNumber() + 1)
                return
            if top > event.position().y():
                break
            block = block.next()


class MainWindow(QMainWindow):
    """Shared Intel 4004/4040/8008 development workbench frontend."""

    def __init__(self, controller: EmulatorController | None = None) -> None:
        super().__init__()
        self.controller = controller or EmulatorController()
        self.setWindowTitle("Intellectual — CPU Workbench")
        self.resize(1250, 800)
        self._updating_memory = False
        self._updating_registers = False
        self.settings = QSettings("Intellectual", "CPUWorkbench")
        self.recent_projects = RecentProjects(10)
        self.current_project: Path | None = None
        self._load_recent_projects()
        self._build_ui()
        self._restore_window_state()
        self._connect_signals()
        self.timer = QTimer(self)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self._run_batch)
        self.refresh()

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()
        assert menu_bar is not None
        file_menu = menu_bar.addMenu("&File")
        assert file_menu is not None
        self._action(file_menu, "&New Project", "Ctrl+N", self.new_project)
        self._action(file_menu, "&Open Project…", "Ctrl+O", self.open_project)
        self._action(file_menu, "&Save Project", "Ctrl+S", self.save_project)
        self._action(file_menu, "Save Project &As…", "Ctrl+Shift+S", self.save_project_as)
        recent_menu = file_menu.addMenu("Recent Projects")
        assert recent_menu is not None
        self.recent_menu = recent_menu
        self._refresh_recent_menu()
        file_menu.addSeparator()
        self._action(file_menu, "&Load Binary…", "Ctrl+Alt+O", self.load_binary)
        self._action(file_menu, "Save Binary…", "Ctrl+Alt+B", self.save_binary)
        self._action(file_menu, "Configure Machine…", "Ctrl+Shift+N", self.configure_machine)
        self._action(file_menu, "Save State…", "Ctrl+Alt+S", self.save_state)
        self._action(file_menu, "Load State…", "Ctrl+Shift+O", self.load_state)
        self._action(file_menu, "E&xit", "Ctrl+Q", self.close)
        run_menu = menu_bar.addMenu("&Run")
        self._action(run_menu, "Run / Pause", "F5", self.run)
        self._action(run_menu, "Continue", "F6", self.continue_execution)
        self._action(run_menu, "Step Instruction", "F7", self.step)
        self._action(run_menu, "Step Over", "F10", self.step_over)
        self._action(run_menu, "Step Out", "Shift+F10", self.step_out)
        self._action(run_menu, "Run to Cursor", "Ctrl+F10", self.run_to_cursor)
        self._action(run_menu, "T-State Trace", "F8", self.trace_tstates)
        self._action(run_menu, "Reset", "Ctrl+R", self.reset)
        self._action(run_menu, "Reload Program…", "Ctrl+L", self.load_binary)
        view_menu = menu_bar.addMenu("&View")
        self._action(view_menu, "Source", "Ctrl+0", lambda: self.tabs.setCurrentIndex(0))
        self._action(view_menu, "CPU", "Ctrl+1", lambda: self.tabs.setCurrentIndex(1))
        self._action(view_menu, "Memory", "Ctrl+2", lambda: self.tabs.setCurrentIndex(2))
        self._action(view_menu, "Debugger", "Ctrl+3", lambda: self.tabs.setCurrentIndex(3))
        self._action(view_menu, "Bus Trace", "Ctrl+4", lambda: self.tabs.setCurrentIndex(4))
        self._action(view_menu, "Hardware", "Ctrl+5", lambda: self.tabs.setCurrentIndex(5))
        self._action(view_menu, "Serial Console", "Ctrl+6", lambda: self.tabs.setCurrentIndex(6))
        self._action(view_menu, "Cassette", "Ctrl+7", lambda: self.tabs.setCurrentIndex(7))
        self._action(
            view_menu, "Go to Address / Symbol / Source Line…", "Ctrl+G", self.goto_location
        )
        help_menu = menu_bar.addMenu("&Help")
        about = self._action(help_menu, f"&About {PROJECT_NAME}", "", self.show_about)
        about.setMenuRole(QAction.MenuRole.AboutRole)
        about_qt = self._action(help_menu, "About &Qt", "", self.show_about_qt)
        about_qt.setMenuRole(QAction.MenuRole.AboutQtRole)

    def _action(self, menu, text, shortcut, slot) -> QAction:
        action = menu.addAction(text)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        return action

    def about_markup(self) -> str:
        """Return the HTML shown by Help -> About."""
        runtime = [
            f"Python {platform.python_version()}",
            f"Qt {QT_VERSION_STR} (PyQt {PYQT_VERSION_STR})",
        ]
        return about_html(cpus=self.controller.CPU_TYPES, runtime=runtime)

    def show_about(self) -> None:
        QMessageBox.about(self, f"About {PROJECT_NAME}", self.about_markup())

    def show_about_qt(self) -> None:
        QMessageBox.aboutQt(self, "About Qt")

    def _restore_window_state(self) -> None:
        geometry = self.settings.value("geometry")
        state = self.settings.value("windowState")
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)

    def closeEvent(self, event) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        self._save_recent_projects()
        self.settings.sync()
        event.accept()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("CPU:"))
        self.cpu_selector = QComboBox()
        self.cpu_selector.addItems(self.controller.CPU_TYPES)
        self.cpu_selector.setCurrentText(self.controller.cpu_type)
        controls.addWidget(self.cpu_selector)
        self.run_button = QPushButton("Run")
        self.step_button = QPushButton("Step")
        self.step_over_button = QPushButton("Step Over")
        self.step_out_button = QPushButton("Step Out")
        self.run_cursor_button = QPushButton("Run to Cursor")
        self.tstate_button = QPushButton("T-State Trace")
        self.reset_button = QPushButton("Reset")
        self.load_button = QPushButton("Load Binary…")
        self.save_button = QPushButton("Save Binary…")
        self.save_state_button = QPushButton("Save State…")
        self.load_state_button = QPushButton("Load State…")
        self.count = QSpinBox()
        self.count.setRange(1, 1000000)
        self.count.setValue(1)
        controls.addWidget(self.run_button)
        controls.addWidget(self.step_button)
        controls.addWidget(self.step_over_button)
        controls.addWidget(self.step_out_button)
        controls.addWidget(self.run_cursor_button)
        controls.addWidget(self.tstate_button)
        controls.addWidget(self.reset_button)
        controls.addWidget(QLabel("Instructions:"))
        controls.addWidget(self.count)
        controls.addStretch()
        controls.addWidget(self.load_button)
        controls.addWidget(self.save_button)
        controls.addWidget(self.save_state_button)
        controls.addWidget(self.load_state_button)
        root.addLayout(controls)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_source_tab()
        self._build_cpu_tab()
        self._build_memory_tab()
        self._build_debug_tab()
        self._build_bus_tab()
        self._build_hardware_tab()
        self._build_serial_tab()
        self._build_cassette_tab()
        self.status = QLabel()
        root.addWidget(self.status)
        self._build_menus()

    def _build_source_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        controls = QHBoxLayout()
        assemble = QPushButton("Assemble & Load")
        self.source_breakpoint_button = QPushButton("Toggle Line Breakpoint")
        self.source_goto_button = QPushButton("Go to Current Line")
        self.source_mixed_button = QPushButton("Mixed Source / Disassembly")
        self.source_symbol_selector = QComboBox()
        self.source_symbol_selector.setMinimumWidth(180)
        self.source_symbol_selector.setPlaceholderText("Go to symbol…")
        controls.addWidget(assemble)
        controls.addWidget(self.source_breakpoint_button)
        controls.addWidget(self.source_goto_button)
        controls.addWidget(self.source_mixed_button)
        controls.addWidget(self.source_symbol_selector)
        controls.addStretch()
        root.addLayout(controls)
        self.source_editor = SourceEditor()
        self.source_editor.gutterClicked.connect(self._source_gutter_clicked)
        self.source_highlighter = AssemblyHighlighter(self.source_editor.document())
        self.source_editor.setPlaceholderText(
            "Assembly source… labels use NAME: and comments use ;"
        )
        root.addWidget(self.source_editor, 1)
        self.mixed_view = QTableWidget(0, 5)
        self.mixed_view.setHorizontalHeaderLabels(
            ["Address", "Bytes", "Source", "Label", "Instruction"]
        )
        self.mixed_view.setVisible(False)
        self.mixed_view.cellDoubleClicked.connect(self._mixed_clicked)
        root.addWidget(self.mixed_view, 1)
        self.source_status = QLabel()
        root.addWidget(self.source_status)
        assemble.clicked.connect(self.assemble_source)
        self.source_breakpoint_button.clicked.connect(self.toggle_source_breakpoint)
        self.source_goto_button.clicked.connect(self.goto_source_address)
        self.source_editor.cursorPositionChanged.connect(self._source_cursor_changed)
        self.source_symbol_selector.currentIndexChanged.connect(self._goto_selected_symbol)
        self.source_mixed_button.clicked.connect(self.toggle_mixed_view)
        self.tabs.addTab(tab, "Source")

    def _build_cpu_tab(self) -> None:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        self.registers = QTableWidget(0, 3)
        self.registers.setHorizontalHeaderLabels(["Register", "Value", "Width"])
        header = self.registers.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)
        self.registers.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.registers.itemChanged.connect(self._register_changed)
        layout.addWidget(self.registers, 1)
        self.flags = QTableWidget(0, 2)
        self.flags.setHorizontalHeaderLabels(["Flag", "Value"])
        layout.addWidget(self.flags, 1)
        self.tabs.addTab(tab, "CPU")

    def _build_memory_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        nav = QHBoxLayout()
        nav.addWidget(QLabel("Address:"))
        self.memory_address = QLineEdit("0000")
        self.memory_address.setMaximumWidth(100)
        self.memory_address.returnPressed.connect(self.refresh_memory)
        self.memory_jump = QPushButton("Go")
        nav.addWidget(self.memory_address)
        nav.addWidget(self.memory_jump)
        nav.addStretch()
        root.addLayout(nav)
        self.memory = QTableWidget(16, 17)
        self.memory.setHorizontalHeaderLabels(["Address"] + [f"{i:X}" for i in range(16)])
        self.memory.itemChanged.connect(self._memory_changed)
        root.addWidget(self.memory)
        self.tabs.addTab(tab, "Memory")

    def _build_debug_tab(self) -> None:
        tab = QWidget()
        split = QSplitter()
        layout = QVBoxLayout(tab)
        layout.addWidget(split)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("Disassembly"))
        self.disassembly = QTableWidget(0, 4)
        self.disassembly.setHorizontalHeaderLabels(["Address", "Bytes", "Instruction", "BP"])
        self.disassembly.cellDoubleClicked.connect(self._disassembly_clicked)
        ll.addWidget(self.disassembly)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("Breakpoints"))
        self.breakpoints = QTableWidget(0, 3)
        self.breakpoints.setHorizontalHeaderLabels(["Address", "Enabled", "Hits"])
        rl.addWidget(self.breakpoints)
        add = QHBoxLayout()
        self.breakpoint_address = QLineEdit()
        self.breakpoint_address.setPlaceholderText("0000")
        self.breakpoint_button = QPushButton("Toggle Breakpoint")
        add.addWidget(self.breakpoint_address)
        add.addWidget(self.breakpoint_button)
        rl.addLayout(add)
        split.addWidget(left)
        split.addWidget(right)
        self.tabs.addTab(tab, "Debugger")

    def _build_hardware_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        self.hardware_form = QFormLayout()
        self.hw_family = QLabel()
        self.hw_ready = QPushButton("READY: High")
        self.hw_ready.setCheckable(True)
        self.hw_wait = QSpinBox()
        self.hw_wait.setRange(0, 255)
        self.hw_int_opcode = QLineEdit("05")
        self.hw_int_opcode.setMaximumWidth(80)
        self.hw_interrupt = QPushButton("Request Interrupt")
        self.hw_ram = QComboBox()
        self.hw_chip = QComboBox()
        self.hw_ram_info = QPlainTextEdit()
        self.hw_ram_info.setReadOnly(True)
        self.hw_rom_input = QLineEdit("0")
        self.hw_rom_input.setMaximumWidth(80)
        self.hw_rom_chip = QSpinBox()
        self.hw_rom_chip.setRange(0, 15)
        self.hardware_form.addRow("CPU interface", self.hw_family)
        self.hardware_form.addRow("READY / WAIT", self.hw_ready)
        self.hardware_form.addRow("WAIT states", self.hw_wait)
        self.hardware_form.addRow("Interrupt opcode / vector", self.hw_int_opcode)
        self.hardware_form.addRow("Interrupt", self.hw_interrupt)
        self.hardware_form.addRow("RAM bank", self.hw_ram)
        self.hardware_form.addRow("RAM chip", self.hw_chip)
        self.hardware_form.addRow("RAM contents", self.hw_ram_info)
        rom = QHBoxLayout()
        rom.addWidget(QLabel("ROM chip"))
        rom.addWidget(self.hw_rom_chip)
        rom.addWidget(QLabel("Input"))
        rom.addWidget(self.hw_rom_input)
        rom.addStretch()
        root.addLayout(self.hardware_form)
        root.addLayout(rom)
        root.addStretch()
        self.tabs.addTab(tab, "Hardware")

    def _build_serial_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        self.serial_output_view = QPlainTextEdit()
        self.serial_output_view.setReadOnly(True)
        self.serial_input = QLineEdit()
        self.serial_input.setPlaceholderText("Type teletype input and press Enter…")
        controls = QHBoxLayout()
        self.serial_clear = QPushButton("Clear")
        self.serial_model = QComboBox()
        self.serial_model.addItems([profile.model for profile in TELETYPE_PROFILES.values()])
        self.serial_baud = QComboBox()
        self.serial_echo = QCheckBox("Local echo")
        self.serial_upper = QCheckBox("Uppercase")
        self.serial_upper.setChecked(True)
        self.serial_input_nl = QComboBox()
        self.serial_input_nl.addItems(["CR", "CRLF", "Raw"])
        self.serial_output_nl = QComboBox()
        self.serial_output_nl.addItems(["Raw", "CRLF", "LF"])
        self.serial_in_port = QSpinBox()
        self.serial_in_port.setRange(0, 31)
        self.serial_out_port = QSpinBox()
        self.serial_out_port.setRange(0, 31)
        self.serial_reader_port = QSpinBox()
        self.serial_reader_port.setRange(0, 31)
        self.serial_apply = QPushButton("Apply")
        self.serial_info = QLabel("ASR-33 / Intellec-style console — 110 baud, 7-bit ASCII")
        tape_controls = QHBoxLayout()
        self.tape_load = QPushButton("Load Reader Tape")
        self.tape_start = QPushButton("Start")
        self.tape_stop = QPushButton("Stop")
        self.tape_rewind = QPushButton("Rewind")
        self.tape_free = QPushButton("Free")
        self.tape_punch = QCheckBox("Punch")
        self.tape_save = QPushButton("Save Punched Tape")
        self.tape_clear = QPushButton("Clear Punch")
        self.tape_status = QLabel("Reader: empty | Punch: 0 bytes")
        tape_controls.addWidget(self.tape_load)
        tape_controls.addWidget(self.tape_start)
        tape_controls.addWidget(self.tape_stop)
        tape_controls.addWidget(self.tape_rewind)
        tape_controls.addWidget(self.tape_free)
        tape_controls.addWidget(self.tape_punch)
        tape_controls.addWidget(self.tape_save)
        tape_controls.addWidget(self.tape_clear)
        tape_controls.addWidget(self.tape_status)
        tape_controls.addStretch()
        self.tape_inspector = QTableWidget(0, 3)
        self.tape_inspector.setHorizontalHeaderLabels(["Offset", "Hex", "ASCII"])
        self.tape_inspector.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tape_inspector.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        controls.addWidget(QLabel("Model"))
        controls.addWidget(self.serial_model)
        controls.addWidget(QLabel("Baud"))
        controls.addWidget(self.serial_baud)
        controls.addWidget(self.serial_info)
        controls.addStretch()
        controls.addWidget(self.serial_upper)
        controls.addWidget(QLabel("In"))
        controls.addWidget(self.serial_in_port)
        controls.addWidget(QLabel("Out"))
        controls.addWidget(self.serial_out_port)
        controls.addWidget(QLabel("Reader"))
        controls.addWidget(self.serial_reader_port)
        controls.addWidget(QLabel("In NL"))
        controls.addWidget(self.serial_input_nl)
        controls.addWidget(QLabel("Out NL"))
        controls.addWidget(self.serial_output_nl)
        controls.addWidget(self.serial_echo)
        controls.addWidget(self.serial_apply)
        controls.addWidget(self.serial_clear)
        root.addLayout(controls)
        root.addLayout(tape_controls)
        root.addWidget(self.tape_inspector, 1)
        root.addWidget(self.serial_output_view, 1)
        root.addWidget(self.serial_input)
        self.serial_input.returnPressed.connect(self._serial_send)
        self.serial_model.currentTextChanged.connect(self._serial_model_changed)
        self.serial_clear.clicked.connect(self.serial_output_view.clear)
        self.serial_apply.clicked.connect(self._apply_serial_settings)
        self.tape_load.clicked.connect(self._load_reader_tape)
        self.tape_start.clicked.connect(self.controller.start_paper_tape_reader)
        self.tape_stop.clicked.connect(self.controller.stop_paper_tape_reader)
        self.tape_rewind.clicked.connect(self.controller.rewind_paper_tape_reader)
        self.tape_free.clicked.connect(self.controller.free_paper_tape_reader)
        self.tape_punch.toggled.connect(self.controller.set_paper_tape_punch)
        self.tape_save.clicked.connect(self._save_punched_tape)
        self.tape_clear.clicked.connect(self.controller.clear_punched_tape)
        self.tabs.addTab(tab, "Serial Console")

    def _build_cassette_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        controls = QHBoxLayout()
        self.cassette_load = QPushButton("Load .cass…")
        self.cassette_load_wav = QPushButton("Import WAV…")
        self.cassette_play = QPushButton("Play")
        self.cassette_record = QPushButton("Record")
        self.cassette_stop = QPushButton("Stop")
        self.cassette_rewind = QPushButton("Rewind")
        self.cassette_eject = QPushButton("Eject")
        self.cassette_save = QPushButton("Save .cass…")
        self.cassette_save_wav = QPushButton("Export WAV…")
        for widget in (
            self.cassette_load,
            self.cassette_load_wav,
            self.cassette_play,
            self.cassette_record,
            self.cassette_stop,
            self.cassette_rewind,
            self.cassette_eject,
            self.cassette_save,
            self.cassette_save_wav,
        ):
            controls.addWidget(widget)
        controls.addStretch()
        root.addLayout(controls)
        self.cassette_status = QLabel()
        root.addWidget(self.cassette_status)
        self.cassette_info = QPlainTextEdit()
        self.cassette_info.setReadOnly(True)
        self.cassette_info.setPlaceholderText("Cassette image and KCS waveform information…")
        root.addWidget(self.cassette_info, 1)
        self.cassette_load.clicked.connect(self._load_cassette)
        self.cassette_load_wav.clicked.connect(self._load_cassette_wav)
        self.cassette_play.clicked.connect(self.controller.play_cassette)
        self.cassette_record.clicked.connect(self.controller.record_cassette)
        self.cassette_stop.clicked.connect(self.controller.stop_cassette)
        self.cassette_rewind.clicked.connect(self.controller.rewind_cassette)
        self.cassette_eject.clicked.connect(self.controller.eject_cassette)
        self.cassette_save.clicked.connect(self._save_cassette)
        self.cassette_save_wav.clicked.connect(self._save_cassette_wav)
        self.tabs.addTab(tab, "Cassette")

    def _load_cassette(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Cassette", "", "Cassette (*.cass *.bin);;All files (*)"
        )
        if not path:
            return
        try:
            self.status.setText(f"Loaded cassette: {self.controller.load_cassette(path)} byte(s)")
            self.refresh()
        except (OSError, ValueError) as exc:
            self.status.setText(f"Cassette load error: {exc}")

    def _load_cassette_wav(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Cassette WAV", "", "WAV audio (*.wav);;All files (*)"
        )
        if not path:
            return
        try:
            self.status.setText(
                f"Imported cassette WAV: {self.controller.load_cassette_wav(path)} byte(s)"
            )
            self.refresh()
        except (OSError, ValueError) as exc:
            self.status.setText(f"Cassette WAV import error: {exc}")

    def _save_cassette(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save Cassette", "", "Cassette (*.cass)")
        if not path:
            return
        try:
            self.status.setText(f"Saved cassette: {self.controller.save_cassette(path)} byte(s)")
        except (OSError, ValueError) as exc:
            self.status.setText(f"Cassette save error: {exc}")

    def _save_cassette_wav(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Cassette WAV", "", "WAV audio (*.wav)")
        if not path:
            return
        try:
            self.status.setText(
                f"Exported cassette WAV: {self.controller.save_cassette_wav(path)} byte(s)"
            )
        except (OSError, ValueError) as exc:
            self.status.setText(f"Cassette WAV export error: {exc}")

    def _refresh_cassette(self) -> None:
        state = self.controller.cassette_state()
        self.cassette_status.setText(
            f"Mode: {state['mode'].upper()} | "
            f"Position: {state['position']}/{state['size']} | "
            f"Motor: {'ON' if state['motor_on'] else 'OFF'} | "
            f"{state['profile']} @ {state['baud']} baud | "
            f"{state['duration_seconds']:.2f}s"
        )
        self.cassette_info.setPlainText(
            "KCS-300 logical cassette\n"
            "1200 Hz mark / 2400 Hz space\n"
            "8 data bits, LSB first, 2 stop bits\n"
            "WAV: mono 16-bit PCM; 44.1 kHz export by default"
        )
        self.cassette_play.setEnabled(state["size"] > 0 and not state["eof"])
        self.cassette_record.setEnabled(True)

    def _serial_model_changed(self, model: str) -> None:
        profile = get_teletype_profile(model)
        current_baud = self.serial_baud.currentText()
        supported = {str(value) for value in profile.baud_rates}
        self.serial_baud.blockSignals(True)
        self.serial_baud.clear()
        self.serial_baud.addItems([str(value) for value in profile.baud_rates])
        self.serial_baud.setCurrentText(
            current_baud if current_baud in supported else str(profile.default_baud)
        )
        self.serial_baud.blockSignals(False)

    def _apply_serial_settings(self) -> None:
        try:
            input_nl = ("cr", "crlf", "raw")[self.serial_input_nl.currentIndex()]
            output_nl = ("raw", "crlf", "lf")[self.serial_output_nl.currentIndex()]
            self.controller.configure_serial(
                model=self.serial_model.currentText(),
                baud_rate=float(self.serial_baud.currentText()),
                input_port=self.serial_in_port.value(),
                output_port=self.serial_out_port.value(),
                reader_control_port=self.serial_reader_port.value(),
                uppercase=self.serial_upper.isChecked(),
                input_newline=input_nl,
                output_newline=output_nl,
            )
            self.refresh()
        except ValueError as exc:
            self.status.setText(f"Serial configuration error: {exc}")

    def _refresh_serial(self) -> None:
        state = self.controller.serial_state()
        enabled = True
        self.serial_input.setEnabled(enabled)
        self.serial_apply.setEnabled(enabled)
        for widget in (
            self.serial_model,
            self.serial_baud,
            self.serial_upper,
            self.serial_input_nl,
            self.serial_output_nl,
            self.serial_in_port,
            self.serial_out_port,
            self.serial_reader_port,
        ):
            widget.setEnabled(enabled)
        max_endpoint = self.controller.serial_endpoint_limit
        for widget in (self.serial_in_port, self.serial_out_port, self.serial_reader_port):
            widget.setRange(0, max_endpoint)
        self.serial_in_port.blockSignals(True)
        self.serial_in_port.setValue(state["input_port"])
        self.serial_in_port.blockSignals(False)
        self.serial_out_port.blockSignals(True)
        self.serial_out_port.setValue(state["output_port"])
        self.serial_out_port.blockSignals(False)
        self.serial_reader_port.blockSignals(True)
        self.serial_reader_port.setValue(state["reader_control_port"])
        self.serial_reader_port.blockSignals(False)
        self.serial_model.blockSignals(True)
        self.serial_model.setCurrentText(state["model"])
        self.serial_model.blockSignals(False)
        self.serial_baud.blockSignals(True)
        self.serial_baud.clear()
        self.serial_baud.addItems([str(value) for value in state["baud_rates"]])
        self.serial_baud.setCurrentText(str(state["baud"]))
        self.serial_baud.blockSignals(False)
        self.serial_upper.blockSignals(True)
        self.serial_upper.setChecked(state["uppercase"])
        self.serial_upper.blockSignals(False)
        self.serial_input_nl.blockSignals(True)
        self.serial_input_nl.setCurrentIndex({"cr": 0, "crlf": 1, "raw": 2}[state["input_newline"]])
        self.serial_input_nl.blockSignals(False)
        self.serial_output_nl.blockSignals(True)
        self.serial_output_nl.setCurrentIndex(
            {"raw": 0, "crlf": 1, "lf": 2}[state["output_newline"]]
        )
        self.serial_output_nl.blockSignals(False)
        output = self.controller.serial_output()
        if output:
            self.serial_output_view.insertPlainText(output)
            self.serial_output_view.ensureCursorVisible()
        self.serial_info.setText(
            f"{state['model']} — {state['code'].upper()} — {state['columns']} columns — "
            f"RX {state['rx_pending']} — TX {state['tx_pending']} — "
            f"{state['character_ms']:.1f} ms/char"
        )
        for widget in (
            self.tape_load, self.tape_start, self.tape_stop, self.tape_rewind,
            self.tape_free, self.tape_inspector,
        ):
            widget.setEnabled(state["reader"])
        self.tape_punch.setEnabled(state["punch"])
        self.tape_clear.setEnabled(state["punch"])
        self.tape_save.setEnabled(state["punch"] or self.controller.program_size > 0)
        tape = self.controller.paper_tape_state()
        reader = (
            "running"
            if tape["reader_running"]
            else ("loaded" if tape["reader_loaded"] else "empty")
        )
        self.tape_status.setText(
            f"Reader: {reader}, {tape['reader_remaining']}/{tape['reader_size']} bytes | "
            f"Punch: {tape['punched_size']} bytes"
        )
        self.tape_punch.blockSignals(True)
        self.tape_punch.setChecked(tape["punch_enabled"])
        self.tape_punch.blockSignals(False)
        self._refresh_tape_inspector()

    def _refresh_tape_inspector(self) -> None:
        tape = self.controller.paper_tape
        data = bytes(tape.reader_tape)
        rows = (len(data) + 15) // 16
        self.tape_inspector.setRowCount(rows)
        for row in range(rows):
            chunk = data[row * 16 : (row + 1) * 16]
            offset = row * 16
            hex_text = " ".join(f"{value:02X}" for value in chunk)
            ascii_text = "".join(chr(value) if 0x20 <= value < 0x7F else "." for value in chunk)
            self.tape_inspector.setItem(row, 0, QTableWidgetItem(f"{offset:04X}"))
            self.tape_inspector.setItem(row, 1, QTableWidgetItem(hex_text))
            self.tape_inspector.setItem(row, 2, QTableWidgetItem(ascii_text))
        self.tape_inspector.resizeColumnsToContents()

    def _serial_send(self) -> None:
        text = self.serial_input.text() + "\r"
        self.controller.serial_receive(text)
        if self.serial_echo.isChecked():
            self.serial_output_view.insertPlainText(text)
        self.serial_input.clear()
        self.status.setText(f"Serial RX queued: {len(text)} character(s)")

    def _load_reader_tape(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Paper Tape", "", "Paper tape (*.tap *.ptp *.txt);;All files (*)"
        )
        if not path:
            return
        try:
            size = self.controller.load_paper_tape(path)
            self.status.setText(f"Loaded paper tape: {size} byte(s)")
            self.refresh()
        except OSError as exc:
            self.status.setText(f"Paper tape load error: {exc}")

    def _save_punched_tape(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Punched Tape", "", "Paper tape (*.tap *.ptp);;All files (*)"
        )
        if not path:
            return
        try:
            size = self.controller.save_punched_tape(path)
            self.status.setText(f"Saved punched tape: {size} byte(s)")
            self.refresh()
        except (OSError, ValueError) as exc:
            self.status.setText(f"Paper tape save error: {exc}")

    def _build_bus_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.trace = QTableWidget(0, 7)
        self.trace.setHorizontalHeaderLabels(
            ["State", "Cycle", "Type", "Address", "Data", "Dir", "Interrupt"]
        )
        layout.addWidget(self.trace)
        self.tabs.addTab(tab, "Bus Trace")

    def _connect_signals(self) -> None:
        self.cpu_selector.currentTextChanged.connect(self.change_cpu)
        self.run_button.clicked.connect(self.run)
        self.step_button.clicked.connect(self.step)
        self.step_over_button.clicked.connect(self.step_over)
        self.step_out_button.clicked.connect(self.step_out)
        self.run_cursor_button.clicked.connect(self.run_to_cursor)
        self.tstate_button.clicked.connect(self.trace_tstates)
        self.reset_button.clicked.connect(self.reset)
        self.load_button.clicked.connect(self.load_binary)
        self.save_button.clicked.connect(self.save_binary)
        self.save_state_button.clicked.connect(self.save_state)
        self.load_state_button.clicked.connect(self.load_state)
        self.memory_jump.clicked.connect(self.refresh_memory)
        self.breakpoint_button.clicked.connect(self.toggle_breakpoint)
        self.hw_ready.toggled.connect(self._set_ready)
        self.hw_wait.valueChanged.connect(self._set_wait_states)
        self.hw_int_opcode.editingFinished.connect(self._set_interrupt_opcode)
        self.hw_interrupt.clicked.connect(self._request_interrupt)
        self.hw_ram.currentIndexChanged.connect(self._refresh_ram_chip)
        self.hw_chip.currentIndexChanged.connect(self._refresh_ram_chip)
        self.hw_rom_input.editingFinished.connect(self._set_rom_input)

    def _load_recent_projects(self) -> None:
        paths = self.settings.value("recentProjects", [])
        if isinstance(paths, str):
            paths = [paths]
        self.recent_projects.from_list(list(paths or []))

    def _save_recent_projects(self) -> None:
        self.settings.setValue("recentProjects", self.recent_projects.to_list())

    def _refresh_recent_menu(self) -> None:
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        for path in self.recent_projects.paths:
            action = self.recent_menu.addAction(Path(path).name)
            if action is not None:
                action.setToolTip(path)
                action.triggered.connect(
                    lambda checked=False, value=path: self.open_project(value)
                )
        if not self.recent_projects.paths:
            action = self.recent_menu.addAction("(none)")
            if action is not None:
                action.setEnabled(False)

    def new_project(self) -> None:
        self.configure_machine()
        self.current_project = None
        self._update_project_title()

    def open_project(self, path: str | None = None) -> None:
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Open Emulator Project", "", "Projects (*.reproj)"
            )
        if not path:
            return
        try:
            self.timer.stop()
            self.run_button.setText("Run")
            self.controller.load_project(path)
            self.current_project = Path(path).resolve()
            self.recent_projects.add(self.current_project)
            self._save_recent_projects()
            self._refresh_recent_menu()
            self.cpu_selector.blockSignals(True)
            self.cpu_selector.setCurrentText(self.controller.cpu_type)
            self.cpu_selector.blockSignals(False)
            self.refresh()
            self._update_project_title()
            self.status.setText(f"Opened project {self.current_project.name}")
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile) as exc:
            self.status.setText(f"Project open failed: {exc}")

    def save_project(self) -> None:
        if self.current_project is None:
            self.save_project_as()
            return
        try:
            self.controller.save_project(self.current_project)
            self.recent_projects.add(self.current_project)
            self._save_recent_projects()
            self._refresh_recent_menu()
            self._update_project_title()
            self.status.setText(f"Saved project {self.current_project.name}")
        except OSError as exc:
            self.status.setText(f"Project save failed: {exc}")

    def save_project_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Emulator Project", "", "Projects (*.reproj)"
        )
        if not path:
            return
        if not path.lower().endswith(".reproj"):
            path += ".reproj"
        self.current_project = Path(path).resolve()
        self.save_project()

    def _update_project_title(self) -> None:
        suffix = f" — {self.current_project.name}" if self.current_project else " — Untitled"
        self.setWindowTitle("Intellectual — CPU Workbench" + suffix)

    def configure_machine(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Machine Configuration")
        form = QFormLayout(dialog)
        cpu = QComboBox()
        cpu.addItems(self.controller.CPU_TYPES)
        cpu.setCurrentText(self.controller.cpu_type)
        ram = QSpinBox()
        ram.setRange(1, 8)
        ram.setValue(max(1, self.controller.ram_banks))
        clock = QSpinBox()
        clock.setRange(1, 100_000_000)
        clock.setSingleStep(50_000)
        clock.setValue(self.controller.clock_hz)
        form.addRow("CPU", cpu)
        form.addRow("4004/4040 RAM banks", ram)
        form.addRow("Clock (Hz)", clock)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        form.addRow(buttons)

        def update_ram(value: str) -> None:
            ram.setEnabled(value in self.controller.MCS4_CPUS)

        cpu.currentTextChanged.connect(update_ram)
        update_ram(cpu.currentText())
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.timer.stop()
            self.run_button.setText("Run")
            self.controller.configure_machine(
                cpu.currentText(), ram_banks=ram.value(), clock_hz=clock.value()
            )
            self.cpu_selector.blockSignals(True)
            self.cpu_selector.setCurrentText(cpu.currentText())
            self.cpu_selector.blockSignals(False)
            self.status.setText("Machine recreated; program and state were reset")
            self.refresh()
        except ValueError as exc:
            QMessageBox.warning(self, "Configuration error", str(exc))

    def assemble_source(self) -> None:
        self.source_editor.set_debug_markers(set(), None, None, "")
        try:
            result = self.controller.assemble_source(self.source_editor.toPlainText())
            self.source_status.setText(
                f"Assembled {len(result.program)} bytes; {len(result.symbols)} symbols; "
                f"{len(result.lines)} emitted source lines"
            )
            self._refresh_source_symbols()
            self.refresh()
            self._highlight_current_source_line()
        except ValueError as exc:
            line = getattr(exc, "line", None)
            self.source_editor.set_debug_markers(
                self._source_breakpoint_lines(), line, line, str(exc)
            )
            self.source_status.setText(f"Assembly error: {exc}")

    def _source_breakpoint_lines(self) -> set[int]:
        lines = set()
        for line, address, _text in self.controller.source_lines():
            if self.controller.breakpoints.contains(address):
                lines.add(line)
        return lines

    def _refresh_source_symbols(self) -> None:
        self.source_symbol_selector.blockSignals(True)
        digits = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
        try:
            self.source_symbol_selector.clear()
            for name, address in sorted(
                self.controller.symbols.items(), key=lambda item: (item[1], item[0])
            ):
                self.source_symbol_selector.addItem(
                    f"{name}  ({address:0{digits}X})",
                    address,
                )
        finally:
            self.source_symbol_selector.blockSignals(False)

    def _goto_selected_symbol(self, index: int) -> None:
        if index < 0:
            return
        address = self.source_symbol_selector.itemData(index)
        if address is not None:
            self._goto_source_address(int(address))

    def _source_gutter_clicked(self, line: int) -> None:
        try:
            address = self.controller.source_breakpoint(line)
        except ValueError:
            self.source_status.setText(f"Source line {line} has no assembled address")
            return
        self.controller.breakpoints.toggle(address)
        self.refresh_debugger()
        self._refresh_source_gutter()

    def _refresh_source_gutter(self) -> None:
        current = self.controller.source_line_for_address(self.controller.cpu.pc)
        self.source_editor.set_debug_markers(
            self._source_breakpoint_lines(),
            current,
            self.source_editor.error_line,
            self.source_editor.error_message,
        )

    def change_cpu(self, name: str) -> None:
        self.timer.stop()
        self.run_button.setText("Run")
        self.controller.select_cpu(name)
        self.refresh()

    def _run_batch(self) -> None:
        executed = self.controller.run_instructions(self.count.value())
        self.refresh()
        if executed == 0:
            self.controller.pause()
            self.timer.stop()
            self.run_button.setText("Continue")

    def run(self) -> None:
        if self.timer.isActive():
            self.controller.pause()
            self.timer.stop()
            self.run_button.setText("Continue")
        else:
            self.controller.continue_execution()
            self.timer.start()
            self.run_button.setText("Pause")

    def continue_execution(self) -> None:
        self.controller.continue_execution()
        self.timer.start()
        self.run_button.setText("Pause")

    def step(self) -> None:
        self.controller.pause()
        self.timer.stop()
        self.run_button.setText("Continue")
        self.controller.step()
        self.refresh()

    def step_over(self) -> None:
        self.controller.pause()
        self.timer.stop()
        self.run_button.setText("Continue")
        self.controller.step_over()
        self.refresh()

    def step_out(self) -> None:
        self.controller.pause()
        self.timer.stop()
        self.run_button.setText("Continue")
        self.controller.step_out()
        self.refresh()

    def run_to_cursor(self) -> None:
        line = self.source_editor.textCursor().blockNumber() + 1
        address = self.controller.source_address_for_line(line)
        if address is None:
            self.status.setText("Current source line has no assembled address")
            return
        self.controller.continue_execution()
        self.timer.stop()
        self.controller.run_to_cursor(address)
        self.controller.pause()
        self.run_button.setText("Continue")
        self.refresh()

    def trace_tstates(self) -> None:
        self.controller.trace_instruction()
        self.refresh()
        self.tabs.setCurrentIndex(4)

    def reset(self) -> None:
        self.timer.stop()
        self.run_button.setText("Run")
        self.controller.reset()
        self.refresh()

    def load_binary(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Program Binary", "", "Binary files (*.bin *.rom);;All files (*)"
        )
        if not path:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Program Load Address")
        form = QFormLayout(dialog)
        address = QLineEdit("0")
        form.addRow("Load address (hex)", address)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        form.addRow(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            load_address = int(address.text(), 16)
            size = self.controller.load_binary(path, load_address)
            digits = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
            self.status.setText(
                f"Loaded {size} bytes at {load_address:0{digits}X} from {Path(path).name}"
            )
            self.refresh()
        except (OSError, ValueError) as exc:
            self.status.setText(f"Load failed: {exc}")

    def save_binary(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Program Binary", "", "Binary files (*.bin);;All files (*)"
        )
        if not path:
            return
        try:
            size = self.controller.save_binary(path)
            self.status.setText(f"Saved {size} program byte(s) to {Path(path).name}")
        except (OSError, ValueError) as exc:
            self.status.setText(f"Binary save failed: {exc}")

    def save_state(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Emulator State", "", "Emulator state (*.p8state)"
        )
        if not path:
            return
        try:
            self.controller.save_state(path)
            self.status.setText(f"Saved state to {Path(path).name}")
        except OSError as exc:
            self.status.setText(f"Save failed: {exc}")

    def load_state(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Emulator State", "", "Emulator state (*.p8state)"
        )
        if not path:
            return
        try:
            self.controller.load_state(path)
            self.status.setText(f"Loaded state from {Path(path).name}")
            self.refresh()
        except (OSError, ValueError, KeyError, EOFError) as exc:
            self.status.setText(f"State load failed: {exc}")

    def toggle_breakpoint(self) -> None:
        try:
            address = int(self.breakpoint_address.text(), 16)
        except ValueError:
            self.status.setText("Invalid breakpoint address")
            return
        self.controller.breakpoints.toggle(address)
        self.refresh_debugger()

    def _disassembly_clicked(self, row: int, column: int) -> None:
        item = self.disassembly.item(row, 0)
        if item is None:
            return
        address = int(item.text(), 16)
        if column == 3:
            self.controller.breakpoints.toggle(address)
        self.controller.navigate_to(self.controller.resolve_navigation(f"{address:X}", "address"))
        self._goto_source_address(address)
        self.refresh()

    def _mixed_clicked(self, row: int, column: int) -> None:
        item = self.mixed_view.item(row, 0)
        if item is None:
            return
        address = int(item.text(), 16)
        self.controller.navigate_to(self.controller.resolve_navigation(f"{address:X}", "address"))
        self.tabs.setCurrentIndex(0)
        self._goto_source_address(address)
        self.refresh()

    def goto_location(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Go To")
        layout = QFormLayout(dialog)
        kind = QComboBox()
        kind.addItems(["Auto", "Address", "Symbol", "Source Line"])
        value = QLineEdit()
        value.setPlaceholderText("e.g. 1234, TARGET, or 27")
        layout.addRow("Type:", kind)
        layout.addRow("Target:", value)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        layout.addRow(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        value.returnPressed.connect(dialog.accept)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        kinds = {"Auto": "auto", "Address": "address", "Symbol": "symbol", "Source Line": "line"}
        try:
            target = self.controller.resolve_navigation(value.text(), kinds[kind.currentText()])
            self.controller.navigate_to(target)
            if target.source_line is not None:
                self._goto_source_address(target.address)
            self.refresh()
        except ValueError as exc:
            QMessageBox.warning(self, "Go To", str(exc))

    def _memory_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_memory or item.column() == 0:
            return
        try:
            value = int(item.text(), 16)
        except ValueError:
            self.refresh_memory()
            return
        if not 0 <= value <= 0xFF:
            self.refresh_memory()
            return
        row_item = self.memory.item(item.row(), 0)
        if row_item is None:
            return
        address = int(row_item.text(), 16) + item.column() - 1
        self.controller.program_memory[address & self.controller.address_mask] = value
        item.setText(f"{value:02X}")

    def _register_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_registers or item.column() != 1:
            return
        name_item = self.registers.item(item.row(), 0)
        width_item = self.registers.item(item.row(), 2)
        if name_item is None or width_item is None:
            return
        try:
            value = int(item.text(), 16)
            width = int(width_item.text())
            if not 0 <= value < (1 << width):
                raise ValueError
            self.controller.set_register(name_item.text(), value)
        except (ValueError, TypeError):
            self.status.setText(f"Invalid value for {name_item.text()}")
        self._refresh_registers()
        self.refresh_debugger()

    def _source_cursor_changed(self) -> None:
        self._update_source_status()

    def _update_source_status(self) -> None:
        line = self.source_editor.textCursor().blockNumber() + 1
        address = self.controller.source_address_for_line(line)
        if address is None:
            self.source_status.setText(f"Source line {line} — not assembled")
        else:
            width = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
            self.source_status.setText(f"Source line {line} — address {address:0{width}X}")

    def _highlight_current_source_line(self) -> None:
        address = self.controller.cpu.pc
        line = self.controller.source_line_for_address(address)
        if line is None:
            self._update_source_status()
            return
        doc = self.source_editor.document()
        if doc is None:
            return
        block = doc.findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        cursor = self.source_editor.textCursor()
        cursor.setPosition(block.position())
        cursor.movePosition(cursor.MoveOperation.EndOfBlock, cursor.MoveMode.KeepAnchor)
        self.source_editor.setTextCursor(cursor)
        self.source_editor.ensureCursorVisible()
        self._refresh_source_gutter()
        self._update_source_status()

    def _goto_source_address(self, address: int) -> None:
        line = self.controller.source_line_for_address(address)
        if line is None:
            return
        doc = self.source_editor.document()
        if doc is None:
            return
        block = doc.findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        cursor = self.source_editor.textCursor()
        cursor.setPosition(block.position())
        self.source_editor.setTextCursor(cursor)
        self.source_editor.ensureCursorVisible()
        self._refresh_source_gutter()
        self._update_source_status()

    def goto_source_address(self) -> None:
        line = self.source_editor.textCursor().blockNumber() + 1
        address = self.controller.source_address_for_line(line)
        if address is None:
            self.source_status.setText(f"Source line {line} has no assembled address")
            return
        self.controller.cpu.pc = address
        self.refresh()

    def toggle_source_breakpoint(self) -> None:
        line = self.source_editor.textCursor().blockNumber() + 1
        try:
            address = self.controller.source_breakpoint(line)
        except ValueError as exc:
            self.source_status.setText(str(exc))
            return
        self.controller.breakpoints.toggle(address)
        self.refresh_debugger()
        self._update_source_status()

    def toggle_mixed_view(self) -> None:
        visible = not self.mixed_view.isVisible()
        self.mixed_view.setVisible(visible)
        if visible:
            self.refresh_mixed_view()
            self.source_mixed_button.setText("Hide Mixed Source / Disassembly")
        else:
            self.source_mixed_button.setText("Mixed Source / Disassembly")

    def refresh_mixed_view(self) -> None:
        result = self.controller.assembly_result
        if result is None:
            self.mixed_view.setRowCount(0)
            return
        by_address = {line.address & self.controller.address_mask: line for line in result.lines}
        rows = self.controller.disassembly(before=0, after=24)
        self.mixed_view.setRowCount(len(rows))
        digits = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
        for row, insn in enumerate(rows):
            line = self.controller.source_line_for_address(insn.address)
            label = next(
                (name for name, addr in self.controller.symbols.items() if addr == insn.address), ""
            )
            source = by_address.get(insn.address & self.controller.address_mask)
            values = (
                f"{insn.address:0{digits}X}",
                " ".join(f"{b:02X}" for b in insn.bytes_),
                f"{source.line}: {source.text}" if source else (f"line {line}" if line else ""),
                label,
                insn.text,
            )
            for col, value in enumerate(values):
                self.mixed_view.setItem(row, col, QTableWidgetItem(value))
            if insn.address == self.controller.cpu.pc:
                for col in range(5):
                    cell = self.mixed_view.item(row, col)
                    if cell is not None:
                        cell.setToolTip("Current instruction")

    def refresh(self) -> None:
        self.save_button.setEnabled(self.controller.program_size > 0)
        self._refresh_registers()
        self.refresh_memory()
        self.refresh_debugger()
        self.refresh_trace()
        self.refresh_hardware()
        self._refresh_serial()
        self._refresh_cassette()
        self._refresh_source_symbols()
        self._highlight_current_source_line()
        self._refresh_source_gutter()
        self.refresh_mixed_view() if self.mixed_view.isVisible() else None
        cpu = self.controller.cpu
        mode = "HALTED" if getattr(cpu, "halted", False) else "RUNNING"
        if self.controller.last_breakpoint is not None:
            mode = f"BREAKPOINT {self.controller.last_breakpoint:04X}"
        digits = max(3, (cpu.capabilities.address_width + 3) // 4)
        self.status.setText(
            f"PC={cpu.pc:0{digits}X}  {mode}  Cycles={self.controller.machine.clock.total_cycles}"
        )

    def _refresh_registers(self) -> None:
        rows = self.controller.cpu.registers()
        self._updating_registers = True
        try:
            self.registers.setRowCount(len(rows))
            for row, info in enumerate(rows):
                self.registers.setItem(row, 0, QTableWidgetItem(info.name))
                width = (info.width + 3) // 4
                self.registers.setItem(row, 1, QTableWidgetItem(f"{info.value:0{width}X}"))
                self.registers.setItem(row, 2, QTableWidgetItem(str(info.width)))
        finally:
            self._updating_registers = False
        cpu = self.controller.cpu
        flags = [("CY", getattr(cpu, "carry", 0))]
        for name in ("zero", "sign", "parity"):
            if hasattr(cpu, name):
                flags.append((name.upper(), getattr(cpu, name)))
        self.flags.setRowCount(len(flags))
        for row, (name, value) in enumerate(flags):
            self.flags.setItem(row, 0, QTableWidgetItem(name))
            self.flags.setItem(row, 1, QTableWidgetItem(str(int(value))))

    def refresh_memory(self) -> None:
        try:
            base = int(self.memory_address.text(), 16) & (self.controller.address_mask & ~0xF)
        except ValueError:
            base = self.controller.cpu.pc & ~0xF
        digits = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
        self.memory_address.setText(f"{base:0{digits}X}")
        self._updating_memory = True
        try:
            pc = self.controller.cpu.pc & self.controller.address_mask
            for row in range(16):
                address = (base + row * 16) & self.controller.address_mask
                self.memory.setItem(row, 0, QTableWidgetItem(f"{address:0{digits}X}"))
                for column in range(16):
                    a = (address + column) & self.controller.address_mask
                    item = QTableWidgetItem(f"{self.controller.program_memory[a]:02X}")
                    if a == pc:
                        item.setToolTip("Program counter")
                    self.memory.setItem(row, column + 1, item)
        finally:
            self._updating_memory = False

    def refresh_debugger(self) -> None:
        digits = max(3, (self.controller.cpu.capabilities.address_width + 3) // 4)
        rows = self.controller.disassembly()
        self.disassembly.setRowCount(len(rows))
        for row, insn in enumerate(rows):
            self.disassembly.setItem(row, 0, QTableWidgetItem(f"{insn.address:0{digits}X}"))
            self.disassembly.setItem(
                row, 1, QTableWidgetItem(" ".join(f"{b:02X}" for b in insn.bytes_))
            )
            self.disassembly.setItem(row, 2, QTableWidgetItem(insn.text))
            self.disassembly.setItem(
                row,
                3,
                QTableWidgetItem("●" if self.controller.breakpoints.contains(insn.address) else ""),
            )
        points = self.controller.breakpoints.values()
        self.breakpoints.setRowCount(len(points))
        for row, point in enumerate(points):
            self.breakpoints.setItem(row, 0, QTableWidgetItem(f"{point.address:0{digits}X}"))
            self.breakpoints.setItem(row, 1, QTableWidgetItem("Yes" if point.enabled else "No"))
            self.breakpoints.setItem(row, 2, QTableWidgetItem(str(point.hits)))

    def refresh_hardware(self) -> None:
        state = self.controller.hardware_state()
        self.hw_family.setText(state["family"])
        has_bus_controls = self.controller.cpu_type in (
            "Intel 8008", "Intel 8080", "Intel 8085", "Zilog Z80"
        )
        is_mcs4 = self.controller.cpu_type in self.controller.MCS4_CPUS
        for widget in (self.hw_ready, self.hw_wait, self.hw_int_opcode):
            widget.setEnabled(has_bus_controls)
        self.hw_ready.blockSignals(True)
        self.hw_ready.setChecked(state.get("ready", True))
        if self.controller.cpu_type == "Zilog Z80":
            self.hw_ready.setText(
                "WAIT: Inactive" if self.hw_ready.isChecked() else "WAIT: Asserted"
            )
        else:
            self.hw_ready.setText("READY: High" if self.hw_ready.isChecked() else "READY: Low")
        self.hw_ready.blockSignals(False)
        self.hw_wait.blockSignals(True)
        self.hw_wait.setValue(state.get("wait_states", 0))
        self.hw_wait.blockSignals(False)
        self.hw_int_opcode.blockSignals(True)
        self.hw_int_opcode.setText(f"{state.get('interrupt_opcode', 5):02X}")
        self.hw_int_opcode.blockSignals(False)
        self.hw_interrupt.setEnabled(has_bus_controls)
        self.hw_ram.setEnabled(is_mcs4)
        self.hw_chip.setEnabled(is_mcs4)
        self.hw_rom_input.setEnabled(is_mcs4)
        self.hw_rom_chip.setEnabled(is_mcs4)
        if is_mcs4:
            self.hw_ram.blockSignals(True)
            self.hw_chip.blockSignals(True)
            self.hw_ram.clear()
            self.hw_ram.addItems([str(i) for i in range(state["ram_banks"])])
            self.hw_chip.clear()
            self.hw_chip.addItems([str(i) for i in range(4)])
            self.hw_ram.blockSignals(False)
            self.hw_chip.blockSignals(False)
            self._refresh_ram_chip()
        else:
            self.hw_ram_info.setPlainText(f"{self.controller.cpu_type}: no MCS-4 RAM chips")

    def _set_ready(self, value: bool) -> None:
        if (
            self.controller.cpu_type in self.controller.FLAT_CPUS
            or self.controller.cpu_type == "Intel 8008"
        ):
            self.controller.set_ready(value)
            if self.controller.cpu_type == "Zilog Z80":
                self.hw_ready.setText("WAIT: Inactive" if value else "WAIT: Asserted")
            else:
                self.hw_ready.setText("READY: High" if value else "READY: Low")

    def _set_wait_states(self, value: int) -> None:
        if (
            self.controller.cpu_type in self.controller.FLAT_CPUS
            or self.controller.cpu_type == "Intel 8008"
        ):
            self.controller.set_wait_states(value)

    def _set_interrupt_opcode(self) -> None:
        try:
            value = int(self.hw_int_opcode.text(), 16)
            self.controller.set_interrupt_opcode(value)
        except ValueError:
            self.refresh_hardware()

    def _request_interrupt(self) -> None:
        try:
            self.controller.request_interrupt()
            self.refresh()
        except ValueError as exc:
            self.status.setText(str(exc))

    def _refresh_ram_chip(self) -> None:
        if self.controller.cpu_type not in self.controller.MCS4_CPUS:
            return
        try:
            state = self.controller.ram_chip_state(
                self.hw_ram.currentIndex(), self.hw_chip.currentIndex()
            )
            lines = [f"Bank {state['bank']}, chip {state['chip']}", "Data:"]
            lines += [
                f"{i:X}: " + " ".join(f"{v:X}" for v in row) for i, row in enumerate(state["data"])
            ]
            lines.append("Status: " + " ".join(f"{v:X}" for v in state["status"]))
            lines.append(f"Port: {state['output']:X}")
            self.hw_ram_info.setPlainText("\n".join(lines))
        except ValueError:
            self.hw_ram_info.clear()

    def _set_rom_input(self) -> None:
        try:
            self.controller.set_rom_input(
                self.hw_rom_chip.value(), int(self.hw_rom_input.text(), 16)
            )
        except ValueError:
            self.hw_rom_input.setText("0")

    def refresh_trace(self) -> None:
        if self.controller.cpu_type in ("Intel 8080", "Intel 8085", "Zilog Z80"):
            rows = self.controller.last_bus_trace[-400:]
            self.trace.setColumnCount(9)
            ready_label = "WAIT" if self.controller.cpu_type == "Zilog Z80" else "READY"
            interrupt_label = "INT ACK" if self.controller.cpu_type == "Zilog Z80" else "INTA"
            self.trace.setHorizontalHeaderLabels(
                [
                    "State", "Cycle", "Type", "Address", "Data", "Signals",
                    ready_label, "WAIT", interrupt_label,
                ]
            )
            self.trace.setRowCount(len(rows))
            for row, event in enumerate(rows):
                address = event.get("address")
                data = event.get("data")
                if self.controller.cpu_type == "Zilog Z80":
                    ready_value = "Asserted" if event.get("wait") else "Inactive"
                elif event.get("ready") is None:
                    ready_value = ""
                else:
                    ready_value = "High" if event["ready"] else "Low"
                values = (
                    event.get("state"),
                    event.get("cycle"),
                    event.get("kind"),
                    "" if address is None else f"{address:04X}",
                    "" if data is None else f"{data:02X}",
                    " ".join(event.get("signals", ())),
                    ready_value,
                    "Yes" if event.get("wait") else "",
                    "Yes" if event.get("interrupt") else "",
                )
                for col, value in enumerate(values):
                    self.trace.setItem(row, col, QTableWidgetItem(str(value)))
            return

        bus_events = [e for e in self.controller.last_events if e.name == "cpu.8008.bus"]
        trace_events = [e for e in self.controller.last_events if e.name == "cpu.trace"]
        if self.controller.cpu_type == "Intel 8008" and bus_events:
            events = bus_events[-200:]
            self.trace.setColumnCount(7)
            self.trace.setHorizontalHeaderLabels(
                ["State", "Cycle", "Type", "Address", "Data", "Dir", "Interrupt"]
            )
            self.trace.setRowCount(len(events))
            for row, event in enumerate(events):
                p = event.payload
                values = (
                    p.get("state"), p.get("cycle"), p.get("cycle_type"), p.get("address"),
                    p.get("data"), p.get("direction"), p.get("interrupt"),
                )
                for col, value in enumerate(values):
                    self.trace.setItem(
                        row, col, QTableWidgetItem("" if value is None else str(value))
                    )
            return
        events = trace_events[-200:]
        self.trace.setColumnCount(5)
        self.trace.setHorizontalHeaderLabels(["CPU", "Address", "Opcode", "PC After", "Cycles"])
        self.trace.setRowCount(len(events))
        for row, event in enumerate(events):
            p = event.payload
            values = (
                p.get("cpu"), f"{p.get('address', 0):X}", f"{p.get('opcode', 0):02X}",
                f"{p.get('pc_after', 0):X}", p.get("cycles"),
            )
            for col, value in enumerate(values):
                self.trace.setItem(row, col, QTableWidgetItem("" if value is None else str(value)))


def main() -> int:
    """Launch the optional PyQt6 desktop frontend."""
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    return app.exec()
