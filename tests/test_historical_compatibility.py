# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Historical/reference-program compatibility tests.

The programs in this module are intentionally small.  They exercise complete
instruction sequences taken from period Intel documentation/examples rather
than testing individual opcodes in isolation.
"""

from emulator.cpu.intel4004 import Intel4004
from emulator.cpu.intel4040 import Intel4040
from emulator.cpu.intel8008 import Intel8008
from emulator.devices.cassette import CassetteDrive
from emulator.devices.mcs4 import MCS4Bus
from emulator.devices.mcs8 import MCS8Bus
from emulator.devices.mcs40 import MCS40Bus
from emulator.devices.serial import ASR33SerialConsole
from emulator.devices.tape import PaperTapeReaderPunch


def test_4004_historical_bcd_addition_reference_program():
    """Intel/MCS-4 style BCD addition: 8 + 7 -> 15."""
    # FIM R0R1,78H; FIM R2R3,00H; LD R0; ADD R1; DAA;
    # XCH R2; TCC; XCH R3; JUN $.
    program = bytes(
        [
            0x20,
            0x78,
            0x22,
            0x00,
            0xA0,
            0x81,
            0xFB,
            0xB2,
            0xF7,
            0xB3,
            0x40,
            0x0A,
        ]
    )
    bus = MCS4Bus(program)
    cpu = Intel4004(bus)

    for _ in range(8):
        cpu.step()

    assert cpu.register_values[2] == 5
    assert cpu.register_values[3] == 1
    assert cpu.carry == 0
    assert cpu.pc == 10


def test_4040_interrupt_save_restore_reference_sequence():
    """Exercise the documented 4040 interrupt save/restore idiom."""
    bus = MCS40Bus()
    # Interrupt vector at address 003: SB1, XCH 7, LCR, RAL, XCH 6.
    bus.program[3:8] = bytes([0x0B, 0xB7, 0x03, 0xF5, 0xB6])
    # Restore sequence: XCH 6, RAR, DCL, XCH 7, BBS.
    bus.program[8:13] = bytes([0xB6, 0xF6, 0xFD, 0xB7, 0x02])

    cpu = Intel4040(bus)
    cpu.pc = 0x684
    cpu.state.src = 0xB2
    cpu.state.dcl = 5
    cpu.accumulator = 0xA
    cpu.carry = 1
    cpu.register_values[7] = 0x3
    cpu._command_register = 0x5
    cpu._execute(0x0C)  # EIN

    cpu.request_interrupt()
    cpu.step()  # accept interrupt; vector is 003
    for _ in range(5):
        cpu.step()

    assert cpu.register_bank == 1
    assert cpu._interrupt_active
    assert cpu._bank1_low[7] == 0xA

    for _ in range(5):
        cpu.step()

    assert cpu.pc == 0x684
    assert cpu.register_bank == 0
    assert cpu.state.src == 0xB2
    assert cpu.register_values[7] == 0x3
    assert cpu._interrupt_active is False
    assert cpu.interrupt_enabled


def test_8008_historical_memory_search_reference_program():
    """Intel 8008 manual Appendix III search-for-period routine."""
    bus = MCS8Bus()
    # Program is the compact form of the manual's search routine.  The
    # original listing uses octal addresses: 0200..0217 for the data range.
    code = bytes(
        [
            0x36,
            0x80,  # LLI 200(octal)
            0x2E,
            0x00,  # LHI 0
            0xC7,  # LAM
            0x3C,
            0x2E,  # CPI '.'
            0x68,
            0x77,
            0x00,  # JTZ FOUND
            0x46,
            0x3C,
            0x00,  # CAL INCR
            0xC6,  # LAL
            0x3C,
            0x90,  # CPI 220(octal)
            0x48,
            0x68,
            0x00,  # JFZ LOOP
            0x07,  # FOUND: RET
        ]
    )
    bus.program[0x100 : 0x100 + len(code)] = code
    bus.program[0x3C:0x40] = bytes([0x30, 0x0B, 0x28, 0x07])
    # Put the period at the first scanned character (0200 octal = 0080h).
    bus.program[0x80] = ord(".")

    cpu = Intel8008(bus)
    cpu.pc = 0x100
    for _ in range(5):
        cpu.step()

    # JTZ enters FOUND at the documented routine return point.
    assert cpu.pc == 0x77
    assert cpu.stack_depth == 0


def test_8008_reference_io_sequence():
    """Reference-style MCS-8 terminal transfer using INP 0 / OUT 10 with SIM8 terminal mapping."""
    bus = MCS8Bus()
    console = ASR33SerialConsole()
    bus.attach_port_device(0, read=console.read_port)
    bus.attach_port_device(
        10, write=lambda _port, value: console.write_port(console.output_port, value)
    )
    console.receive_text("A")
    bus.program[:4] = bytes(
        [0x41, 0x55, 0x00, 0x00]
    )  # INP 0; OUT 10; terminal maps it to SIM8 DATA OUT

    cpu = Intel8008(bus)
    cpu.step()
    cpu.step()

    assert console.take_output() == b"A"


def test_paper_tape_reference_io_path():
    """ASR-33-style reader/punch path remains byte exact."""
    console = ASR33SerialConsole()
    tape = PaperTapeReaderPunch(console, clock_hz=100)
    tape.load_reader(b"ABC")
    tape.start_reader()
    tape.tick(tape.cycles_per_character)
    assert console.read_port(console.input_port) == ord("A")

    tape.punch_enabled = True
    console.write_port(console.output_port, ord("Z"))
    assert bytes(tape.punched_tape) == b"Z"


def test_cassette_reference_io_path():
    """Cassette transport feeds the same terminal-facing byte path."""
    console = ASR33SerialConsole()
    cassette = CassetteDrive(console, clock_hz=300)
    cassette.load_image(b"HI")
    cassette.play()
    cassette.tick(int(cassette.cycles_per_frame))
    assert console.read_port(console.input_port) == ord("H")


def test_historical_reference_program_timing_regression():
    """Instruction timing for the reference sequences stays deterministic."""
    b4 = MCS4Bus(bytes([0x20, 0x78, 0x22, 0x00, 0xA0, 0x81, 0xFB, 0xB2, 0xF7, 0xB3]))
    c4 = Intel4004(b4)
    assert sum(c4.step() for _ in range(8)) == 80

    b40 = MCS40Bus(bytes([0x0B, 0xB7, 0x03, 0xF5, 0xB6]))
    c40 = Intel4040(b40)
    c40._execute(0x0C)
    c40.request_interrupt()
    assert c40.step() == 24
    assert sum(c40.step() for _ in range(5)) == 40

    b8 = MCS8Bus()
    b8.program[:4] = bytes([0x36, 0x80, 0x2E, 0x00])
    c8 = Intel8008(b8)
    assert c8.step() == 8
    assert c8.step() == 8


def test_4040_rpm_toggles_4289_program_memory_half_byte():
    """RPM reads alternating halves through the 4289 F/L boundary."""
    bus = MCS40Bus()
    bus.program[0x12] = 0xA5
    cpu = Intel4040(bus)
    cpu.state.src = 0x12

    cpu._execute(0x0E)
    assert cpu.accumulator == 0x5
    cpu._execute(0x0E)
    assert cpu.accumulator == 0xA
    cpu._execute(0x0E)
    assert cpu.accumulator == 0x5
