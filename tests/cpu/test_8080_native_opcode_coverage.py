# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.cpu.intel8080.cpu import Intel8080, _Intel8080NativeTimedInstruction
from emulator.cpu.intel8080.timing import Intel8080MachineCycle, Intel8080State
from emulator.devices.mcs80 import MCS80Bus


def _session(opcode):
    bus = MCS80Bus()
    bus.program[0x1000] = opcode
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    return cpu, cpu.begin_timed_instruction()


def test_all_256_opcodes_use_native_tstate_execution():
    for opcode in range(256):
        _, session = _session(opcode)
        assert isinstance(session, _Intel8080NativeTimedInstruction), hex(opcode)


def test_undocumented_one_byte_nops_have_native_four_timing_and_pc_advance():
    for opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
        cpu, session = _session(opcode)
        events = session.run()
        assert len(events) == 4, hex(opcode)
        assert [event.state for event in events] == [
            Intel8080State.T1,
            Intel8080State.T2,
            Intel8080State.T3,
            Intel8080State.T4,
        ]
        assert all(event.cycle == Intel8080MachineCycle.FETCH for event in events)
        assert cpu.pc == 0x1001


def test_undocumented_control_flow_aliases_use_native_timing_and_semantics():
    expected = {0xCB: (10, 0x1234, 0x9000), 0xD9: (10, 0x0000, 0x9002)}
    expected.update({opcode: (17, 0x1234, 0x8FFE) for opcode in (0xDD, 0xED, 0xFD)})
    for opcode, (states, pc, sp) in expected.items():
        bus = MCS80Bus()
        bus.program[0x1000:0x1003] = bytes((opcode, 0x34, 0x12))
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.sp = 0x9000
        session = cpu.begin_timed_instruction()
        events = session.run()
        assert len(events) == states, hex(opcode)
        assert cpu.pc == pc, hex(opcode)
        assert cpu.sp == sp, hex(opcode)
