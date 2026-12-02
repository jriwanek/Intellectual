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
from emulator.cpu.intel8085.timing import Intel8085TimingEvent
from emulator.devices.clock8224 import Intel8224
from emulator.devices.crt8275 import Intel8275, Intel8275IOAdapter
from emulator.devices.crt8276 import Intel8276, Intel8276IOAdapter
from emulator.devices.fdc8271 import Intel8271, Intel8271IOAdapter
from emulator.devices.fdc8272 import Intel8272, Intel8272IOAdapter
from emulator.devices.io8155 import (
    Intel8155,
    Intel8155IOAdapter,
    Intel8155MemoryAdapter,
    Intel8156,
    Intel8156H,
    Intel8156IOAdapter,
    Intel8156MemoryAdapter,
)
from emulator.devices.io8355 import Intel8355, Intel8355IOAdapter, Intel8355MemoryAdapter
from emulator.devices.io8755 import (
    Intel8755,
    Intel8755A,
    Intel8755IOAdapter,
    Intel8755MemoryAdapter,
)
from emulator.devices.keyboard8278 import Intel8278, Intel8278IOAdapter
from emulator.devices.keyboard8279 import Intel8279, Intel8279IOAdapter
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
from emulator.devices.ram8185 import Intel8185, Intel8185MemoryAdapter
from emulator.devices.sdlc8273 import Intel8273, Intel8273IOAdapter
from emulator.devices.uart8250 import Intel8250
from emulator.devices.uart8250_adapter import MCS80UART8250Adapter
from emulator.devices.usart8251 import Intel8251A
from emulator.devices.usart8251_adapter import MCS80USART8251Adapter


class Intel8085Machine(Machine):
    """Generic MCS-80/85 machine composition centered on an Intel 8085.

    Peripheral mappings are deliberately configurable because the 8085 does
    not prescribe a universal 8250 I/O address assignment.  This class keeps
    the same generic MCS-80 bus boundary used by the 8080 composition while
    providing the 8085-specific interrupt inputs through the CPU core.
    """

    def __init__(self, *, memory: MemoryBus, io: IOBus, clock: Clock, bus: MCS80Bus) -> None:
        self.mcs80_bus = bus
        super().__init__(cpu=Intel8085(bus), memory=memory, io=io, clock=clock)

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

    def attach_8185(
        self,
        *,
        ram_base: int = 0x0000,
        device: Intel8185 | None = None,
    ) -> Intel8185:
        """Attach an Intel 8185/8185-2 to the 8085 multiplexed memory bus.

        Intel documents the 8185 as a direct 8085A interface: ALE latches
        AD0-AD7/A8/A9 and CE1/CE2, while CS remains a live decode input.
        The conventional memory adapter supplies normal MemoryBus accesses;
        :meth:`drive_8185_timing` exposes the corresponding pin-level ALE,
        RD and WR boundary for cycle-accurate sessions.

        The live CS boundary is the mapped 1 KiB window; a more specific
        decoder remains a board-specific concern rather than an assumption of
        the generic 8085 machine.
        """
        if "ram8185" in self.devices:
            raise ValueError("8185 already attached")
        if not 0 <= ram_base <= self.memory.address_limit - 0x3FF:
            raise ValueError("8185 RAM base outside memory bus")
        device = device or Intel8185()
        self.memory.map(ram_base, ram_base + 0x3FF, Intel8185MemoryAdapter(device), name="8185-RAM")
        self.add_device("ram8185", device)
        self._8185_ram_base = ram_base
        return device

    def drive_8185_timing(self, event: Intel8085TimingEvent) -> None:
        """Apply one externally visible 8085 timing event to an attached 8185.

        This is intentionally a bridge rather than an invented board-level
        decoder.  CE1 follows the documented 8085 IO/M connection and CE2 is
        asserted; CS is decoded only against the explicitly selected 1 KiB
        window.  ALE latches the address, while RD/WR are left as live cycle
        controls.
        """
        device = self.devices.get("ram8185")
        if not isinstance(device, Intel8185):
            return
        address = int(getattr(event, "address", 0)) & 0xFFFF
        ram_base = int(getattr(self, "_8185_ram_base", 0))
        in_window = ram_base <= address <= ram_base + 0x3FF
        selected = in_window
        if bool(getattr(event, "ale", False)):
            device.latch_address(
                address & 0xFF,
                (address >> 8) & 1,
                (address >> 9) & 1,
                ce1=bool(getattr(event, "io_m", 0)),
                ce2=True,
            )
        device.set_cs(not selected)

    def attach_8250(
        self,
        *,
        base_port: int = 0x00,
        clock_hz: int | None = None,
        uart: Intel8250 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8250:
        """Attach an 8250 using a configurable eight-port I/O window."""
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
        self.cpu.request_intr(adapter.interrupt_opcode)

    def attach_8251(
        self,
        *,
        base_port: int = 0x00,
        clock_hz: int | None = None,
        usart: Intel8251A | None = None,
        interrupt_source: str = MCS80USART8251Adapter.INTERRUPT_RX,
        interrupt_opcode: int = 0xFF,
        interrupt_input: str = "intr",
    ) -> Intel8251A:
        """Attach an 8251/8251A using a configurable two-port I/O window.

        The default and currently supported board-level CPU connection is the
        8085 INTR input.  This is deliberately explicit so future boards can
        add other interrupt routing without silently changing this wiring.
        """
        if interrupt_input != "intr":
            raise ValueError("8085 8251 integration currently supports only INTR")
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
        self.cpu.request_intr(adapter.interrupt_opcode)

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
        self.cpu.request_intr(adapter.interrupt_opcode)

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

    def attach_8155(
        self,
        *,
        base_port: int = 0xE8,
        ram_base: int = 0x0000,
        device: Intel8155 | None = None,
    ) -> Intel8155:
        """Attach an Intel 8155/8155H with its six I/O registers and 256-byte RAM.

        The logical mappings are configurable because historical 8085 systems
        used different address decoding.  The device itself remains a shared
        RAM/PPI/timer object, while separate adapters expose its memory and I/O
        portions to the common buses.
        """
        if "ppi8155" in self.devices:
            raise ValueError("8155 already attached")
        if not 0 <= ram_base <= self.memory.address_limit - 0xFF:
            raise ValueError("8155 RAM base outside memory bus")
        device = device or Intel8155()
        io_adapter = Intel8155IOAdapter(device, base_port)
        memory_adapter = Intel8155MemoryAdapter(device)
        for offset in range(6):
            self.io.map(base_port + offset, io_adapter, name=f"8155-{offset}")
        self.memory.map(ram_base, ram_base + 0xFF, memory_adapter, name="8155-RAM")
        self.add_device("ppi8155", device)
        return device

    def attach_8355(
        self,
        *,
        base_port: int = 0xE0,
        rom_base: int = 0x0000,
        device: Intel8355 | None = None,
    ) -> Intel8355:
        """Attach an Intel 8355 with its 2 KiB ROM and four I/O registers."""
        if "rom8355" in self.devices:
            raise ValueError("8355 already attached")
        if not 0 <= rom_base <= self.memory.address_limit - 0x7FF:
            raise ValueError("8355 ROM base outside memory bus")
        device = device or Intel8355()
        io_adapter = Intel8355IOAdapter(device, base_port)
        memory_adapter = Intel8355MemoryAdapter(device)
        for offset in range(4):
            self.io.map(base_port + offset, io_adapter, name=f"8355-{offset}")
        self.memory.map(rom_base, rom_base + 0x7FF, memory_adapter, name="8355-ROM")
        self.add_device("rom8355", device)
        return device

    def attach_8755(
        self,
        *,
        base_port: int = 0xE0,
        rom_base: int = 0x0000,
        device: Intel8755 | Intel8755A | None = None,
    ) -> Intel8755 | Intel8755A:
        """Attach an Intel 8755/8755A with its 2 KiB EPROM and four I/O registers."""
        if "rom8755" in self.devices:
            raise ValueError("8755 already attached")
        if not 0 <= rom_base <= self.memory.address_limit - 0x7FF:
            raise ValueError("8755 ROM base outside memory bus")
        device = device or Intel8755A()
        io_adapter = Intel8755IOAdapter(device, base_port)
        memory_adapter = Intel8755MemoryAdapter(device)
        for offset in range(4):
            self.io.map(base_port + offset, io_adapter, name=f"8755-{offset}")
        self.memory.map(rom_base, rom_base + 0x7FF, memory_adapter, name="8755-ROM")
        self.add_device("rom8755", device)
        return device

    def attach_8271(
        self,
        *,
        base_port: int = 0x80,
        device: Intel8271 | None = None,
    ) -> Intel8271:
        """Attach an Intel 8271 through its five logical CPU interface windows."""
        if "fdc8271" in self.devices:
            raise ValueError("8271 already attached")
        device = device or Intel8271()
        adapter = Intel8271IOAdapter(device, base_port)
        self.io.map(base_port, adapter, name="8271-command-status")
        self.io.map(base_port + 1, adapter, name="8271-parameter-result")
        self.io.map(base_port + 2, adapter, name="8271-reset")
        self.io.map(base_port + 3, adapter, name="8271-reserved")
        self.io.map(base_port + 4, adapter, name="8271-data")
        device.add_interrupt_observer(self._8271_interrupt)
        self.add_device("fdc8271", adapter)
        return device

    def _8271_interrupt(self) -> None:
        adapter = self.devices.get("fdc8271")
        if adapter is None:
            return
        self.cpu.request_intr(0xFF)

    def attach_8272(
        self,
        *,
        base_port: int = 0xF4,
        device: Intel8272 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8272:
        """Attach an Intel 8272/8272A through its two CPU-visible registers."""
        if "fdc8272" in self.devices:
            raise ValueError("8272 already attached")
        device = device or Intel8272()
        adapter = Intel8272IOAdapter(device, base_port)
        self.io.map(base_port, adapter, name="8272-status")
        self.io.map(base_port + 1, adapter, name="8272-data")
        device.add_interrupt_observer(lambda: self.cpu.request_intr(interrupt_opcode))
        self.add_device("fdc8272", adapter)
        return device

    def attach_8273(
        self,
        *,
        base_port: int = 0x388,
        device: Intel8273 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8273:
        """Attach an Intel 8273 SDLC controller through a logical I/O window."""
        if "sdlc8273" in self.devices:
            raise ValueError("8273 already attached")
        device = device or Intel8273()
        adapter = Intel8273IOAdapter(device, base_port)
        for offset in range(5):
            self.io.map(base_port + offset, cast(Any, adapter), name=f"8273-{offset}")
        device.add_interrupt_observer(lambda: self.cpu.request_intr(interrupt_opcode))
        self.add_device("sdlc8273", adapter)
        return device

    def attach_8276(
        self,
        *,
        base_port: int = 0xF0,
        device: Intel8276 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8276:
        """Attach an Intel 8276 through a logical data/status I/O window."""
        if "crt8276" in self.devices:
            raise ValueError("8276 already attached")
        device = device or Intel8276()
        adapter = Intel8276IOAdapter(device, base_port)
        self.io.map(base_port, cast(Any, adapter), name="8276-data")
        self.io.map(base_port + 1, cast(Any, adapter), name="8276-status")
        device.add_interrupt_observer(lambda: self.cpu.request_intr(interrupt_opcode))
        self.add_device("crt8276", adapter)
        return device

    def attach_8275(
        self,
        *,
        base_port: int = 0x80,
        device: Intel8275 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8275:
        """Attach an Intel 8275 through its two CPU-visible ports."""
        if "crt8275" in self.devices:
            raise ValueError("8275 already attached")
        device = device or Intel8275()
        adapter = Intel8275IOAdapter(device, base_port)
        self.io.map(base_port, adapter, name="8275-parameter")
        self.io.map(base_port + 1, adapter, name="8275-command-status")
        device.add_interrupt_observer(lambda: self.cpu.request_intr(interrupt_opcode))
        self.add_device("crt8275", adapter)
        return device

    def attach_8278(
        self,
        *,
        base_port: int = 0xF8,
        device: Intel8278 | None = None,
        interrupt_opcode: int = 0xFF,
    ) -> Intel8278:
        """Attach an Intel 8278 through its logical data/command ports."""
        if "keyboard8278" in self.devices:
            raise ValueError("8278 already attached")
        device = device or Intel8278()
        adapter = Intel8278IOAdapter(device, base_port)
        self.io.map(base_port, adapter, name="8278-data")
        self.io.map(base_port + 1, adapter, name="8278-command-status")
        device.add_interrupt_observer(lambda: self.cpu.request_intr(interrupt_opcode))
        self.add_device("keyboard8278", adapter)
        return device

    def attach_8279(
        self,
        *,
        base_port: int = 0x80,
        device: Intel8279 | None = None,
    ) -> Intel8279:
        """Attach an Intel 8279 through its two CPU-visible ports."""
        if "keyboard8279" in self.devices:
            raise ValueError("8279 already attached")
        device = device or Intel8279()
        adapter = Intel8279IOAdapter(device, base_port)
        self.io.map(base_port, adapter, name="8279-data")
        self.io.map(base_port + 1, adapter, name="8279-command-status")
        device.add_interrupt_observer(self._8279_interrupt)
        self.add_device("keyboard8279", adapter)
        return device

    def _8279_interrupt(self) -> None:
        adapter = self.devices.get("keyboard8279")
        if adapter is None:
            return
        self.cpu.request_intr(0xFF)

    def attach_8156(
        self,
        *,
        base_port: int = 0xE8,
        ram_base: int = 0x0000,
        device: Intel8156 | Intel8156H | None = None,
    ) -> Intel8156 | Intel8156H:
        """Attach an Intel 8156/8156H with its six I/O registers and 256-byte RAM.

        The 8156 differs from the 8155 only at the chip-enable pin: CE is
        active high.  The common bus mapping therefore exposes the same
        logical memory/I/O windows, while CE may be controlled through the
        returned device for board-level decoding.
        """
        if "ppi8156" in self.devices:
            raise ValueError("8156 already attached")
        if not 0 <= ram_base <= self.memory.address_limit - 0xFF:
            raise ValueError("8156 RAM base outside memory bus")
        device = device or Intel8156()
        io_adapter = Intel8156IOAdapter(device, base_port)
        memory_adapter = Intel8156MemoryAdapter(device)
        for offset in range(6):
            self.io.map(base_port + offset, io_adapter, name=f"8156-{offset}")
        self.memory.map(ram_base, ram_base + 0xFF, memory_adapter, name="8156-RAM")
        self.add_device("ppi8156", device)
        return device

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
        clock_hz: int = 3_000_000,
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
        serial_8251_interrupt_input: str = "intr",
    ) -> "Intel8085Machine":
        if len(program) > 0x10000:
            raise ValueError("8085 program exceeds 64 KiB")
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
                interrupt_input=serial_8251_interrupt_input,
            )
        if timer_8253_port is not None:
            machine.attach_8253(
                base_port=timer_8253_port,
                clock_hz=timer_8253_clock_hz,
                interrupt_counter=timer_8253_interrupt_counter,
                interrupt_opcode=timer_8253_interrupt_opcode,
            )
        return machine
