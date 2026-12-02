# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.events import Event
from emulator.core.machine import Machine
from emulator.cpu.intel8008 import Intel8008
from emulator.devices.mcs8 import MCS8Bus, MCS8USARTAdapter
from emulator.devices.pit8253 import Intel8253, Intel8253Adapter
from emulator.devices.usart8251 import Intel8251A


class Intel8008Machine(Machine):
    """Generic-framework machine composition for an Intel 8008 system."""

    def __init__(self, *, memory: MemoryBus, io: IOBus, clock: Clock, bus: MCS8Bus) -> None:
        self.mcs8_bus = bus
        super().__init__(
            cpu=Intel8008(bus),
            memory=memory,
            io=io,
            clock=clock,
        )

    def attach_8251(
        self, *, base_port: int = 0, clock_hz: int | None = None, usart: Intel8251A | None = None
    ) -> Intel8251A:
        """Attach an 8251/8251A using a configurable two-port 8008 I/O window.

        The 8008 architecture does not prescribe a universal 8251 port
        assignment, so no historical mapping is assumed by default.
        """
        if "serial8251" in self.devices:
            raise ValueError("8251 already attached")
        if clock_hz is None:
            clock_hz = self.clock.frequency_hz
        usart = usart or Intel8251A(clock_hz=clock_hz)
        adapter = MCS8USARTAdapter(usart, base_port)
        self.io.map(base_port, adapter, name="8251-data")
        self.io.map(base_port + 1, adapter, name="8251-control")
        self.add_device("serial8251", adapter)
        return usart

    def attach_8253(
        self, *, base_port: int = 0, clock_hz: int | None = None, pit: Intel8253 | None = None
    ) -> Intel8253:
        """Attach an 8253 PIT using four consecutive 8008 I/O ports."""
        if "pit8253" in self.devices:
            raise ValueError("8253 already attached")
        if clock_hz is None:
            clock_hz = self.clock.frequency_hz
        pit = pit or Intel8253(clock_hz=clock_hz)
        adapter = Intel8253Adapter(pit, base_port)
        for port in range(base_port, base_port + 4):
            self.io.map(port, adapter, name=f"8253-{port - base_port}")
        self.add_device("pit8253", adapter)
        return pit

    def connect_8251_clock(self, *, counter: int = 0) -> None:
        """Route one 8253 rising-edge output to the attached 8251 clock input."""
        pit_adapter = self.devices.get("pit8253")
        usart_adapter = self.devices.get("serial8251")
        if pit_adapter is None or usart_adapter is None:
            raise ValueError("both 8253 and 8251 must be attached")
        pit = pit_adapter.pit
        usart = usart_adapter.usart
        if counter not in (0, 1, 2):
            raise ValueError("8253 counter must be 0..2")
        usart.clock_hz = (
            pit.clock_hz / max(1, pit.reload[counter]) if pit.reload[counter] else usart.clock_hz
        )
        pit.add_rising_edge_observer(counter, usart.clock_edge)

    @classmethod
    def create(
        cls,
        *,
        clock_hz: int = 500_000,
        serial_8251_port: int | None = None,
        serial_8251_clock_hz: int | None = None,
        pit_8253_port: int | None = None,
        pit_8253_clock_hz: int | None = None,
        serial_8251_pit_counter: int | None = None,
    ) -> "Intel8008Machine":
        memory = MemoryBus(14)
        io = IOBus(5)
        bus = MCS8Bus(memory=memory, io=io)
        machine = cls(memory=memory, io=io, clock=Clock(clock_hz), bus=bus)
        if pit_8253_port is not None:
            machine.attach_8253(base_port=pit_8253_port, clock_hz=pit_8253_clock_hz)
        if serial_8251_port is not None:
            machine.attach_8251(base_port=serial_8251_port, clock_hz=serial_8251_clock_hz)
        if serial_8251_pit_counter is not None:
            machine.connect_8251_clock(counter=serial_8251_pit_counter)
        return machine

    BUS_EVENT = "cpu.8008.bus"
    STATE_EVENT = "cpu.8008.state"
    TRANSACTION_EVENT = "cpu.8008.transaction"

    def trace_instruction(self):
        """Execute one 8008 instruction and publish its timing/bus events.

        The CPU remains unaware of the generic EventBus. This adapter converts
        the architecture-specific timing records into framework Events so
        devices can observe 8008 activity without importing the CPU class.
        """
        self.mcs8_bus.subscribe_transactions(self._publish_transaction)
        try:
            bus_events = self.cpu.trace_next_instruction_bus()
        finally:
            self.mcs8_bus.unsubscribe_transactions(self._publish_transaction)
        state_events = self.cpu.timing_events
        for event in state_events:
            self.events.publish(
                Event(
                    self.STATE_EVENT,
                    {
                        "state": event.state.value,
                        "cycle_type": event.cycle_type.value if event.cycle_type else None,
                        "pc": event.pc,
                        "interrupt": event.interrupt,
                        "wait": event.wait,
                    },
                )
            )
        for event in bus_events:
            self.events.publish(
                Event(
                    self.BUS_EVENT,
                    {
                        "state": event.state.value,
                        "cycle_type": event.cycle_type.value if event.cycle_type else None,
                        "address": event.address,
                        "data": event.data,
                        "direction": event.direction,
                        "interrupt": event.interrupt,
                        "sync": event.sync,
                        "cycle": event.cycle,
                    },
                )
            )
        return bus_events

    def reset(self) -> None:
        """Reset the generic machine and restore 8008 bus-control defaults."""
        super().reset()
        self.mcs8_bus.ready = True
        self.mcs8_bus.wait_states = 0
        self.mcs8_bus.interrupt_opcode = 0x05

    def save_state(self):
        """Save machine state, including 8008-specific external bus controls."""
        state = super().save_state()
        state["mcs8_bus"] = self.mcs8_bus.save_state()
        return state

    def load_state(self, state):
        """Restore machine state, including 8008-specific external bus controls."""
        super().load_state(state)
        if "mcs8_bus" in state:
            self.mcs8_bus.load_state(state["mcs8_bus"])

    def _publish_transaction(self, transaction) -> None:
        payload = {
            "operation": transaction.operation,
            "value": transaction.value,
        }
        if hasattr(transaction, "address"):
            payload["address"] = transaction.address
        else:
            payload["port"] = transaction.port
        if hasattr(transaction, "region"):
            payload["region"] = transaction.region
        else:
            payload["name"] = transaction.name
        self.events.publish(Event(self.TRANSACTION_EVENT, payload))
