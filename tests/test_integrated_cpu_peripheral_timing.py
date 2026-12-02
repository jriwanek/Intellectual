# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.usart8251_adapter import MCS80USART8251Adapter
from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine

MODE_8N1_X16 = 0x4E
COMMAND_RX_TX_ENABLE = 0x05


def _timed_step(machine):
    session = machine.cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        event = session.step()
        events.append(event)
        for device in machine.devices.values():
            device.tick(1)
        machine.clock.advance(1)
    return len(events)


def _enable_8251(machine, port):
    usart = machine.devices["serial8251"].usart
    machine.io.write(port + 1, MODE_8N1_X16)
    machine.io.write(port + 1, COMMAND_RX_TX_ENABLE)
    return usart


def _program_timer(machine, base_port, reload=4):
    machine.io.write(base_port + 3, 0x36)
    machine.io.write(base_port, reload & 0xFF)
    machine.io.write(base_port, (reload >> 8) & 0xFF)


def test_8080_timed_machine_step_advances_8250_one_tstate_at_a_time():
    machine = Intel8080Machine.create(
        program=b"\x3eA\xd3\x20", serial_8250_port=0x20, serial_8250_clock_hz=16_000
    )
    uart = machine.devices["serial8250"].uart
    assert _timed_step(machine) == 7
    assert _timed_step(machine) == 10
    assert machine.clock.total_cycles == 17
    assert uart._tx_cycles == uart.character_time_cycles - 1


def test_8085_timed_machine_step_advances_8250_one_tstate_at_a_time():
    machine = Intel8085Machine.create(
        program=b"\x3eA\xd3\x20", serial_8250_port=0x20, serial_8250_clock_hz=24_000
    )
    uart = machine.devices["serial8250"].uart
    assert _timed_step(machine) == 7
    assert _timed_step(machine) == 10
    assert machine.clock.total_cycles == 17
    assert uart._tx_cycles == uart.character_time_cycles - 1


def test_8080_timed_machine_step_advances_8251_transmitter():
    machine = Intel8080Machine.create(program=b"\x3eA\xd3\x30", serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    machine.io.write(0x30, 0x41)
    before = usart._tx_cycles
    assert _timed_step(machine) == 7
    assert usart._tx_cycles == before - 7


def test_8085_timed_machine_step_advances_8251_transmitter():
    machine = Intel8085Machine.create(program=b"\x3eA\xd3\x30", serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    machine.io.write(0x30, 0x41)
    before = usart._tx_cycles
    assert _timed_step(machine) == 7
    assert usart._tx_cycles == before - 7


def test_8080_timed_machine_step_advances_8253_output():
    machine = Intel8080Machine.create(program=b"\x00", timer_8253_port=0x40)
    _program_timer(machine, 0x40)
    pit = machine.devices["pit8253"].pit
    assert _timed_step(machine) == 4
    assert pit.output[0] is True


def test_8085_timed_machine_step_advances_8253_output():
    machine = Intel8085Machine.create(program=b"\x00", timer_8253_port=0x40)
    _program_timer(machine, 0x40)
    pit = machine.devices["pit8253"].pit
    assert _timed_step(machine) == 4
    assert pit.output[0] is True


def test_8080_timed_machine_step_accepts_8250_interrupt_after_ei():
    machine = Intel8080Machine.create(program=b"\xfb\x00", serial_8250_port=0x20)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x21, uart.IER_RDA)
    uart.receive_byte(0x5A)
    machine.devices["serial8250"].tick(0)
    assert _timed_step(machine) == 4
    assert machine.cpu.interrupt_pending
    _timed_step(machine)
    machine.cpu.sp = 0x2000
    assert machine.cpu.interrupt_pending
    assert _timed_step(machine) == 11
    assert not machine.cpu.interrupt_pending
    assert machine.cpu.pc == 0x0038


def test_8085_timed_machine_step_accepts_8250_interrupt_after_ei():
    machine = Intel8085Machine.create(program=b"\xfb\x00", serial_8250_port=0x20)
    uart = machine.devices["serial8250"].uart
    machine.io.write(0x21, uart.IER_RDA)
    uart.receive_byte(0x5A)
    machine.devices["serial8250"].tick(0)
    assert _timed_step(machine) == 4
    assert machine.cpu.intr_pending
    _timed_step(machine)
    machine.cpu.sp = 0x2000
    assert machine.cpu.intr_pending
    assert _timed_step(machine) == 12
    assert not machine.cpu.intr_pending
    assert machine.cpu.pc == 0x0038


def test_8085_timed_machine_step_accepts_8251_intr():
    machine = Intel8085Machine.create(program=b"\x00", serial_8251_port=0x30)
    usart = _enable_8251(machine, 0x30)
    usart.receive_byte(0xA5)
    machine.devices["serial8251"].tick(0)
    machine.cpu.interrupt_enabled = True
    machine.cpu.sp = 0x2000
    assert _timed_step(machine) == 12
    assert machine.cpu.pc == 0x0038
    assert machine.cpu.sp == 0x1FFE


def test_8085_timed_machine_step_accepts_8253_intr():
    machine = Intel8085Machine.create(
        program=b"\x00",
        timer_8253_port=0x40,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xCF,
    )
    _program_timer(machine, 0x40)
    machine.cpu.interrupt_enabled = True
    machine.cpu.sp = 0x2000
    machine.devices["pit8253"].tick(4)
    assert machine.cpu.intr_pending
    assert _timed_step(machine) == 12
    assert machine.cpu.pc == 0x0008
    assert machine.cpu.sp == 0x1FFE


def test_timed_machine_step_advances_all_three_peripherals_from_same_tstates():
    machine = Intel8085Machine.create(
        program=b"\x00",
        serial_8250_port=0x20,
        serial_8251_port=0x30,
        timer_8253_port=0x40,
    )
    uart = machine.devices["serial8250"].uart
    usart = _enable_8251(machine, 0x30)
    machine.io.write(0x23, 0x03)
    machine.io.write(0x20, 0x41)
    machine.io.write(0x30, 0x42)
    _program_timer(machine, 0x40)
    uart_before = uart._tx_cycles
    usart_before = usart._tx_cycles
    pit_before = machine.devices["pit8253"].pit.count[0]
    assert _timed_step(machine) == 4
    assert uart._tx_cycles == uart_before - 4
    assert usart._tx_cycles == usart_before - 4
    assert machine.devices["pit8253"].pit.count[0] == pit_before
    assert machine.clock.total_cycles == 4


def test_timed_machine_state_round_trip_preserves_peripheral_progress():
    machine = Intel8085Machine.create(
        program=b"\x00",
        serial_8250_port=0x20,
        serial_8251_port=0x30,
        timer_8253_port=0x40,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xCF,
    )
    usart = _enable_8251(machine, 0x30)
    machine.io.write(0x23, 0x03)
    machine.io.write(0x20, 0x41)
    usart.receive_byte(0x42)
    _program_timer(machine, 0x40)
    _timed_step(machine)
    state = machine.save_state()

    restored = Intel8085Machine.create(
        program=b"\x00",
        serial_8250_port=0x20,
        serial_8251_port=0x30,
        timer_8253_port=0x40,
        timer_8253_interrupt_counter=0,
        timer_8253_interrupt_opcode=0xCF,
    )
    restored.load_state(state)
    assert restored.clock.total_cycles == machine.clock.total_cycles
    assert (
        restored.devices["serial8250"].uart._tx_cycles
        == machine.devices["serial8250"].uart._tx_cycles
    )
    assert restored.devices["serial8251"].usart.rx == machine.devices["serial8251"].usart.rx
    assert restored.devices["pit8253"].pit.count == machine.devices["pit8253"].pit.count


def test_8251_interrupt_source_remains_configurable_in_timed_machine():
    machine = Intel8080Machine.create(
        serial_8251_port=0x30,
        serial_8251_interrupt_source=MCS80USART8251Adapter.INTERRUPT_TX,
        serial_8251_interrupt_opcode=0xCF,
    )
    _enable_8251(machine, 0x30)
    assert machine.cpu.interrupt_pending
    assert machine.cpu.interrupt_opcode == 0xCF
