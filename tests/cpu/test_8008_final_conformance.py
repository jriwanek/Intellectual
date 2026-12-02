# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later


from emulator.cpu.intel8008 import Intel8008, Intel8008State
from emulator.devices.mcs8 import MCS8Bus


def make_cpu(*program):
    bus = MCS8Bus()
    bus.program[: len(program)] = bytes(program)
    return Intel8008(bus), bus


def test_interrupt_recognition_is_exactly_at_fetch_boundary():
    cpu, bus = make_cpu(0x06, 0x5A, 0x00)
    cpu.accumulator = 0x11
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert events[0].interrupt
    assert cpu.pc == 0
    assert cpu.accumulator == 0x11
    assert not cpu.interrupt_pending
    assert not cpu.interrupt_line


def test_interrupt_release_before_fetch_cancels_acknowledgement():
    cpu, bus = make_cpu(0x06, 0x5A)
    cpu.request_interrupt()
    cpu.clear_interrupt()
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1
    assert not any(event.interrupt for event in events)
    assert cpu.accumulator == 0x5A


def test_interrupt_does_not_increment_pc_during_t1i():
    cpu, bus = make_cpu(0x00)
    cpu.pc = 0x1234
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction_bus()
    assert events[0].state is Intel8008State.T1I
    assert events[0].address == 0x1234
    assert events[1].address == 0x1234
    assert cpu.pc == 0
    assert cpu.stack[0] == 0x1234


def test_halt_is_indefinite_until_interrupt():
    cpu, bus = make_cpu(0x00)
    cpu.step()
    assert cpu.halted
    for _ in range(3):
        assert cpu.step() == 4
        assert cpu.halted
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert not cpu.halted


def test_ready_wait_is_not_generated_for_stopped_cpu():
    cpu, bus = make_cpu(0x00)
    bus.ready = False
    bus.wait_states = 99
    cpu.halted = True
    events = cpu.trace_next_instruction()
    assert events == (events[0],)
    assert events[0].state is Intel8008State.STOPPED
    assert not events[0].wait


def test_startup_clears_dynamic_cpu_state_before_interrupt_exit():
    cpu, bus = make_cpu(0x00)
    cpu.accumulator = 0xFF
    cpu.registers_values[:] = [0xFF] * 7
    cpu.stack[:] = [0x3FFF] * 8
    cpu.stack_depth = 7
    cpu.pc = 0x3FFF
    cpu.power_on_reset()
    assert cpu.startup_remaining == 16
    assert cpu.accumulator == 0
    assert cpu.registers_values == [0] * 7
    assert cpu.stack == [0] * 8
    assert cpu.stack_depth == 0
    assert cpu.pc == 0
    cpu.startup_tick(16)
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert cpu.pc == 0


def test_interrupt_state_round_trip_preserves_startup_and_line_state():
    bus = MCS8Bus()
    cpu = Intel8008(bus)
    cpu.power_on_reset()
    cpu.startup_tick(7)
    cpu.request_interrupt()
    state = cpu.save_state()

    restored = Intel8008(MCS8Bus())
    restored.load_state(state)
    assert restored.startup_remaining == 9
    assert restored.interrupt_line
    assert restored.interrupt_pending
    assert restored.halted


def test_ready_low_does_not_block_t1i_acknowledgement():
    cpu, bus = make_cpu(0x00)
    bus.ready = False
    bus.wait_states = 8
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert all(event.interrupt for event in events)


def test_wait_then_interrupt_preserves_instruction_side_effects():
    cpu, bus = make_cpu(0x06, 0xA5)
    bus.ready = False
    bus.wait_states = 2
    cpu.trace_next_instruction()
    assert cpu.accumulator == 0xA5
    assert cpu.pc == 2
    cpu.request_interrupt()
    bus.interrupt_opcode = 0x05
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.T1I
    assert cpu.accumulator == 0xA5
    assert cpu.pc == 0
    assert cpu.stack[0] == 2


def test_power_on_startup_ignores_ready_and_remains_stopped():
    cpu, bus = make_cpu(0x06, 0xA5)
    bus.ready = False
    bus.wait_states = 20
    cpu.power_on_reset()
    events = cpu.trace_next_instruction()
    assert events[0].state is Intel8008State.STOPPED
    assert cpu.startup_remaining == 16
    assert cpu.pc == 0
    assert cpu.accumulator == 0
