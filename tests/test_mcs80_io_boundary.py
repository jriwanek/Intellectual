# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus, IOTransaction
from emulator.devices.mcs80 import MCS80Bus


class CountingIODevice:
    def __init__(self, value: int = 0xA5):
        self.value = value
        self.read_count = 0
        self.write_count = 0

    def read(self, port: int) -> int:
        self.read_count += 1
        return self.value

    def peek(self, port: int) -> int:
        return self.value

    def write(self, port: int, value: int) -> None:
        self.write_count += 1
        self.value = value

    def reset(self) -> None:
        pass

    def save_state(self) -> dict:
        return {"value": self.value}

    def load_state(self, state: dict) -> None:
        self.value = state["value"]


def test_iobus_peek_does_not_publish_transaction():
    bus = IOBus()
    device = CountingIODevice()
    bus.map(0x20, device, name="test")
    transactions: list[IOTransaction] = []
    bus.subscribe(transactions.append)

    assert bus.peek(0x20) == 0xA5
    assert device.read_count == 0
    assert transactions == []


def test_mcs80_integrated_peek_uses_iobus_without_publishing():
    io = IOBus()
    device = CountingIODevice(0x5A)
    io.map(0x30, device, name="test")
    bus = MCS80Bus(memory=_memory_bus(), io=io)
    transactions: list[IOTransaction] = []
    bus.subscribe_transactions(transactions.append)

    assert bus.peek_port(0x30) == 0x5A
    assert transactions == []


def _memory_bus():
    from emulator.bus.memory import MemoryBus
    from emulator.devices.ram import RAM

    memory = MemoryBus(16)
    memory.map(0x0000, 0xFFFF, RAM(0x10000), name="RAM")
    return memory


def test_8080_timed_in_with_integrated_iobus_plans_then_commits_read():
    from emulator.machines.intel8080 import Intel8080Machine

    machine = Intel8080Machine.create(program=b"\xdb\x30")
    device = CountingIODevice(0xC3)
    machine.io.map(0x30, device, name="test")
    transactions: list[IOTransaction] = []
    machine.io.subscribe(transactions.append)

    session = machine.cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())

    assert machine.cpu.a == 0xC3
    assert device.read_count == 1
    committed = [event for event in transactions if isinstance(event, IOTransaction)]
    assert len(committed) == 1
    assert committed[0].operation == "read"
    assert committed[0].port == 0x30
    assert committed[0].value == 0xC3
