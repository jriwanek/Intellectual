# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.devices.mcs8 import MCS8Bus
from emulator.devices.ram import RAM
from emulator.devices.rom import ROM
from emulator.machines.intel8008 import Intel8008Machine


class PortLatch:
    def __init__(self, value: int = 0) -> None:
        self.value = value

    def read(self, port: int) -> int:
        return self.value

    def write(self, port: int, value: int) -> None:
        self.value = value

    def reset(self) -> None:
        self.value = 0

    def save_state(self) -> dict[str, int]:
        return {"value": self.value}

    def load_state(self, state: dict[str, int]) -> None:
        self.value = state["value"]


def test_mcs8_bus_delegates_to_generic_memory_and_io_buses():
    memory = MemoryBus(14)
    io = IOBus(5)
    ram = RAM(0x4000)
    port = PortLatch()
    memory.map(0x0000, 0x3FFF, ram)
    io.map(3, port)
    bus = MCS8Bus(memory=memory, io=io)

    bus.write_program(0x1234, 0xA5)
    bus.write_port(3, 0x5A)

    assert bus.read_program(0x1234) == 0xA5
    assert bus.read_port(3) == 0x5A
    assert ram.read(0x1234) == 0xA5


def test_mcs8_bus_rejects_half_integrated_configuration():
    memory = MemoryBus(14)
    try:
        MCS8Bus(memory=memory)
    except ValueError as exc:
        assert "memory and io" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_intel8008_machine_uses_generic_buses():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0x0000, 0x3FFF, ram)

    # MVI A,55h; HLT.
    ram.write(0, 0x06)
    ram.write(1, 0x55)
    ram.write(2, 0x00)

    machine.cpu.step()
    assert machine.cpu.accumulator == 0x55
    assert machine.mcs8_bus.read_program(0) == 0x06


def test_intel8008_machine_supports_rom_and_ram_mapping():
    machine = Intel8008Machine.create()
    rom = ROM(bytes([0x06, 0x42]))
    ram = RAM(0x100)
    machine.memory.map(0x0000, 0x0001, rom)
    machine.memory.map(0x0100, 0x01FF, ram)

    machine.cpu.step()
    assert machine.cpu.accumulator == 0x42


def test_integrated_mcs8_state_keeps_bus_controls_without_duplicating_memory():
    machine = Intel8008Machine.create()
    machine.mcs8_bus.ready = False
    machine.mcs8_bus.wait_states = 3
    machine.mcs8_bus.interrupt_opcode = 0x0D

    state = machine.mcs8_bus.save_state()
    assert "program" not in state
    assert "ports" not in state

    restored = MCS8Bus(memory=machine.memory, io=machine.io)
    restored.load_state(state)
    assert restored.ready is False
    assert restored.wait_states == 3
    assert restored.interrupt_opcode == 0x0D


def test_intel8008_machine_publishes_generic_state_and_bus_events():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0x0000, 0x3FFF, ram)
    ram.write(0, 0x06)  # MVI A,imm8
    ram.write(1, 0x5A)

    state_events = []
    bus_events = []
    machine.events.subscribe(machine.STATE_EVENT, state_events.append)
    machine.events.subscribe(machine.BUS_EVENT, bus_events.append)

    machine.trace_instruction()

    assert state_events
    assert bus_events
    assert state_events[0].name == machine.STATE_EVENT
    assert state_events[0].payload["state"] == "T1"
    assert bus_events[0].payload["cycle_type"] == "PCI"
    assert bus_events[0].payload["address"] == 0
    assert bus_events[0].payload["data"] == 0
    assert bus_events[2].payload["state"] == "T3"
    assert bus_events[2].payload["data"] == 0x06


def test_intel8008_machine_event_observer_does_not_depend_on_cpu_type():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0x0000, 0x3FFF, ram)
    ram.write(0, 0x00)

    observed = []
    machine.events.subscribe(
        machine.BUS_EVENT, lambda event: observed.append(event.payload["cycle_type"])
    )

    machine.trace_instruction()

    assert observed == ["PCI"] * 3


def test_generic_memory_bus_publishes_device_transactions():
    memory = MemoryBus(14)
    ram = RAM(0x100)
    memory.map(0, 0xFF, ram, name="ram0")
    observed = []
    memory.subscribe(observed.append)

    memory.write(0x12, 0xA5)
    assert memory.read(0x12) == 0xA5
    assert [(t.operation, t.address, t.value, t.region) for t in observed] == [
        ("write", 0x12, 0xA5, "ram0"),
        ("read", 0x12, 0xA5, "ram0"),
    ]


def test_generic_io_bus_publishes_device_transactions():
    io = IOBus(5)
    port = PortLatch()
    io.map(3, port, name="port3")
    observed = []
    io.subscribe(observed.append)

    io.write(3, 0x5A)
    assert io.read(3) == 0x5A
    assert [(t.operation, t.port, t.value, t.name) for t in observed] == [
        ("write", 3, 0x5A, "port3"),
        ("read", 3, 0x5A, "port3"),
    ]


def test_8008_machine_publishes_actual_device_transactions_once():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0, 0x3FFF, ram, name="main")
    ram.write(0, 0x06)  # MVI A,imm8
    ram.write(1, 0x5A)

    observed = []
    machine.events.subscribe(machine.TRANSACTION_EVENT, observed.append)
    machine.trace_instruction()

    assert [
        (e.payload["operation"], e.payload["address"], e.payload["value"]) for e in observed
    ] == [
        ("read", 0, 0x06),
        ("read", 1, 0x5A),
    ]
    assert all(e.payload["region"] == "main" for e in observed)


def test_8008_machine_publishes_io_transactions():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    port = PortLatch(0xA6)
    machine.memory.map(0, 0x3FFF, ram)
    machine.io.map(0, port, name="input0")
    ram.write(0, 0x41)  # INP 0

    observed = []
    machine.events.subscribe(machine.TRANSACTION_EVENT, observed.append)
    machine.trace_instruction()

    assert [
        (
            e.payload["operation"],
            e.payload.get("address"),
            e.payload.get("port"),
            e.payload["value"],
        )
        for e in observed
    ] == [
        ("read", 0, None, 0x41),
        ("read", None, 0, 0xA6),
    ]
    assert observed[1].payload["name"] == "input0"


def test_mcs8_peek_does_not_publish_device_transaction():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0, 0x3FFF, ram)
    ram.write(0x20, 0xCC)
    observed = []
    machine.mcs8_bus.subscribe_transactions(observed.append)

    assert machine.mcs8_bus.peek_program(0x20) == 0xCC
    assert observed == []


def test_intel8008_machine_reset_restores_bus_controls_and_mapped_devices():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    port = PortLatch()
    machine.memory.map(0, 0x3FFF, ram, name="main")
    machine.io.map(2, port, name="port2")

    ram.write(0, 0xA5)
    port.write(2, 0x5A)
    machine.mcs8_bus.ready = False
    machine.mcs8_bus.wait_states = 4
    machine.mcs8_bus.interrupt_opcode = 0x2D

    machine.reset()

    assert ram.read(0) == 0
    assert port.read(2) == 0
    assert machine.mcs8_bus.ready is True
    assert machine.mcs8_bus.wait_states == 0
    assert machine.mcs8_bus.interrupt_opcode == 0x05


def test_intel8008_machine_save_load_restores_cpu_devices_and_bus_controls():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    port = PortLatch()
    machine.memory.map(0, 0x3FFF, ram, name="main")
    machine.io.map(2, port, name="port2")

    ram.write(0, 0x06)
    ram.write(1, 0x42)
    ram.write(2, 0x00)
    port.write(2, 0x77)
    machine.cpu.step()
    machine.mcs8_bus.ready = False
    machine.mcs8_bus.wait_states = 3
    machine.mcs8_bus.interrupt_opcode = 0x1D
    machine.clock.advance(9)

    saved = machine.save_state()

    ram.write(0, 0x99)
    ram.write(1, 0x88)
    port.write(2, 0x11)
    machine.cpu.accumulator = 0xEE
    machine.mcs8_bus.ready = True
    machine.mcs8_bus.wait_states = 0
    machine.mcs8_bus.interrupt_opcode = 0x05
    machine.clock.total_cycles = 0

    machine.load_state(saved)

    assert machine.cpu.accumulator == 0x42
    assert ram.read(0) == 0x06
    assert ram.read(1) == 0x42
    assert port.read(2) == 0x77
    assert machine.mcs8_bus.ready is False
    assert machine.mcs8_bus.wait_states == 3
    assert machine.mcs8_bus.interrupt_opcode == 0x1D
    assert machine.clock.total_cycles == 9


def test_intel8008_machine_save_state_keeps_generic_device_map_external():
    machine = Intel8008Machine.create()
    ram = RAM(0x100)
    machine.memory.map(0x100, 0x1FF, ram, name="scratch")
    state = machine.save_state()

    assert "memory" in state["components"]
    assert "mcs8_bus" in state
    assert state["components"]["memory"]["regions"][0]["name"] == "scratch"
    assert state["mcs8_bus"] == {
        "ready": True,
        "wait_states": 0,
        "interrupt_opcode": 0x05,
        "integrated": True,
    }


class LifecycleDevice:
    def __init__(self) -> None:
        self.value = 0
        self.ticks = 0
        self.resets = 0

    def read(self, offset: int) -> int:
        return self.value

    def write(self, offset: int, value: int) -> None:
        self.value = value & 0xFF

    def reset(self) -> None:
        self.value = 0
        self.resets += 1

    def tick(self, cycles: int) -> None:
        self.ticks += cycles

    def save_state(self):
        return {"value": self.value, "ticks": self.ticks, "resets": self.resets}

    def load_state(self, state):
        self.value = int(state["value"])
        self.ticks = int(state["ticks"])
        self.resets = int(state["resets"])


def test_intel8008_machine_ticks_registered_devices_and_clock_together():
    machine = Intel8008Machine.create()
    ram = RAM(0x4000)
    machine.memory.map(0, 0x3FFF, ram, name="main")
    ram.write(0, 0x06)  # MVI A,00h: exactly 8 T-states.
    ram.write(1, 0x00)
    device = LifecycleDevice()
    machine.add_device("timer", device)

    machine.tick(8)

    assert device.ticks == 8
    assert machine.clock.total_cycles == 8


def test_intel8008_machine_reset_resets_registered_devices():
    machine = Intel8008Machine.create()
    device = LifecycleDevice()
    machine.add_device("timer", device)
    device.value = 0xA5
    device.ticks = 12

    machine.reset()

    assert device.value == 0
    assert device.ticks == 12
    assert device.resets == 1


def test_intel8008_machine_save_load_restores_registered_device_lifecycle_state():
    machine = Intel8008Machine.create()
    device = LifecycleDevice()
    machine.add_device("timer", device)
    device.value = 0xA5
    device.ticks = 12
    device.resets = 3

    saved = machine.save_state()

    device.value = 0x11
    device.ticks = 99
    device.resets = 0
    machine.load_state(saved)

    assert device.value == 0xA5
    assert device.ticks == 12
    assert device.resets == 3


def test_intel8008_machine_rejects_state_for_different_mapped_device_count():
    machine = Intel8008Machine.create()
    first = LifecycleDevice()
    machine.add_device("timer", first)
    saved = machine.save_state()

    second_machine = Intel8008Machine.create()
    try:
        second_machine.load_state(saved)
    except KeyError as exc:
        assert "timer" in str(exc)
    else:
        raise AssertionError("expected KeyError for missing device state")


def test_intel8008_machine_reset_publishes_machine_reset_event_after_devices_reset():
    machine = Intel8008Machine.create()
    device = LifecycleDevice()
    machine.add_device("timer", device)
    observed = []
    machine.events.subscribe("machine_reset", lambda event: observed.append(device.value))
    device.value = 0x5A

    machine.reset()

    assert observed == [0]
