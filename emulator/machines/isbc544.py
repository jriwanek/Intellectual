# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, cast

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.machine import Machine
from emulator.cpu.intel8085 import Intel8085
from emulator.devices.io8155 import Intel8155, Intel8155IOAdapter, Intel8155MemoryAdapter
from emulator.devices.isbc544_decoder import IntelISBC544IODecoder
from emulator.devices.mcs80 import MCS80Bus
from emulator.devices.peripherals825x import Intel8259, Intel8259Adapter
from emulator.devices.pit8253 import Intel8253, Intel8253Adapter
from emulator.devices.ram import RAM
from emulator.devices.rom import ROM
from emulator.devices.usart8251 import Intel8251A
from emulator.devices.usart8251_adapter import MCS80USART8251Adapter


class IntelISBC544Machine(Machine):
    """Functional iSBC 544 board composition around an Intel 8085A.

    This composition follows the documented August 1978 board reference for
    the standard on-board configuration: four 8251A USARTs at D0-D7, two
    8253 PITs at D8-DF, the 8259 at E6-E7, and the 8155 at E8-ED.  E4/E5
    control the master-mode latch.  The A50/A32 decode boundary is exposed
    through ``io_control`` and the CPU-visible I/O acknowledge is modeled as
    an immediate READY path for on-board I/O.

    Multibus electrical arbitration, the 8202 dynamic-RAM controller, and
    board-level analogue timing are intentionally outside this composition.
    """

    USART_PORTS = (0xD0, 0xD2, 0xD4, 0xD6)
    PIT_BASES = (0xD8, 0xDC)
    PIC_BASE = 0xE6
    PPI_BASE = 0xE8
    SERIAL_IRQ_BASE = 0
    MASTER_SET = 0xE4
    MASTER_RESET = 0xE5
    ROM_END = 0x1FFF
    STATIC_RAM_BASE = 0x7F00
    DYNAMIC_RAM_BASE = 0x8000
    DYNAMIC_RAM_END = 0xBFFF

    def __init__(self, *, memory: MemoryBus, io: IOBus, clock: Clock, bus: MCS80Bus) -> None:
        self.mcs80_bus = bus
        self.io_control = IntelISBC544IODecoder()
        self.master_mode = False
        self.io_ack = False
        self.io_bus_allow = False
        self.on_board_io = False
        self._devices_by_name: dict[str, object] = {}
        super().__init__(cpu=Intel8085(bus), memory=memory, io=io, clock=clock)

    @classmethod
    def create(cls, *, program: bytes = b"", clock_hz: int = 3_000_000) -> "IntelISBC544Machine":
        if len(program) > 0x2000:
            raise ValueError("iSBC 544 EPROM image exceeds the two 2716 socket window")
        memory = MemoryBus(16)
        rom_data = program + bytes(0x2000 - len(program))
        memory.map(0x0000, 0x1FFF, ROM(rom_data), name="iSBC544-EPROM")
        memory.map(0x2000, 0x7EFF, RAM(0x5F00), name="iSBC544-unassigned")
        memory.map(0x8000, 0xBFFF, RAM(0x4000), name="iSBC544-dynamic-RAM")
        memory.map(0xC000, 0xFFFF, RAM(0x4000), name="iSBC544-system-space")
        io = IOBus(8)
        bus = MCS80Bus(memory=memory, io=io)
        machine = cls(memory=memory, io=io, clock=Clock(clock_hz), bus=bus)
        machine._attach_board_devices()
        return machine

    def _map(self, port: int, device, name: str) -> None:
        self.io.map(port, device, name=name)

    def _attach_board_devices(self) -> None:
        # Four 8251A USARTs.  Their interrupt outputs feed IRQ0-IRQ3 of the
        # 8259, matching the board's four independent serial channels.
        self.usarts: list[Intel8251A] = []
        self.usart_adapters: list[MCS80USART8251Adapter] = []
        for index, base in enumerate(self.USART_PORTS):
            usart = Intel8251A(clock_hz=self.clock.frequency_hz)
            adapter = MCS80USART8251Adapter(
                usart,
                base,
                interrupt_source=MCS80USART8251Adapter.INTERRUPT_BOTH,
            )
            self._map(base, adapter, name=f"iSBC544-8251-{index}-data")
            self._map(base + 1, adapter, name=f"iSBC544-8251-{index}-control")
            adapter.add_interrupt_line_observer(
                lambda source, asserted, index=index: self._set_serial_irq(index, source, asserted)
            )
            self.usarts.append(usart)
            self.usart_adapters.append(adapter)
            self.add_device(f"serial8251_{index}", adapter)

        # Two 8253s provide six counters.  Counters 0-2 generate the first
        # three USART baud clocks; counter 0 of the second PIT generates the
        # fourth.  The remaining counters remain available to software.
        self.pits: list[Intel8253] = []
        self.pit_adapters: list[Intel8253Adapter] = []
        for index, base in enumerate(self.PIT_BASES):
            pit = Intel8253(clock_hz=1_228_800)
            adapter = Intel8253Adapter(pit, base)
            for offset in range(4):
                self._map(base + offset, adapter, name=f"iSBC544-8253-{index}-{offset}")
            self.pits.append(pit)
            self.pit_adapters.append(adapter)
            self.add_device(f"pit8253_{index}", adapter)

        self.pits[0].add_rising_edge_observer(0, self.usarts[0].clock_edge)
        self.pits[0].add_rising_edge_observer(1, self.usarts[1].clock_edge)
        self.pits[0].add_rising_edge_observer(2, self.usarts[2].clock_edge)
        self.pits[1].add_rising_edge_observer(0, self.usarts[3].clock_edge)
        self.pits[1].add_rising_edge_observer(2, self._pit_timer_interrupt)

        self.pic = Intel8259()
        self.pic_adapter = Intel8259Adapter(self.pic, self.PIC_BASE)
        self._map(self.PIC_BASE, self.pic_adapter, name="iSBC544-8259-command")
        self._map(self.PIC_BASE + 1, self.pic_adapter, name="iSBC544-8259-data")
        self.pic.add_interrupt_observer(self._pic_interrupt)
        self.serial_irq_lines = tuple((index * 2, index * 2 + 1) for index in range(4))
        self.add_device("pic8259", self.pic_adapter)

        self.ppi = Intel8155()
        self.ppi_io = Intel8155IOAdapter(self.ppi, self.PPI_BASE)
        for offset in range(6):
            self._map(self.PPI_BASE + offset, self.ppi_io, name=f"iSBC544-8155-{offset}")
        self.ppi_memory = Intel8155MemoryAdapter(self.ppi)
        self.ppi.add_timer_observer(self._8155_timer_interrupt)
        self.memory.map(
            self.STATIC_RAM_BASE,
            self.STATIC_RAM_BASE + 0xFF,
            self.ppi_memory,
            name="iSBC544-8155-RAM",
        )
        self.add_device("ppi8155", self.ppi)

        self._devices_by_name.update(
            {
                "decoder": self.io_control,
                "pic": self.pic,
                "ppi": self.ppi,
            }
        )
        self.add_device("io_decoder", self.io_control)
        self._update_io_control(0x00)

    def _pit_timer_interrupt(self) -> None:
        self.cpu.assert_rst75(True)
        self.cpu.assert_rst75(False)

    def _8155_timer_interrupt(self, asserted: bool) -> None:
        self.cpu.assert_rst75(asserted)

    def _set_serial_irq(self, channel: int, source: str, asserted: bool) -> None:
        if not hasattr(self, "pic"):
            return
        line = channel * 2 + (1 if source == MCS80USART8251Adapter.INTERRUPT_TX else 0)
        self.pic.set_irq(line, asserted)

    def _pic_interrupt(self, asserted: bool) -> None:
        if asserted:
            self.cpu.request_interrupt(self.pic.acknowledge() or 0xFF)

    def _update_io_control(self, port: int) -> None:
        self.io_control.decode_port(port)
        self.on_board_io = self.io_control.selected_device is not None
        self.io_ack = self.on_board_io
        self.io_bus_allow = self.on_board_io

    @property
    def ioack(self) -> bool:
        """CPU-visible I/O acknowledge for the currently decoded port."""
        return self.io_ack

    @property
    def ioba(self) -> bool:
        """I/O Bus Allow state for the currently decoded on-board I/O port."""
        return self.io_bus_allow

    @property
    def onbd(self) -> bool:
        """On-board I/O decode state."""
        return self.on_board_io

    def io_read(self, port: int) -> int:
        self._update_io_control(port)
        return self.io.read(port)

    def io_write(self, port: int, value: int) -> None:
        self._update_io_control(port)
        if port == self.MASTER_SET:
            self.master_mode = True
            return
        if port == self.MASTER_RESET:
            self.master_mode = False
            return
        self.io.write(port, value)

    def reset(self) -> None:
        self.master_mode = False
        self.io_ack = False
        self.io_bus_allow = False
        self.on_board_io = False
        self.io_control.reset()
        self.mcs80_bus.reset_bus()
        super().reset()

    def save_state(self) -> dict[str, object]:
        state = super().save_state()
        state.update(
            {
                "master_mode": self.master_mode,
                "io_ack": self.io_ack,
                "io_bus_allow": self.io_bus_allow,
                "on_board_io": self.on_board_io,
                "io_control": self.io_control.save_state(),
                "mcs80_bus": self.mcs80_bus.save_state(),
            }
        )
        return state

    def load_state(self, state: dict[str, object]) -> None:
        super().load_state(state)
        self.master_mode = bool(state.get("master_mode", False))
        self.io_ack = bool(state.get("io_ack", False))
        self.io_bus_allow = bool(state.get("io_bus_allow", False))
        self.on_board_io = bool(state.get("on_board_io", False))
        self.io_control.load_state(cast(dict[str, Any], state.get("io_control", {})))
        self.mcs80_bus.load_state(cast(dict[str, Any], state.get("mcs80_bus", {})))
