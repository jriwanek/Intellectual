# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.serial import ASR33SerialConsole


def test_asr33_console_uses_historical_sim8_ports_and_110_baud():
    console = ASR33SerialConsole()
    assert console.BAUD_RATE == 110
    assert console.input_port == 0
    assert console.output_port == 2
    assert console.reader_control_port == 3
    assert round(console.timing_ms_per_character, 2) == 100.0


def test_asr33_console_input_uppercases_and_converts_newline_to_cr():
    console = ASR33SerialConsole()
    console.receive_text("a\n")
    assert console.read_port(1) & 1
    assert console.read_port(0) == ord("A")
    assert console.read_port(0) == 13


def test_asr33_console_output_queue_and_newline_modes():
    console = ASR33SerialConsole()
    console.write_port(2, 0xC1)
    assert console.take_output() == b"A"
    console.output_newline = "crlf"
    console.write_port(2, 13)
    assert console.take_output() == b"\r\n"


def test_asr33_reader_control():
    console = ASR33SerialConsole()
    console.write_port(3, 1)
    assert console.reader_enabled
    console.write_port(3, 0)
    assert not console.reader_enabled


def test_asr33_console_state_round_trip():
    console = ASR33SerialConsole()
    console.input_port = 7
    console.output_port = 9
    console.reader_control_port = 10
    console.uppercase = False
    console.output_newline = "lf"
    console.receive_text("a")
    state = console.save_state()
    other = ASR33SerialConsole()
    other.load_state(state)
    assert other.input_port == 7
    assert other.output_port == 9
    assert other.reader_control_port == 10
    assert other.uppercase is False
    assert other.output_newline == "lf"
    assert other.read_port(7) == ord("a")


def test_asr33_console_reset_clears_queues_and_reader_state():
    console = ASR33SerialConsole()
    console.receive_text("HELLO")
    console.write_port(2, ord("X"))
    console.write_port(3, 1)
    console.reset()
    assert console.pending_input() == 0
    assert console.pending_output() == 0
    assert console.reader_enabled is False


def test_mcs4_serial_adapter_transfers_two_nibbles_per_byte():
    from emulator.devices.serial import MCS4SerialAdapter

    console = ASR33SerialConsole()
    adapter = MCS4SerialAdapter(console)
    console.receive_text("A")
    assert adapter.read_nibble(0) == 0x1
    assert adapter.read_nibble(0) == 0x4
    adapter.write_nibble(2, 0x2)
    assert console.pending_output() == 0
    adapter.write_nibble(2, 0x4)
    assert console.take_output() == b"B"


def test_mcs4_serial_adapter_reader_control_and_state():
    from emulator.devices.serial import MCS4SerialAdapter

    console = ASR33SerialConsole()
    adapter = MCS4SerialAdapter(console)
    adapter.write_reader_control(3, 1)
    assert console.reader_enabled
    adapter.write_nibble(2, 0x5)
    state = adapter.save_state()
    other = MCS4SerialAdapter(console)
    other.load_state(state)
    assert other.output_nibble_pending == 0x5


def test_paper_tape_reader_runs_at_ten_characters_per_second():
    from emulator.devices.tape import PaperTapeReaderPunch

    console = ASR33SerialConsole()
    tape = PaperTapeReaderPunch(console, clock_hz=100)
    tape.load_reader(b"ABC")
    console.reader_enabled = True
    tape.tick(9)
    assert console.pending_input() == 0
    tape.tick(1)
    assert console.read_port(console.input_port) == ord("A")
    tape.tick(10)
    assert console.read_port(console.input_port) == ord("B")
    assert tape.reader_remaining == 1


def test_paper_tape_reader_control_can_be_driven_by_serial_endpoint():
    from emulator.devices.tape import PaperTapeReaderPunch

    console = ASR33SerialConsole()
    tape = PaperTapeReaderPunch(console, clock_hz=100)
    tape.load_reader(b"Z")
    console.write_port(console.reader_control_port, 1)
    tape.tick(10)
    assert console.read_port(console.input_port) == ord("Z")
    assert tape.reader_eof


def test_paper_tape_punch_captures_transmitted_bytes():
    from emulator.devices.tape import PaperTapeReaderPunch

    console = ASR33SerialConsole()
    tape = PaperTapeReaderPunch(console, clock_hz=100)
    tape.set_punch_enabled(True)
    console.write_port(console.output_port, ord("A"))
    console.write_port(console.output_port, ord("B"))
    assert bytes(tape.punched_tape) == b"AB"


def test_paper_tape_state_round_trip():
    from emulator.devices.tape import PaperTapeReaderPunch

    console = ASR33SerialConsole()
    tape = PaperTapeReaderPunch(console, clock_hz=100)
    tape.load_reader(b"XYZ")
    tape.set_punch_enabled(True)
    console.write_port(console.output_port, ord("Q"))
    state = tape.save_state()
    other = PaperTapeReaderPunch(console, clock_hz=200)
    other.load_state(state)
    assert bytes(other.reader_tape) == b"XYZ"
    assert other.reader_position == 0
    assert bytes(other.punched_tape) == b"Q"
    assert other.punch_enabled


def test_paper_tape_controller_load_start_and_punch(tmp_path):
    from emulator.gui.controller import EmulatorController

    controller = EmulatorController("Intel 4004")
    source = tmp_path / "reader.tap"
    source.write_bytes(b"HI")
    assert controller.load_paper_tape(source) == 2
    controller.start_paper_tape_reader()
    assert controller.paper_tape.reader_running
    controller.machine.tick(controller.paper_tape.cycles_per_character)
    assert controller.serial.pending_input() == 1
    controller.set_paper_tape_punch(True)
    controller.serial.write_port(controller.serial.output_port, ord("X"))
    assert bytes(controller.paper_tape.punched_tape) == b"X"


def test_paper_tape_is_a_machine_device_and_advances_on_instruction_step():
    from emulator.gui.controller import EmulatorController

    controller = EmulatorController("Intel 4040")
    controller.paper_tape.load_reader(b"A")
    controller.paper_tape.start_reader()
    controller.program_memory[0] = 0x00
    controller.step()
    assert controller.machine.clock.total_cycles > 0
    assert controller.paper_tape.reader_position == 0
