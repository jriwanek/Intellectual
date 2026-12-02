# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import tempfile
from pathlib import Path

from emulator.gui.controller import EmulatorController


def test_controller_supports_all_three_cpus():
    for name, width, size in (
        ("Intel 4004", 12, 4096),
        ("Intel 4040", 13, 8192),
        ("Intel 8008", 14, 16384),
    ):
        c = EmulatorController(name)
        assert c.address_mask == (1 << width) - 1
        assert len(c.program_memory) == size
        assert c.cpu.name == name


def test_4004_load_and_step():
    c = EmulatorController("Intel 4004")
    c.load_binary_bytes = None
    c.program_memory[0] = 0xD5  # LDM 5
    assert c.cpu.accumulator == 0
    assert c.step()
    assert c.cpu.accumulator == 5


def test_4040_load_and_step():
    c = EmulatorController("Intel 4040")
    c.program_memory[0] = 0xD7
    assert c.step()
    assert c.cpu.accumulator == 7


def test_controller_binary_load_respects_cpu_address_space():
    c = EmulatorController("Intel 4004")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "program.bin"
        path.write_bytes(b"\xd1\xd2")
        assert c.load_binary(path, 0x100) == 2
    assert c.program_memory[0x100:0x102] == b"\xd1\xd2"
    assert c.cpu.pc == 0x100


def test_controller_saves_only_the_loaded_binary_image(tmp_path: Path):
    controller = EmulatorController("Intel 8008")
    source = tmp_path / "source.bin"
    target = tmp_path / "saved.bin"
    source.write_bytes(b"\x11\x22\x33")
    controller.program_memory[0x20:0x24] = b"\xAA\xAA\xAA\xAA"

    assert controller.load_binary(source, 0x21) == 3
    assert controller.program_size == 3
    assert controller.save_binary(target) == 3
    assert target.read_bytes() == b"\x11\x22\x33"


def test_controller_saves_assembled_source_as_binary(tmp_path: Path):
    controller = EmulatorController("Intel 8008")
    target = tmp_path / "assembled.bin"
    result = controller.assemble_source("START: LAI 42H\n       HLT\n")

    assert controller.save_binary(target) == len(result.program)
    assert target.read_bytes() == result.program


def test_save_punched_tape_uses_loaded_program_when_punch_buffer_is_empty(
    tmp_path: Path,
):
    controller = EmulatorController("Intel 8008")
    source = tmp_path / "source.bin"
    target = tmp_path / "program.tap"
    source.write_bytes(b"\x01\x02\x03")
    controller.load_binary(source, 0x100)

    assert controller.save_punched_tape(target) == 3
    assert target.read_bytes() == b"\x01\x02\x03"


def test_save_punched_tape_prefers_actual_punch_output(tmp_path: Path):
    controller = EmulatorController("Intel 8008")
    controller.assemble_source("LAI 42H\n")
    controller.paper_tape.punched_tape.extend(b"TTY")
    target = tmp_path / "punched.tap"

    assert controller.save_punched_tape(target) == 3
    assert target.read_bytes() == b"TTY"


def test_4004_save_load_restores_program_and_cpu():
    c = EmulatorController("Intel 4004")
    c.program_memory[0] = 0xD9
    c.step()
    state = c.machine.save_state()
    c.program_memory[0] = 0
    c.cpu.accumulator = 0
    c.machine.load_state(state)
    assert c.program_memory[0] == 0xD9
    assert c.cpu.accumulator == 9


def test_4040_has_extended_registers_visible_to_debugger():
    c = EmulatorController("Intel 4040")
    names = [r.name for r in c.cpu.registers()]
    assert "PC" in names and "A" in names
    assert any(name.startswith("R") for name in names)


def test_8008_hardware_controls_are_exposed():
    c = EmulatorController("Intel 8008")
    state = c.hardware_state()
    assert state["family"] == "MCS-8"
    c.set_ready(False)
    c.set_wait_states(3)
    c.set_interrupt_opcode(0x3F)
    state = c.hardware_state()
    assert state["ready"] is False
    assert state["wait_states"] == 3
    assert state["interrupt_opcode"] == 0x3F


def test_8008_interrupt_request_is_exposed():
    c = EmulatorController("Intel 8008")
    assert c.hardware_state()["interrupt_pending"] is False
    c.request_interrupt()
    assert c.hardware_state()["interrupt_pending"] is True


def test_4004_ram_chip_and_rom_input_are_editable():
    c = EmulatorController("Intel 4004")
    c.set_rom_input(2, 0xA)
    assert c.hardware_state()["rom_inputs"][2] == 0xA
    state = c.ram_chip_state(0, 0)
    assert len(state["data"]) == 4
    assert all(len(row) == 16 for row in state["data"])


def test_4040_hardware_state_exposes_banks_and_interrupt():
    c = EmulatorController("Intel 4040")
    state = c.hardware_state()
    assert state["family"] == "MCS-40"
    assert state["ram_banks"] == 1
    assert state["rom_bank"] == 0
    assert state["register_bank"] == 0
    assert state["interrupt_enabled"] is False


def test_controller_register_editing_supports_all_cpu_families():
    c = EmulatorController("Intel 4004")
    c.set_register("A", 0xA)
    c.set_register("PC", 0xABC)
    c.set_register("R3", 0x5)
    assert c.cpu.accumulator == 0xA and c.cpu.pc == 0xABC and c.cpu.register_values[3] == 0x5

    c = EmulatorController("Intel 4040")
    c.set_register("A", 0xB)
    c.set_register("PC", 0x123)
    c.set_register("R2", 0xC)
    c.set_register("IE", 1)
    c.set_register("ROMBANK", 1)
    assert c.cpu.accumulator == 0xB and c.cpu.pc == 0x123 and c.cpu.register_values[2] == 0xC
    assert c.cpu.interrupt_enabled and c.cpu.rom_bank == 1

    c = EmulatorController("Intel 8008")
    c.set_register("A", 0xAB)
    c.set_register("PC", 0x3456)
    c.set_register("Z", 1)
    assert c.cpu.accumulator == 0xAB and c.cpu.pc == 0x3456 and c.cpu.zero == 1


def test_controller_register_editing_rejects_overflow_and_unknown_register():
    c = EmulatorController("Intel 4004")
    import pytest

    with pytest.raises(ValueError):
        c.set_register("A", 0x10)
    with pytest.raises(ValueError):
        c.set_register("NOPE", 0)


def test_machine_configuration_recreates_4004_with_requested_ram_and_clock():
    c = EmulatorController("Intel 4004")
    c.configure_machine("Intel 4004", ram_banks=4, clock_hz=750_000)
    assert c.ram_banks == 4
    assert c.clock_hz == 750_000
    assert len(c.machine.mcs4_bus.ram) == 4
    assert c.machine.clock.total_cycles == 0


def test_machine_configuration_supports_4040_and_8008():
    c = EmulatorController("Intel 4004")
    c.configure_machine("Intel 4040", ram_banks=8, clock_hz=1_000_000)
    assert c.cpu_type == "Intel 4040"
    assert len(c.machine.mcs40_bus.ram) == 8
    c.configure_machine("Intel 8008", clock_hz=2_000_000)
    assert c.cpu_type == "Intel 8008"
    assert c.clock_hz == 2_000_000
    assert c.machine.clock.total_cycles == 0


def test_machine_configuration_rejects_invalid_values():
    c = EmulatorController("Intel 4004")
    import pytest

    with pytest.raises(ValueError):
        c.configure_machine("Intel 4004", ram_banks=0)
    with pytest.raises(ValueError):
        c.configure_machine("Intel 4040", ram_banks=9)
    with pytest.raises(ValueError):
        c.configure_machine("Intel 8008", clock_hz=0)


def test_project_round_trip_preserves_configuration_program_and_state():

    c = EmulatorController("Intel 4040")
    c.configure_machine("Intel 4040", ram_banks=3, clock_hz=750_000)
    c.program_memory[0:2] = b"\xd9\xda"
    c.cpu.pc = 1
    c.cpu.accumulator = 0xA
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "test.reproj"
        c.program_path = str(Path(td) / "demo.bin")
        c.load_address = 0
        c.save_project(path)
        restored = EmulatorController("Intel 8008")
        restored.load_project(path)
        assert restored.cpu_type == "Intel 4040"
        assert restored.ram_banks == 3 and restored.clock_hz == 750_000
        assert bytes(restored.program_memory[:2]) == b"\xd9\xda"
        assert restored.cpu.pc == 1 and restored.cpu.accumulator == 0xA
        assert restored.program_path == c.program_path


def test_project_file_rejects_wrong_format_and_version():
    import json
    import zipfile

    import pytest

    from emulator.gui.session import ProjectFile

    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "bad.reproj"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("project.json", json.dumps({"format": "other", "version": 1}))
            archive.writestr("state.pkl", b"x")
        with pytest.raises(ValueError):
            ProjectFile.load(path)


def test_recent_projects_deduplicates_and_limits_entries():
    from emulator.gui.session import RecentProjects

    recent = RecentProjects(2)
    recent.add("a.reproj")
    recent.add("b.reproj")
    recent.add("a.reproj")
    assert len(recent.paths) == 2
    assert recent.paths[0].endswith("a.reproj")


def test_controller_tracks_assembled_source_addresses_and_lines():
    controller = EmulatorController("Intel 8008")
    result = controller.assemble_source("START: LAI 42H\n       JMP START\n")
    assert result.lines[0].line == 1
    assert controller.source_address_for_line(1) == 0
    assert controller.source_address_for_line(2) == 2
    assert controller.source_line_for_address(0) == 1
    assert controller.source_line_for_address(1) == 1
    assert controller.source_line_for_address(2) == 2
    assert controller.source_breakpoint(2) == 2


def test_controller_clears_source_map_when_binary_is_loaded(tmp_path: Path):
    controller = EmulatorController("Intel 8008")
    controller.assemble_source("START: LAI 00H\n")
    binary = tmp_path / "program.bin"
    binary.write_bytes(b"\x00")
    controller.load_binary(binary, 0)
    assert controller.source_line_for_address(0) is None
    assert controller.source_address_for_line(1) is None


def test_controller_disassembly_uses_assembled_symbols_for_8008():
    c = EmulatorController("Intel 8008")
    c.assemble_source("START: JMP TARGET\n       HLT\nTARGET: HLT\n")
    rows = c.disassembly(before=0, after=0)
    assert rows[0].text == "JMP TARGET"


def test_controller_disassembly_uses_assembled_symbols_for_4004():
    c = EmulatorController("Intel 4004")
    c.assemble_source("START: JUN TARGET\nTARGET: NOP\n")
    rows = c.disassembly(before=0, after=0)
    assert rows[0].text == "JUN TARGET"


def test_navigation_resolves_address_symbol_and_source_line():
    c = EmulatorController("Intel 8008")
    c.assemble_source("ORG 0100H\nTARGET: LAI 0xAA\nJMP TARGET\n")
    assert c.resolve_navigation("0101", "address").address == 0x101
    target = c.resolve_navigation("TARGET", "symbol")
    assert target.address == 0x100 and target.symbol == "TARGET"
    line = c.resolve_navigation("3", "line")
    assert line.address == 0x102 and line.source_line == 3


def test_navigation_rejects_invalid_targets():
    c = EmulatorController("Intel 4004")
    import pytest

    with pytest.raises(ValueError):
        c.resolve_navigation("ZZ", "address")
    with pytest.raises(ValueError):
        c.resolve_navigation("999", "line")
    with pytest.raises(ValueError):
        c.resolve_navigation("NOPE", "symbol")


def test_navigation_to_updates_pc_and_clears_breakpoint_stop():
    c = EmulatorController("Intel 4040")
    target = c.resolve_navigation("0123", "address")
    c.last_breakpoint = 0x10
    c.navigate_to(target)
    assert c.cpu.pc == 0x123 and c.last_breakpoint is None


def test_8008_serial_console_is_mapped_to_io_ports():
    c = EmulatorController("Intel 8008")
    c.serial_receive("A")
    assert c.machine.mcs8_bus.read_port(0) == ord("A")
    c.machine.mcs8_bus.write_port(2, ord("B"))
    assert c.serial_output() == "B"


def test_serial_console_port_mapping_and_settings_are_configurable():
    c = EmulatorController("Intel 8008")
    c.configure_serial(
        input_port=5,
        output_port=6,
        reader_control_port=7,
        uppercase=False,
        output_newline="crlf",
        pacing=False,
    )
    assert c.serial_state()["input_port"] == 5
    assert c.serial_state()["output_port"] == 6
    assert c.serial_state()["reader_control_port"] == 7
    c.serial_receive("a")
    assert c.machine.mcs8_bus.read_port(5) == ord("a")
    c.machine.mcs8_bus.write_port(6, 13)
    assert c.serial_output() == "\r\n"


def test_serial_console_is_reset_when_cpu_changes():
    c = EmulatorController("Intel 8008")
    c.serial_receive("A")
    c.select_cpu("Intel 4004")
    assert c.serial_state()["rx_pending"] == 0


def test_unified_trace_is_available_for_4004_and_4040():
    for cpu_type in ("Intel 4004", "Intel 4040"):
        c = EmulatorController(cpu_type)
        c.program_memory[0] = 0xD5
        c.trace_instruction()
        events = [e for e in c.last_events if e.name == "cpu.trace"]
        assert events
        assert events[-1].payload["cpu"] == cpu_type
        assert events[-1].payload["address"] == 0
        assert events[-1].payload["opcode"] == 0xD5


def test_unified_trace_is_available_for_8008():
    c = EmulatorController("Intel 8008")
    c.program_memory[0] = 0x76
    c.trace_instruction()
    events = [e for e in c.last_events if e.name == "cpu.trace"]
    assert events
    assert events[-1].payload["cpu"] == "Intel 8008"
    assert events[-1].payload["address"] == 0
    assert events[-1].payload["opcode"] == 0x76


def test_unified_trace_publishes_instruction_event_for_8008():
    c = EmulatorController("Intel 8008")
    events = []
    c.machine.events.subscribe("cpu.trace", events.append)
    c.program_memory[0] = 0xC0  # NOP
    c.trace_instruction()
    assert events
    payload = events[-1].payload
    assert payload["cpu"] == "Intel 8008"
    assert payload["address"] == 0
    assert payload["opcode"] == 0xC0
    assert payload["pc_after"] == 1
    assert payload["cycles"] > 0


def test_serial_settings_are_preserved_by_standalone_state():

    c = EmulatorController("Intel 8008")
    c.configure_serial(
        input_port=4, output_port=6, reader_control_port=7, uppercase=False, output_newline="lf"
    )
    c.serial_receive("a")
    state = c.serial.save_state()
    other = EmulatorController("Intel 8008")
    other.serial.load_state(state)
    other.configure_serial()
    assert other.serial_state()["input_port"] == 4
    assert other.serial_state()["output_port"] == 6
    assert other.serial_state()["uppercase"] is False
    assert other.machine.mcs8_bus.read_port(4) == ord("a")


def test_4004_serial_adapter_uses_rom_io_chip_endpoints():
    from emulator.gui.controller import EmulatorController

    controller = EmulatorController("Intel 4004")
    assert controller.serial_state()["endpoint_type"] == "mcs4_rom_io_chip"
    controller.serial_receive("A")
    bus = controller.machine.mcs4_bus
    assert bus.read_rom_io(controller.serial.input_port) == 0x1
    assert bus.read_rom_io(controller.serial.input_port) == 0x4
    bus.write_rom_io(controller.serial.output_port, 0x2)
    bus.write_rom_io(controller.serial.output_port, 0x4)
    assert controller.serial_output() == "B"


def test_4040_serial_adapter_uses_rom_io_chip_endpoints():
    from emulator.gui.controller import EmulatorController

    controller = EmulatorController("Intel 4040")
    controller.serial_receive("Z")
    bus = controller.machine.mcs40_bus
    assert bus.read_rom_io(controller.serial.input_port) == 0xA
    assert bus.read_rom_io(controller.serial.input_port) == 0x5
    bus.write_rom_io(controller.serial.output_port, 0xB)
    bus.write_rom_io(controller.serial.output_port, 0x5)
    assert controller.serial_output() == "["


def test_mcs4_serial_configuration_requires_distinct_endpoints():
    from emulator.gui.controller import EmulatorController

    controller = EmulatorController("Intel 4004")
    try:
        controller.configure_serial(input_port=1, output_port=1, reader_control_port=2)
    except ValueError as exc:
        assert "differ" in str(exc)
    else:
        raise AssertionError("expected endpoint collision to be rejected")


def test_mcs4_trace_instruction_advances_machine_clock():
    controller = EmulatorController("Intel 4040")
    controller.program_memory[0] = 0x00
    before = controller.machine.clock.total_cycles
    controller.trace_instruction()
    assert controller.machine.clock.total_cycles - before == 8
    assert controller.machine.last_timing.total_cycles == 8


def test_controller_run_to_cursor_reaches_target():
    c = EmulatorController("Intel 8008")
    c.program_memory[0:3] = bytes((0x06, 0x42, 0x07))  # LAI 42 / RET
    assert c.run_to_cursor(2, max_instructions=10) == 1
    assert c.cpu.pc == 2


def test_8008_step_over_skips_call_body():
    c = EmulatorController("Intel 8008")
    # CAL 0004; HLT; HLT; LAI 55; RET
    c.program_memory[0:7] = bytes((0x46, 0x04, 0x00, 0x07, 0x06, 0x55, 0x07))
    executed = c.step_over(max_instructions=20)
    assert executed >= 2
    assert c.cpu.pc == 3


def test_step_out_returns_from_8008_call_stack():
    c = EmulatorController("Intel 8008")
    c.program_memory[0:7] = bytes((0x46, 0x04, 0x00, 0x07, 0x06, 0x55, 0x07))
    c.machine.step()
    assert c.cpu.stack_depth == 1
    executed = c.step_out(max_instructions=20)
    assert executed >= 1
    assert c.cpu.stack_depth == 0
    assert c.cpu.pc == 3


def test_controller_disassembly_shows_4040_extension_instructions():
    c = EmulatorController("Intel 4040")
    c.assemble_source("EIN\nHLT\nRPM\nNOP\n")
    rows = c.disassembly(before=0, after=3)
    assert [row.text for row in rows] == ["EIN", "HLT", "RPM", "NOP"]


def test_controller_disassembly_resolves_page_relative_branch_symbols_for_4004():
    c = EmulatorController("Intel 4004")
    c.program_memory[0x120] = 0x14
    c.program_memory[0x121] = 0x40
    c.symbols["LOOP"] = 0x140
    c.cpu.pc = 0x120
    assert c.disassembly(before=0, after=0)[0].text == "JCN 4,LOOP"
