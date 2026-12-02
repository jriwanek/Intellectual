# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.devices.io8212 import Intel8212
from emulator.devices.io8212_adapter import Intel8212PortAdapter
from emulator.devices.io8214 import Intel8214
from emulator.machines.intel8080 import Intel8080Machine


class Intel8080_8212PrioritySystem:
    """Intel's documented 8080/8212/8214 interrupt-and-I/O reference system.

    Intel's 8212 application circuit describes an 8080 system with eight input
    ports, eight output ports, and eight priority levels.  The 8214 supplies
    the priority/vector information while the 8212 family provides the byte
    interface to the CPU bus.
    """

    def __init__(
        self,
        machine: Intel8080Machine,
        *,
        input_ports: list[Intel8212],
        output_ports: list[Intel8212],
        priority: Intel8214,
        vector: Intel8212,
    ) -> None:
        self.machine = machine
        self.input_ports = input_ports
        self.output_ports = output_ports
        self.priority = priority
        self.vector = vector

    def inject_input(self, level: int, value: int) -> None:
        if not 0 <= level < 8:
            raise ValueError("8212 input level must be 0..7")
        port = self.input_ports[level]
        port.write_data(value & 0xFF)
        port.set_strobe(False)
        port.set_strobe(True)

    def output_value(self, level: int) -> int:
        if not 0 <= level < 8:
            raise ValueError("8212 output level must be 0..7")
        return self.output_ports[level].data_latch


def create_intel8080_8212_priority_system(program: bytes = b"") -> Intel8080_8212PrioritySystem:
    """Create Intel's documented 8080/8212/8214 early-I/O reference profile."""
    machine = Intel8080Machine.create(program=program)
    input_ports: list[Intel8212] = []
    output_ports: list[Intel8212] = []

    for level in range(8):
        input_port = Intel8212()
        output_port = Intel8212()
        input_ports.append(input_port)
        output_ports.append(output_port)
        machine.io.map(
            level, Intel8212PortAdapter(input_port, output=False), name=f"8212-input-{level}"
        )
        machine.io.map(
            0x08 + level,
            Intel8212PortAdapter(output_port, output=True),
            name=f"8212-output-{level}",
        )
        machine.add_device(f"8212-input-{level}", machine.io.ports[-2].device)
        machine.add_device(f"8212-output-{level}", machine.io.ports[-1].device)

    priority = Intel8214()
    vector = Intel8212()
    machine.add_device("8214", priority)
    machine.add_device("8212-vector", vector)

    def input_interrupt(asserted: bool, level: int) -> None:
        priority.set_request(level, asserted)
        if asserted:
            priority.set_clock(True)
            priority.set_clock(False)
            selected = priority.pending_level
            if selected is not None:
                opcode = 0xC7 | ((selected & 0x07) << 3)
                vector.data_input = opcode
                vector.data_latch = opcode
                machine.cpu.request_interrupt(opcode)

    for level, port in enumerate(input_ports):
        port.add_interrupt_observer(lambda asserted, level=level: input_interrupt(asserted, level))

    return Intel8080_8212PrioritySystem(
        machine,
        input_ports=input_ports,
        output_ports=output_ports,
        priority=priority,
        vector=vector,
    )
