# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import os

import pytest

pytest.importorskip("PyQt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication

from emulator.gui.controller import EmulatorController
from emulator.gui.main_window import MainWindow

SOURCE = {
    "Intel 4004": "LDM 5\nNOP\n",
    "Intel 4040": "LDM 5\nEIN\n",
    "Intel 8008": "LAI 42H\nHLT\n",
    "Intel 8080": "MVI A,42H\nHLT\n",
    "Intel 8085": "MVI A,42H\nRIM\nHLT\n",
    "Zilog Z80": "LD A,42H\nLD A,(IX+1)\nHALT\n",
}


def test_every_supported_cpu_can_be_selected_and_refreshed():
    _app = QApplication.instance() or QApplication([])  # keep the application alive
    window = MainWindow()
    for cpu_type in EmulatorController.CPU_TYPES:
        window.controller.configure_machine(cpu_type)
        window.controller.assemble_source(SOURCE[cpu_type])
        window.refresh_hardware()
        window._refresh_registers()
        assert window.controller.cpu_type == cpu_type
        rows = window.controller.disassembly(before=0, after=1)
        assert rows[0].address == 0
        window.controller.step()
    window.close()


def test_all_cpu_types_are_offered_in_the_machine_configuration_choices():
    assert EmulatorController.CPU_TYPES == (
        "Intel 4004",
        "Intel 4040",
        "Intel 8008",
        "Intel 8080",
        "Intel 8085",
        "Zilog Z80",
    )
