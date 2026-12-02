# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Controller support for the Intel 8080, 8085 and Zilog Z80."""

import tempfile
from pathlib import Path

import pytest

from emulator.gui.controller import EmulatorController

FLAT = ("Intel 8080", "Intel 8085", "Zilog Z80")
FAMILIES = {"Intel 8080": "MCS-80", "Intel 8085": "MCS-85", "Zilog Z80": "Z80"}

LOAD_A = {  # source that loads 42H into A, adds 1, and halts
    "Intel 8080": "MVI A,42H\nADI 1\nHLT\n",
    "Intel 8085": "MVI A,42H\nADI 1\nHLT\n",
    "Zilog Z80": "LD A,42H\nADD A,1\nHALT\n",
}
CALL = {  # CALL SUB ; HLT ; SUB: NOP ; RET
    "Intel 8080": "CALL SUB\nHLT\nSUB: NOP\nRET\n",
    "Intel 8085": "CALL SUB\nHLT\nSUB: NOP\nRET\n",
    "Zilog Z80": "CALL SUB\nHALT\nSUB: NOP\nRET\n",
}
ECHO = {  # read the console, write it back
    "Intel 8080": "IN 0\nOUT 2\nHLT\n",
    "Intel 8085": "IN 0\nOUT 2\nHLT\n",
    "Zilog Z80": "IN A,(0)\nOUT (2),A\nHALT\n",
}
JUMP_TEXT = {"Intel 8080": "JMP TARGET", "Intel 8085": "JMP TARGET", "Zilog Z80": "JP TARGET"}


def test_controller_supports_the_flat_cpus():
    for name in FLAT:
        c = EmulatorController(name)
        assert c.cpu_type == name
        assert c.family == FAMILIES[name]
        assert c.address_mask == 0xFFFF
        assert len(c.program_memory) == 0x10000
        assert c.ram_banks == 0
    assert set(FLAT) <= set(EmulatorController.CPU_TYPES)


def test_assemble_load_and_run_a_program():
    for name in FLAT:
        c = EmulatorController(name)
        result = c.assemble_source(LOAD_A[name])
        assert result.symbols == {}
        assert c.cpu.pc == 0
        for _ in range(3):
            assert c.step()
        assert c.cpu.a == 0x43, name
        assert c.cpu.halted, name


def test_disassembly_follows_the_program_counter_and_uses_symbols():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source(f"START: {JUMP_TEXT[name]}\nNOP\nTARGET: NOP\n")
        rows = c.disassembly(before=0, after=2)
        assert rows[0].text == JUMP_TEXT[name], name
        assert rows[0].address == 0


def test_disassembly_shows_each_cpus_own_mnemonics():
    c = EmulatorController("Intel 8080")
    c.assemble_source("LXI H,1234H\nMOV A,M\n")
    assert [r.text for r in c.disassembly(before=0, after=1)] == ["LXI H,1234H", "MOV A,M"]
    c = EmulatorController("Zilog Z80")
    c.assemble_source("LD HL,1234H\nLD A,(IX+5)\n")
    assert [r.text for r in c.disassembly(before=0, after=1)] == ["LD HL,1234H", "LD A,(IX+5)"]
    c = EmulatorController("Intel 8085")
    c.assemble_source("RIM\nSIM\n")
    assert [r.text for r in c.disassembly(before=0, after=1)] == ["RIM", "SIM"]


def test_step_over_skips_a_call_and_step_out_returns_from_it():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source(CALL[name])
        c.set_register("SP", 0x2000)
        executed = c.step_over(max_instructions=20)
        assert executed >= 3, name
        assert c.cpu.pc == 3, name
        assert c.cpu.sp == 0x2000, name
        c.cpu.pc = 0
        c.machine.step()  # into the subroutine
        assert c.cpu.pc == 4 and c.cpu.sp == 0x1FFE
        assert c.step_out(max_instructions=20) >= 1
        assert c.cpu.pc == 3 and c.cpu.sp == 0x2000


def test_run_to_cursor_reaches_the_target():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source("NOP\nNOP\nNOP\nNOP\n")
        assert c.run_to_cursor(3, max_instructions=10) == 3
        assert c.cpu.pc == 3


def test_register_editing():
    c = EmulatorController("Intel 8080")
    for name, value, attribute in (("PC", 0x1234, "pc"), ("A", 0xAB, "a"), ("H", 0x12, "h")):
        c.set_register(name, value)
        assert getattr(c.cpu, attribute) == value
    c.set_register("CY", 1)
    c.set_register("Z", 1)
    assert c.cpu.carry == 1 and c.cpu.zero == 1
    c = EmulatorController("Intel 8085")
    c.set_register("SP", 0xBEEF)
    c.set_register("SID", 1)
    assert c.cpu.sp == 0xBEEF and c.cpu.sid == 1
    with pytest.raises(ValueError, match="not editable"):
        c.set_register("RST5.5", 1)
    c = EmulatorController("Zilog Z80")
    for name, value, attribute in (
        ("A", 0x12, "a"),
        ("A'", 0x34, "a2"),
        ("IX", 0xBEEF, "ix"),
        ("IY", 0x1234, "iy"),
        ("I", 0x56, "i"),
        ("IM", 2, "im"),
    ):
        c.set_register(name, value)
        assert getattr(c.cpu, attribute) == value
    c.set_register("IFF1", 1)
    assert c.cpu.iff1 is True


def test_register_editing_rejects_overflow_and_unknown_registers():
    for name in FLAT:
        c = EmulatorController(name)
        with pytest.raises(ValueError):
            c.set_register("A", 0x100)
        with pytest.raises(ValueError, match="unknown register"):
            c.set_register("NOPE", 1)


def test_the_serial_console_is_mapped_to_io_ports():
    for name in FLAT:
        c = EmulatorController(name)
        c.serial_receive("A")
        assert c.machine.io.read(0) == ord("A")
        c.machine.io.write(2, ord("B"))
        assert c.serial_output() == "B"
        assert c.serial_state()["endpoint_type"] == "io_port"


def test_a_program_can_echo_the_console_input():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source(ECHO[name])
        c.serial_receive("Q")
        for _ in range(3):
            c.step()
        assert c.serial_output() == "Q", name


def test_serial_ports_can_be_reconfigured():
    for name in FLAT:
        c = EmulatorController(name)
        c.configure_serial(input_port=4, output_port=5, reader_control_port=6)
        c.serial_receive("Z")
        assert c.machine.io.read(4) == ord("Z")
        c.machine.io.write(5, ord("Y"))
        assert c.serial_output() == "Y"
        with pytest.raises(KeyError):
            c.machine.io.read(0)  # the old port is no longer mapped


def test_hardware_state_reports_the_family():
    for name in FLAT:
        state = EmulatorController(name).hardware_state()
        assert state["family"] == FAMILIES[name]
        assert state["ram_size"] == 0x10000
        assert state["halted"] is False


def test_interrupt_requests_are_available_on_the_8080_8085_and_z80():
    for name in ("Intel 8080", "Intel 8085", "Zilog Z80"):
        c = EmulatorController(name)
        c.set_interrupt_opcode(0xCF)
        c.request_interrupt()
        assert c.hardware_state()["interrupt_pending"]


def test_ram_chip_inspection_is_limited_to_the_mcs4():
    for name in FLAT:
        with pytest.raises(ValueError, match="4004/4040"):
            EmulatorController(name).ram_chip_state(0, 0)


def test_machine_configuration_recreates_the_machine_with_the_requested_clock():
    c = EmulatorController("Intel 8008")
    c.configure_machine("Zilog Z80", clock_hz=4_000_000)
    assert c.cpu_type == "Zilog Z80"
    assert c.clock_hz == 4_000_000 and c.ram_banks == 0
    assert c.machine.clock.frequency_hz == 4_000_000
    c.configure_machine("Intel 8085", clock_hz=3_000_000)
    assert c.cpu_type == "Intel 8085" and c.machine.clock.frequency_hz == 3_000_000


def test_unified_trace_is_available():
    for name in FLAT:
        c = EmulatorController(name)
        c.program_memory[0] = 0x00  # NOP on all three
        c.trace_instruction()
        events = [e for e in c.last_events if e.name == "cpu.trace"]
        assert events, name
        assert events[-1].payload["cpu"] == name
        assert events[-1].payload["address"] == 0
        assert events[-1].payload["opcode"] == 0


def test_project_round_trip_preserves_the_program_and_state():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source(LOAD_A[name])
        c.step()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "test.reproj"
            c.save_project(path)
            restored = EmulatorController("Intel 4004")
            restored.load_project(path)
        assert restored.cpu_type == name
        assert bytes(restored.program_memory[:5]) == bytes(c.program_memory[:5])
        assert restored.cpu.pc == c.cpu.pc and restored.cpu.a == 0x42, name


def test_state_save_and_load_restores_the_cpu():
    for name in FLAT:
        c = EmulatorController(name)
        c.assemble_source(LOAD_A[name])
        c.step()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            c.save_state(path)
            c.cpu.a = 0
            c.cpu.pc = 0
            c.load_state(path)
        assert c.cpu.a == 0x42 and c.cpu.pc == 2, name


def test_serial_console_exposes_model_specific_fractional_and_buffered_rates():
    c = EmulatorController("Intel 8008")
    c.configure_serial(model="ASR-32", baud_rate=49.5)
    assert c.serial_state()["baud"] == 49.5
    assert 49.5 in c.serial_state()["baud_rates"]

    c.configure_serial(model="Model 43 BSR", baud_rate=1800)
    state = c.serial_state()
    assert state["model"] == "Model 43 BSR"
    assert state["baud"] == 1800
    assert state["baud_rates"] == (110, 200, 300, 600, 1200, 1800, 2400)
    assert state["reader"] is False
    assert state["punch"] is False
