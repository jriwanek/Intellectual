# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.gui.controller import EmulatorController


@pytest.mark.parametrize(
    ("cpu_type", "source"),
    [
        ("Intel 8080", "NOP\n"),
        ("Intel 8085", "NOP\n"),
        ("Zilog Z80", "NOP\n"),
    ],
)
def test_flat_cpu_hardware_controls_and_trace(cpu_type, source):
    controller = EmulatorController(cpu_type)
    controller.assemble_source(source)
    controller.set_ready(False)
    controller.set_wait_states(2)
    controller.set_interrupt_opcode(0xCF)

    state = controller.hardware_state()
    assert state["ready"] is False
    assert state["wait_states"] == 2
    assert state["interrupt_opcode"] == 0xCF

    controller.trace_instruction()
    assert controller.last_bus_trace
    assert sum(event["wait"] for event in controller.last_bus_trace) == 3
    assert controller.machine.clock.total_cycles > 0


def test_z80_interrupt_request_uses_configured_vector_and_can_be_cleared():
    controller = EmulatorController("Zilog Z80")
    controller.set_interrupt_opcode(0xCF)
    controller.request_interrupt()

    assert controller.cpu.pending_int
    assert controller.cpu.int_vector == 0xCF
    assert controller.hardware_state()["interrupt_pending"]

    controller.clear_interrupt()
    assert not controller.cpu.pending_int
    assert controller.hardware_state()["interrupt_opcode"] == 0xCF


def test_8080_and_8085_interrupt_opcode_controls_feed_intr_request():
    for cpu_type in ("Intel 8080", "Intel 8085"):
        controller = EmulatorController(cpu_type)
        controller.set_interrupt_opcode(0xCF)
        controller.request_interrupt()
        assert controller.hardware_state()["interrupt_pending"]
        assert controller.cpu.interrupt_opcode == 0xCF


def test_qt_bus_trace_table_uses_tstate_columns_for_flat_cpus():
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    from emulator.gui.main_window import MainWindow

    _app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.controller.configure_machine("Intel 8080")
    window.controller.assemble_source("NOP\n")
    window.controller.trace_instruction()
    window.refresh_trace()

    assert window.trace.columnCount() == 9
    assert window.trace.rowCount() == 4
    assert window.trace.horizontalHeaderItem(0).text() == "State"
    assert window.trace.horizontalHeaderItem(8).text() == "INTA"
    window.close()


def test_z80_configured_wait_states_apply_to_each_instruction():
    controller = EmulatorController("Zilog Z80")
    controller.assemble_source("NOP\nNOP\n")
    controller.set_wait_states(2)

    controller.trace_instruction()
    first_waits = sum(event["wait"] for event in controller.last_bus_trace)
    controller.trace_instruction()
    second_waits = sum(event["wait"] for event in controller.last_bus_trace)

    assert first_waits == 2
    assert second_waits == 2
