# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""The bus/machine fast paths must be invisible: same timing, same notifications."""

from __future__ import annotations

import pytest

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo
from emulator.devices.device import Device
from emulator.devices.ram import RAM
from emulator.machines.intel8008 import Intel8008Machine
from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine


class StubCPU(CPU):
    """One memory read per step, costing four CPU cycles."""

    name = "stub"
    capabilities = CPUCapabilities(word_size=8, address_width=8, has_memory_bus=True)

    def __init__(self, memory, cycles: int = 4):
        self.memory = memory
        self.pc = 0
        self.cycles = cycles

    def reset(self):
        self.pc = 0

    def tick(self, cycles=1):
        self.pc += cycles

    def registers(self):
        return (RegisterInfo("PC", 8, self.pc),)

    def save_state(self):
        return {"pc": self.pc}

    def load_state(self, state):
        self.pc = int(state["pc"])

    def step(self):
        self.memory.read(0)
        return self.cycles


class SlowPort(Device):
    def read(self, port: int) -> int:
        return 0x5A

    def write(self, port: int, value: int) -> None:
        pass

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        return 4 if operation == "read" else 5


def _machine(cycles: int = 4):
    memory = MemoryBus(8)
    memory.map(0, 0, RAM(1, read_wait_states=3))
    return Machine(StubCPU(memory, cycles), memory, IOBus(), Clock(1_000_000)), memory


def test_bus_wait_state_totals_count_every_access_whether_or_not_it_is_observed() -> None:
    memory = MemoryBus(8)
    memory.map(0x20, 0x2F, RAM(16, read_wait_states=2, write_wait_states=3))
    io = IOBus()
    io.map(1, SlowPort())

    memory.write(0x23, 0x5A)  # unobserved: no transaction exists, the total still counts
    memory.read(0x23)
    io.read(1)
    io.write(1, 0)
    assert (memory.wait_state_total, io.wait_state_total) == (5, 9)

    seen = []
    memory.subscribe(seen.append)
    memory.read(0x23)
    assert memory.wait_state_total == 7
    assert [(t.operation, t.address, t.wait_states) for t in seen] == [("read", 0x23, 2)]

    memory.peek(0x23)  # peeks and wait-state queries are not accesses
    memory.wait_states(0x23)
    assert memory.wait_state_total == 7


def test_machine_step_timing_is_the_same_with_and_without_a_bus_observer() -> None:
    quiet, quiet_memory = _machine()
    watched, watched_memory = _machine()
    seen = []
    watched_memory.subscribe(seen.append)

    assert quiet.step() == watched.step() == 7
    assert quiet.last_timing == watched.last_timing
    assert (quiet.last_timing.cpu_cycles, quiet.last_timing.wait_states) == (4, 3)
    assert quiet.clock.total_cycles == watched.clock.total_cycles == 7
    assert [t.wait_states for t in seen] == [3]
    assert quiet_memory._observers == []  # stepping leaves nothing subscribed


def test_machine_step_falls_back_to_observing_buses_without_a_running_total() -> None:
    class LegacyMemory:
        def __init__(self, bus: MemoryBus) -> None:
            self._bus = bus

        def read(self, address: int) -> int:
            return self._bus.read(address)

        def subscribe(self, observer) -> None:
            self._bus.subscribe(observer)

        def unsubscribe(self, observer) -> None:
            self._bus.unsubscribe(observer)

    bus = MemoryBus(8)
    bus.map(0, 0, RAM(1, read_wait_states=3))
    legacy = LegacyMemory(bus)
    machine = Machine(StubCPU(legacy), legacy, IOBus(), Clock(1_000_000))  # type: ignore[arg-type]

    assert machine.step() == 7
    assert (machine.last_timing.cpu_cycles, machine.last_timing.wait_states) == (4, 3)
    assert bus._observers == []


@pytest.mark.parametrize("fast", [True, False])
def test_negative_cpu_cycles_are_rejected_on_both_paths(fast: bool) -> None:
    machine, memory = _machine(cycles=-1)
    if not fast:
        memory.subscribe(lambda transaction: None)
    with pytest.raises(ValueError, match="cpu_cycles must not be negative"):
        machine.step()


def test_machine_timing_event_goes_only_to_subscribers() -> None:
    machine, _ = _machine()
    assert not machine.events.has_handlers("machine_timing")
    machine.step()  # nothing subscribed: no event is built

    events = []
    machine.events.subscribe("machine_timing", events.append)
    assert machine.events.has_handlers("machine_timing")
    machine.step()

    assert [e.payload for e in events] == [{"cpu_cycles": 4, "wait_states": 3, "total_cycles": 7}]
    machine.events.clear()
    assert not machine.events.has_handlers("machine_timing")


def test_memory_region_cache_never_returns_a_stale_or_wrong_region() -> None:
    bus = MemoryBus(8)
    low, high = RAM(16), RAM(16)
    bus.map(0x00, 0x0F, low, name="low")
    bus.write(0x05, 0x11)  # caches the low region
    bus.map(0x10, 0x1F, high, name="high")  # mapped after the cache was filled
    bus.write(0x15, 0x22)

    assert (bus.read(0x05), bus.read(0x15), bus.read(0x05)) == (0x11, 0x22, 0x11)
    assert (low.peek(5), high.peek(5)) == (0x11, 0x22)
    with pytest.raises(KeyError):
        bus.read(0x80)  # unmapped, even straight after a cached hit
    with pytest.raises(ValueError):
        bus.read(0x100)  # beyond the bus width
    with pytest.raises(ValueError):
        bus.read(-1)
    with pytest.raises(ValueError):
        bus.write(0x05, 0x100)


def test_negative_wait_states_are_rejected_on_the_fast_path() -> None:
    class BadRAM(RAM):
        def access_wait_states(self, operation: str, offset: int = 0) -> int:
            return -1

    bus = MemoryBus(8)
    bus.map(0, 0, BadRAM(1))
    with pytest.raises(ValueError, match="wait states must not be negative"):
        bus.read(0)


@pytest.mark.parametrize("machine_class", [Intel8080Machine, Intel8085Machine])
def test_mcs80_bus_forwards_transactions_only_while_it_has_observers(machine_class) -> None:
    machine = machine_class.create(clock_hz=2_000_000)
    bus = machine.mcs80_bus
    assert machine.memory._observers == [] and machine.io._observers == []

    first, second = [], []
    bus.subscribe_transactions(first.append)
    bus.subscribe_transactions(first.append)  # duplicates are ignored, as before
    bus.subscribe_transactions(second.append)
    machine.memory.read(0x10)
    assert [t.operation for t in first] == ["read"] and len(second) == 1

    bus.unsubscribe_transactions(first.append)
    assert len(machine.memory._observers) == 1  # still forwarding for the second observer
    bus.unsubscribe_transactions(second.append)
    assert machine.memory._observers == [] and machine.io._observers == []
    machine.memory.read(0x10)
    assert len(first) == 1 and len(second) == 1


@pytest.mark.parametrize("machine_class", [Intel8080Machine, Intel8085Machine])
def test_observed_and_unobserved_8080_machines_run_cycle_for_cycle_identically(
    machine_class,
) -> None:
    # MVI B,0 / loop: DCR B / JNZ loop / HLT, with a few stack and memory instructions first.
    program = bytes.fromhex("31 00 80 21 00 90 36 5A 46 C5 D1 3E 07 77 06 00 05 C2 10 00 76")
    quiet = machine_class.create(clock_hz=2_000_000)
    watched = machine_class.create(clock_hz=2_000_000)
    seen = []
    watched.mcs80_bus.subscribe_transactions(seen.append)
    for machine in (quiet, watched):
        for offset, value in enumerate(program):
            machine.memory.write(offset, value)

    steps = 0
    while not quiet.cpu.halted and steps < 2000:
        assert quiet.step() == watched.step()
        assert quiet.last_timing == watched.last_timing
        assert quiet.clock.total_cycles == watched.clock.total_cycles
        steps += 1
    assert quiet.cpu.halted and watched.cpu.halted
    assert quiet.cpu.registers() == watched.cpu.registers()
    assert steps > 500 and len(seen) > steps  # the observed machine really did publish


def _machine_8008() -> Intel8008Machine:
    machine = Intel8008Machine.create(clock_hz=500_000)
    machine.memory.map(0, 0x3FFF, RAM(0x4000))
    return machine


# MVI B,5 / loop: DCR B / JFZ loop / JMP 0 -- runs forever, so any number of steps is valid.
LOOP_8008 = bytes.fromhex("0e05 09 480200 440000")


def test_mcs8_bus_forwards_transactions_only_while_it_has_observers() -> None:
    machine = _machine_8008()
    bus = machine.mcs8_bus
    assert machine.memory._observers == [] and machine.io._observers == []

    first, second = [], []
    bus.subscribe_transactions(first.append)
    bus.subscribe_transactions(first.append)  # duplicates are ignored, as before
    bus.subscribe_transactions(second.append)
    machine.memory.read(0x10)
    assert [t.operation for t in first] == ["read"] and len(second) == 1

    bus.unsubscribe_transactions(first.append)
    assert len(machine.memory._observers) == 1  # still forwarding for the second observer
    bus.unsubscribe_transactions(second.append)
    assert machine.memory._observers == [] and machine.io._observers == []
    machine.memory.read(0x10)
    assert len(first) == 1 and len(second) == 1


def test_observed_and_unobserved_8008_machines_run_cycle_for_cycle_identically() -> None:
    quiet, watched = _machine_8008(), _machine_8008()
    seen = []
    watched.mcs8_bus.subscribe_transactions(seen.append)
    for machine in (quiet, watched):
        for offset, value in enumerate(LOOP_8008):
            machine.memory.write(offset, value)

    for _ in range(2000):
        assert quiet.step() == watched.step()
        assert quiet.last_timing == watched.last_timing
        assert quiet.cpu.pc == watched.cpu.pc
    assert quiet.clock.total_cycles == watched.clock.total_cycles
    assert len(seen) > 2000  # the observed machine really did publish


def test_8008_trace_instruction_publishes_bus_events_and_leaves_nothing_subscribed() -> None:
    machine = _machine_8008()
    for offset, value in enumerate(LOOP_8008):
        machine.memory.write(offset, value)
    bus_events = []
    machine.events.subscribe(Intel8008Machine.BUS_EVENT, bus_events.append)

    machine.trace_instruction()

    assert bus_events  # tracing still works with the lazy forwarder
    assert machine.memory._observers == [] and machine.io._observers == []
