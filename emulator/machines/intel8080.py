# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, cast

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.intel8080 import Intel8080
from emulator.devices.bus8226 import Intel8226
from emulator.devices.clock8224 import Intel8224
from emulator.devices.mcs80 import MCS80Bus
from emulator.devices.peripherals825x import (
    Intel8237,
    Intel8237Adapter,
    Intel8254,
    Intel8254Adapter,
    Intel8255,
    Intel8255Adapter,
    Intel8257,
    Intel8259,
    Intel8259Adapter,
)
from emulator.devices.pit8253 import Intel8253, Intel8253Adapter
from emulator.devices.ram import RAM
from emulator.devices.uart8250 import Intel8250
from emulator.devices.uart8250_adapter import MCS80UART8250Adapter
from emulator.devices.usart8251 import Intel8251A
from emulator.devices.usart8251_adapter import MCS80USART8251Adapter


class Intel8080Machine(Machine):
    """Generic MCS-80 machine composition centered on an Intel 8080.

    Peripheral mappings are deliberately configurable because the 8080 does
    not prescribe a universal I/O address map.  This class provides the
    historically appropriate bus/interrupt plumbing without claiming a
    particular commercial system mapping.
    """

    def __init__(self, *, memory: MemoryBus, io: IOBus, clock: Clock, bus: MCS80Bus) -> None:
        self.mcs80_bus = bus
        super().__init__(cpu=Intel8080(bus), memory=memory, io=io, clock=clock)

    def reset(self) -> None:
        self.mcs80_bus.reset_bus()
        super().reset()

    def set_ready(self, active: bool = True) -> None:
        """Drive the shared MCS-80 READY input."""
        self.mcs80_bus.set_ready(active)

    def request_hold(self) -> None:
        """Assert the shared MCS-80 HOLD input."""
        self.mcs80_bus.assert_hold()

    def release_hold(self) -> None:
        """Release the shared MCS-80 HOLD input."""
        self.mcs80_bus.release_hold()
        self.cpu.hlda = False
        self.cpu.hold_requested = False

    def assert_reset(self) -> None:
        """Assert the shared MCS-80 RESET input."""
        self.mcs80_bus.assert_reset()

    def release_reset(self) -> None:
        """Release the shared MCS-80 RESET input."""
        self.mcs80_bus.release_reset()

    def set_wait_states(self, count: int = 0) -> None:
        """Set the shared MCS-80 platform wait-state count."""
        self.mcs80_bus.set_wait_states(count)

    def save_state(self) -> dict[str, object]:
        state = super().save_state()
        state["mcs80_bus"] = self.mcs80_bus.save_state()
        return state

    def load_state(self, state: dict[str, object]) -> None:
        super().load_state(state)
        bus_state = state.get("mcs80_bus")
        if bus_state is not None:
            self.mcs80_bus.load_state(cast(dict[str, Any], bus_state))

    def attach_8224(
        self, *, crystal_hz: int | None = None, clock_generator: Intel8224 | None = None
    ) -> Intel8224:
        """Attach an 8224 clock/reset/READY boundary to the MCS-80 bus.

        The 8224 is not an I/O-mapped peripheral.  Its RESET and synchronized
        READY outputs are connected to the shared machine bus; the two-phase
        clock remains observable through the device model.
        """
        if "clock8224" in self.devices:
            raise ValueError("8224 already attached")
        if crystal_hz is None:
            crystal_hz = self.clock.frequency_hz * Intel8224.CRYSTAL_TO_CPU_DIVISOR
        clock_generator = clock_generator or Intel8224(crystal_hz=crystal_hz)
        clock_generator.add_ready_observer(self.mcs80_bus.set_ready)
        clock_generator.add_reset_observer(self._8224_reset_output)
        self.add_device("clock8224", clock_generator)
        self.mcs80_bus.set_ready(clock_generator.ready_output)
        self._8224_reset_output(clock_generator.reset_output)
        return clock_generator

    def _8224_reset_output(self, active: bool) -> None:
        if active:
            self.mcs80_bus.assert_reset()
        else:
            self.mcs80_bus.release_reset()

    def attach_8226_pair(
        self,
        *,
        low: Intel8226 | None = None,
        high: Intel8226 | None = None,
    ) -> tuple[Intel8226, Intel8226]:
        """Attach the documented 8080-side pair of 8226 four-bit buffers.

        The Intel application boundary ties DIEN to DBIN and CS to BUSEN.
        The pair provides the logical low/high nibbles of the 8080 data-bus
        buffer; this does not invent analog bus contention or propagation delay.
        """
        if "bus8226_low" in self.devices or "bus8226_high" in self.devices:
            raise ValueError("8226 pair already attached")
        low = low or Intel8226()
        high = high or Intel8226()
        self.add_device("bus8226_low", low)
        self.add_device("bus8226_high", high)
        return low, high

    def set_8226_controls(self, *, dbin: bool, busen: bool) -> None:
        """Route the documented 8080 DBIN/BUSEN controls to an 8226 pair."""
        low = self.devices.get("bus8226_low")
        high = self.devices.get("bus8226_high")
        if low is None or high is None:
            raise ValueError("8226 pair is not attached")
        for device in (low, high):
            device.set_controls(dien=dbin, cs=not busen)

    def drive_8226_system_data(self, value: int) -> tuple[int | None, int | None]:
        """Drive an 8-bit CPU value through an attached 8226 pair."""
        value &= 0xFF
        low = self.devices.get("bus8226_low")
        high = self.devices.get("bus8226_high")
        if low is None or high is None:
            raise ValueError("8226 pair is not attached")
        low.set_data_input(value & 0x0F)
        high.set_data_input((value >> 4) & 0x0F)
        return low.db_output, high.db_output

    def sample_8226_cpu_data(self, system_value: int) -> int:
        """Present system-side data to the 8226 pair and return the CPU byte."""
        system_value &= 0xFF
        low = self.devices.get("bus8226_low")
        high = self.devices.get("bus8226_high")
        if low is None or high is None:
            raise ValueError("8226 pair is not attached")
        low.set_bus_input(system_value & 0x0F)
        high.set_bus_input((system_value >> 4) & 0x0F)
        low_value = low.do_output
        high_value = high.do_output
        if low_value is None or high_value is None:
            raise RuntimeError("8226 pair is not driving the CPU side")
        return low_value | (high_value << 4)

    def attach_8250(
        self,
        *,
        base_port: int = 0x00,
        clock_hz: int | None = None,
        uart: Intel8250 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8250:
        """Attach an 8250 using a configurable eight-port I/O window.

        The interrupt callback presents the configured RST/CALL opcode to the
        8080, matching the CPU's external interrupt-request interface.  A
        real system can replace this with a programmable interrupt controller
        or board-specific vector source later.
        """
        if "serial8250" in self.devices:
            raise ValueError("8250 already attached")
        if clock_hz is None:
            clock_hz = self.clock.frequency_hz
        uart = uart or Intel8250(clock_hz=clock_hz)
        adapter = MCS80UART8250Adapter(uart, base_port, interrupt_opcode=interrupt_opcode)
        for offset in range(8):
            self.io.map(base_port + offset, adapter, name=f"8250-{offset}")
        adapter.add_interrupt_observer(self._8250_interrupt)
        self.add_device("serial8250", adapter)
        return uart

    def _8250_interrupt(self) -> None:
        adapter = self.devices.get("serial8250")
        if adapter is None:
            return
        self.cpu.request_interrupt(adapter.interrupt_opcode)

    def attach_8251(
        self,
        *,
        base_port: int = 0x00,
        clock_hz: int | None = None,
        usart: Intel8251A | None = None,
        interrupt_source: str = MCS80USART8251Adapter.INTERRUPT_RX,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8251A:
        """Attach an 8251/8251A using a configurable two-port I/O window."""
        if "serial8251" in self.devices:
            raise ValueError("8251 already attached")
        if clock_hz is None:
            clock_hz = self.clock.frequency_hz
        usart = usart or Intel8251A(clock_hz=clock_hz)
        adapter = MCS80USART8251Adapter(
            usart,
            base_port,
            interrupt_source=interrupt_source,
            interrupt_opcode=interrupt_opcode,
        )
        usart.set_machine_clock_hz(self.clock.frequency_hz)
        self.io.map(base_port, adapter, name="8251-data")
        self.io.map(base_port + 1, adapter, name="8251-control")
        adapter.add_interrupt_observer(self._8251_interrupt)
        self.add_device("serial8251", adapter)
        return usart

    def _8251_interrupt(self) -> None:
        adapter = self.devices.get("serial8251")
        if adapter is None:
            return
        self.cpu.request_interrupt(adapter.interrupt_opcode)

    def connect_8251_clock(self, *, counter: int = 0) -> None:
        """Route one 8253 rising-edge output to the attached 8251 clock input."""
        pit_adapter = self.devices.get("pit8253")
        usart_adapter = self.devices.get("serial8251")
        if pit_adapter is None or usart_adapter is None:
            raise ValueError("both 8253 and 8251 must be attached")
        if counter not in (0, 1, 2):
            raise ValueError("8253 counter must be 0..2")
        pit = pit_adapter.pit
        usart = usart_adapter.usart
        usart.clock_hz = (
            pit.clock_hz // max(1, pit.reload[counter]) if pit.reload[counter] else usart.clock_hz
        )
        usart.use_external_clock(True)
        pit.add_rising_edge_observer(counter, usart.clock_edge)

    def attach_8253(
        self,
        *,
        base_port: int = 0x00,
        clock_hz: int | None = None,
        pit: Intel8253 | None = None,
        interrupt_counter: int | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8253:
        """Attach an 8253 through a four-port MCS-80 I/O window.

        When ``interrupt_counter`` is supplied, rising edges from that counter
        are routed to the CPU's external interrupt input using the configured
        opcode.  The routing is intentionally optional because historical
        boards commonly inserted an interrupt controller between the PIT and
        CPU rather than wiring the PIT directly.
        """
        if "pit8253" in self.devices:
            raise ValueError("8253 already attached")
        if clock_hz is None:
            clock_hz = self.clock.frequency_hz
        pit = pit or Intel8253(clock_hz=clock_hz)
        adapter = Intel8253Adapter(
            pit,
            base_port,
            interrupt_counter=interrupt_counter,
            interrupt_opcode=interrupt_opcode,
            interrupt_callback=self._8253_interrupt if interrupt_counter is not None else None,
        )
        for offset in range(4):
            self.io.map(base_port + offset, adapter, name=f"8253-{offset}")
        self.add_device("pit8253", adapter)
        return pit

    def _8253_interrupt(self) -> None:
        adapter = self.devices.get("pit8253")
        if adapter is None:
            return
        self.cpu.request_interrupt(adapter.interrupt_opcode)

    def attach_8254(
        self, *, base_port: int = 0x40, clock_hz: int | None = None, pit: Intel8254 | None = None
    ) -> Intel8254:
        if "pit8254" in self.devices:
            raise ValueError("8254 already attached")
        pit = pit or Intel8254(clock_hz=clock_hz or self.clock.frequency_hz)
        adapter = Intel8254Adapter(pit, base_port)
        for offset in range(4):
            self.io.map(base_port + offset, adapter, name=f"8254-{offset}")
        self.add_device("pit8254", adapter)
        return pit

    def attach_8255(self, *, base_port: int = 0x60, ppi: Intel8255 | None = None) -> Intel8255:
        if "ppi8255" in self.devices:
            raise ValueError("8255 already attached")
        ppi = ppi or Intel8255()
        adapter = Intel8255Adapter(ppi, base_port)
        for offset in range(4):
            self.io.map(base_port + offset, adapter, name=f"8255-{offset}")
        self.add_device("ppi8255", adapter)
        return ppi

    def attach_8259(self, *, base_port: int = 0x20, pic: Intel8259 | None = None) -> Intel8259:
        if "pic8259" in self.devices:
            raise ValueError("8259 already attached")
        pic = pic or Intel8259()
        adapter = Intel8259Adapter(pic, base_port)
        self.io.map(base_port, adapter, name="8259-command")
        self.io.map(base_port + 1, adapter, name="8259-data")
        pic.add_interrupt_observer(
            lambda asserted: (
                self.cpu.request_interrupt(pic.acknowledge() or 0xFF) if asserted else None
            )
        )
        self.add_device("pic8259", adapter)
        return pic

    def attach_8237(self, *, base_port: int = 0x00, dma: Intel8237 | None = None) -> Intel8237:
        if "dma8237" in self.devices:
            raise ValueError("8237 already attached")
        dma = dma or Intel8237()
        adapter = Intel8237Adapter(dma, base_port)
        for offset in range(16):
            self.io.map(base_port + offset, adapter, name=f"8237-{offset}")
        self.add_device("dma8237", adapter)
        return dma

    def attach_8257(self, *, base_port: int = 0x00, dma: Intel8257 | None = None) -> Intel8257:
        if "dma8257" in self.devices:
            raise ValueError("8257 already attached")
        dma = dma or Intel8257()
        adapter = Intel8237Adapter(dma, base_port)
        for offset in range(16):
            self.io.map(base_port + offset, adapter, name=f"8257-{offset}")
        self.add_device("dma8257", adapter)
        return dma

    @classmethod
    def create(
        cls,
        *,
        program: bytes = b"",
        clock_hz: int = 2_000_000,
        serial_8250_port: int | None = None,
        serial_8250_clock_hz: int | None = None,
        serial_8250_interrupt_opcode: int = 0xFF,
        serial_8251_port: int | None = None,
        serial_8251_clock_hz: int | None = None,
        serial_8251_interrupt_source: str = MCS80USART8251Adapter.INTERRUPT_RX,
        serial_8251_interrupt_opcode: int = 0xFF,
        timer_8253_port: int | None = None,
        timer_8253_clock_hz: int | None = None,
        timer_8253_interrupt_counter: int | None = None,
        timer_8253_interrupt_opcode: int = 0xFF,
    ) -> "Intel8080Machine":
        if len(program) > 0x10000:
            raise ValueError("8080 program exceeds 64 KiB")
        memory = MemoryBus(16)
        ram = RAM(0x10000)
        if program:
            ram.data[: len(program)] = program
        memory.map(0x0000, 0xFFFF, ram, name="RAM")
        io = IOBus(8)
        bus = MCS80Bus(memory=memory, io=io)
        machine = cls(memory=memory, io=io, clock=Clock(clock_hz), bus=bus)
        if serial_8250_port is not None:
            machine.attach_8250(
                base_port=serial_8250_port,
                clock_hz=serial_8250_clock_hz,
                interrupt_opcode=serial_8250_interrupt_opcode,
            )
        if serial_8251_port is not None:
            machine.attach_8251(
                base_port=serial_8251_port,
                clock_hz=serial_8251_clock_hz,
                interrupt_source=serial_8251_interrupt_source,
                interrupt_opcode=serial_8251_interrupt_opcode,
            )
        if timer_8253_port is not None:
            machine.attach_8253(
                base_port=timer_8253_port,
                clock_hz=timer_8253_clock_hz,
                interrupt_counter=timer_8253_interrupt_counter,
                interrupt_opcode=timer_8253_interrupt_opcode,
            )
        return machine
