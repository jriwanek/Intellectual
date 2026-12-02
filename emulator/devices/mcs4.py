# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.device import Device


class RAM4002(Device):
    name = "4002"

    def __init__(self):
        self.data = [[0] * 16 for _ in range(4)]
        self.status = [0] * 4
        self.output = 0

    def read(self, register, character):
        return self.data[register & 3][character & 15]

    def write(self, register, character, value):
        self.data[register & 3][character & 15] = value & 15

    def read_status(self, status):
        return self.status[status & 3]

    def write_status(self, status, value):
        self.status[status & 3] = value & 15

    def read_port(self):
        return self.output

    def write_port(self, value):
        self.output = value & 15

    def reset(self):
        self.__init__()

    def save_state(self):
        return {"data": [x[:] for x in self.data], "status": self.status[:], "output": self.output}

    def load_state(self, s):
        self.data = [list(x) for x in s["data"]]
        self.status = list(s["status"])
        self.output = s["output"] & 15


class ROM4001(Device):
    """Intel 4001 256 x 8 mask ROM with a four-bit I/O port.

    The mask-programmed ROM contents are represented as mutable bytes so a
    machine configuration can load a historical ROM image.  The four I/O
    lines are represented by an input latch and output latch; the device does
    not attempt to model transistor-level metal options such as fixed input
    polarity.
    """

    name = "4001"

    def __init__(self, program=b"", io_input=0, chip=0):
        if len(program) > 256:
            raise ValueError("4001 program memory cannot exceed 256 bytes")
        if not 0 <= chip <= 15:
            raise ValueError("4001 chip must be 0..15")
        self.program = bytearray(256)
        self.program[: len(program)] = program
        self.io_input = io_input & 0xF
        self.io_output = 0
        self.chip = chip

    def read_program(self, address):
        return self.program[address & 0xFF]

    def write_program(self, address, value):
        raise TypeError("4001 ROM contents are mask-programmed and read-only")

    def read_io(self):
        return self.io_input

    def write_io(self, value):
        self.io_output = value & 0xF

    def set_io_input(self, value):
        self.io_input = value & 0xF

    def peek(self, port=0):
        if port == 0:
            return self.io_input
        if port == 1:
            return self.io_output
        if 2 <= port <= 257:
            return self.program[port - 2]
        raise ValueError("4001 peek port must be 0, 1, or a ROM offset 2..257")

    def reset(self):
        self.io_output = 0

    def save_state(self):
        return {
            "program": list(self.program),
            "io_input": self.io_input,
            "io_output": self.io_output,
            "chip": self.chip,
        }

    def load_state(self, state):
        program = list(state["program"])
        if len(program) != 256:
            raise ValueError("invalid 4001 ROM state")
        self.program = bytearray(v & 0xFF for v in program)
        self.io_input = int(state["io_input"]) & 0xF
        self.io_output = int(state["io_output"]) & 0xF
        self.chip = int(state["chip"]) & 0xF


class MCS4Bus:
    def __init__(self, program=b"", ram_banks=1):
        if len(program) > 4096:
            raise ValueError("4004 program memory cannot exceed 4096 bytes")
        if not 1 <= ram_banks <= 8:
            raise ValueError("ram_banks must be 1..8")
        self.program = bytearray(4096)
        self.program[: len(program)] = program
        self.program_write_memory = bytearray(4096)
        self.program_write_page = 0xF
        self.program_write_half = True
        self.ram = [[RAM4002() for _ in range(4)] for _ in range(ram_banks)]
        self.rom_inputs = [0] * 16
        self.rom_outputs = [0] * 16
        self.rom_chips = {}
        self.rom_4308 = {}
        self.rom_io_readers = {}
        self.rom_io_writers = {}
        self.external_4265 = None
        self.external_4269 = None

    def attach_4269(self, device) -> None:
        """Attach an Intel 4269 at the documented CM-RAM address #1.

        The 4269 uses the MCS-40 SRC selection scheme with RAM address #1;
        the low SRC nibble selects its seven logical CPU-visible ports.
        Exact CM/X2 electrical timing remains outside this logical boundary.
        """
        if getattr(device, "name", None) != "4269":
            raise TypeError("MCS-4 bus requires an Intel4269 device")
        self.external_4269 = device

    def detach_4269(self):
        device = self.external_4269
        self.external_4269 = None
        return device

    def _4269_selected(self, src: int | None = None) -> bool:
        if self.external_4269 is None:
            return False
        value = int(src if src is not None else 0) & 0xFF
        return ((value >> 6) & 0x3) == 1 and ((value >> 4) & 0x3) == 1 and (value & 0xF) < 7

    def write_4269(self, value: int, src: int) -> bool:
        if self.external_4269 is None or not self._4269_selected(src):
            return False
        self.external_4269.src(int(src) & 0xF)
        self.external_4269.wrr(value)
        return True

    def read_4269(self, src: int) -> int | None:
        if self.external_4269 is None or not self._4269_selected(src):
            return None
        self.external_4269.src(int(src) & 0xF)
        return self.external_4269.rdr() & 0xF

    def execute_4269_io(self, operation: str, value: int, src: int) -> tuple[bool, int | None]:
        if self.external_4269 is None or not self._4269_selected(src):
            return False, None
        self.external_4269.src(int(src) & 0xF)
        return True, self.external_4269.io_instruction(operation, value)

    def write_4269_mode(self, value: int, src: int) -> bool:
        if self.external_4269 is None or not self._4269_selected(src):
            return False
        self.external_4269.src(int(src) & 0xF)
        self.external_4269.configure_modes_from_wro(value)
        return True

    def attach_4265(self, device) -> None:
        """Attach a 4265 for its documented MCS-4 memory/I/O operation path."""
        if getattr(device, "name", None) != "4265":
            raise TypeError("MCS-4 bus requires an Intel4265 device")
        self.external_4265 = device

    def detach_4265(self):
        device = self.external_4265
        self.external_4265 = None
        return device

    def _4265_memory_active(self) -> bool:
        return self.external_4265 is not None and getattr(
            self.external_4265, "mode", None
        ) == getattr(self.external_4265, "MEMORY_MODE", 12)

    def write_memory_port(self, value: int, address: int | None = None) -> bool:
        """Perform WRM through an attached 4265 when it owns CM-RAM mode 12."""
        if self.external_4265 is not None and self._4265_memory_active():
            if address is not None:
                self.external_4265.set_memory_address(address)
            return bool(self.external_4265.write_memory(self.external_4265.memory_address, value))
        return False

    def read_memory_port(self, address: int | None = None) -> int | None:
        if self.external_4265 is not None and self._4265_memory_active():
            if address is not None:
                self.external_4265.set_memory_address(address)
            return self.external_4265.read_memory()
        return None

    def select_memory_page_write(self, page: int, value: int, address: int | None = None) -> bool:
        if self.external_4265 is not None and self._4265_memory_active():
            if address is not None:
                self.external_4265.set_memory_address(address)
            return bool(self.external_4265.wr_page(page, value))
        return False

    def select_memory_page_read(self, page: int, address: int | None = None) -> int | None:
        if self.external_4265 is not None and self._4265_memory_active():
            if address is not None:
                self.external_4265.set_memory_address(address)
            return self.external_4265.rd_page(page)
        return None

    def set_program_write_page(self, page: int) -> None:
        """Select the external 256-byte page used by WPM."""
        page = int(page)
        if not 0 <= page < 16:
            raise ValueError("4004 program write page must be 0..15")
        self.program_write_page = page

    def write_program_memory_nibble(self, src: int, value: int) -> None:
        """Write one WPM nibble into the externally supplied program RAM page."""
        address = ((self.program_write_page & 0xF) << 8) | (int(src) & 0xFF)
        current = self.program_write_memory[address]
        if self.program_write_half:
            self.program_write_memory[address] = (current & 0xF0) | (int(value) & 0xF)
        else:
            self.program_write_memory[address] = (current & 0x0F) | ((int(value) & 0xF) << 4)
        self.program_write_half = not self.program_write_half

    def read_program_write_memory(self, src: int) -> int:
        address = ((self.program_write_page & 0xF) << 8) | (int(src) & 0xFF)
        return self.program_write_memory[address] & 0xFF

    def _read_attached_4308(self, address: int):
        address = int(address) & 0xFFF
        chip = (address >> 10) & 0x3
        rom = self.rom_4308.get(chip)
        return None if rom is None else rom.read_program(address & 0x3FF)

    def read_program(self, a):
        address = a & 0xFFF
        rom4308 = self._read_attached_4308(address)
        if rom4308 is not None:
            return rom4308
        chip = (address >> 8) & 0xF
        rom = self.rom_chips.get(chip)
        return rom.read_program(address & 0xFF) if rom is not None else self.program[address]

    def attach_rom_chip(self, rom):
        chip = int(rom.chip) & 0xF
        self.rom_chips[chip] = rom
        self.attach_rom_io_device(
            chip,
            read=lambda _chip, rom=rom: rom.read_io(),
            write=lambda _chip, value, rom=rom: rom.write_io(value),
        )

    def attach_4308(self, rom):
        """Attach one 4308 at its two-bit MCS-40 package select.

        Intel documents the 4308 as the functional equivalent of four 4001s.
        Its 1024-byte ROM window is selected by two chip-select bits, while
        the four-bit SRC I/O code selects one of its four ports.
        """
        if getattr(rom, "name", None) != "4308":
            raise TypeError("MCS-4 bus requires an Intel4308 device")
        chip = int(rom.chip)
        if not 0 <= chip < 4:
            raise ValueError("4308 chip must be 0..3")
        self.rom_4308[chip] = rom

    def detach_4308(self, chip: int):
        return self.rom_4308.pop(int(chip) & 3, None)

    def detach_rom_chip(self, chip):
        chip &= 0xF
        self.rom_chips.pop(chip, None)
        self.detach_rom_io_device(chip)

    def attach_rom_io_device(self, chip: int, *, read=None, write=None) -> None:
        chip &= 0x0F
        if read is not None:
            self.rom_io_readers[chip] = read
        if write is not None:
            self.rom_io_writers[chip] = write

    def detach_rom_io_device(self, chip: int, *, read: bool = True, write: bool = True) -> None:
        chip &= 0x0F
        if read:
            self.rom_io_readers.pop(chip, None)
        if write:
            self.rom_io_writers.pop(chip, None)

    def read_4308_io(self, src: int):
        code = int(src) & 0x0F
        rom = self.rom_4308.get((code >> 2) & 3)
        return None if rom is None else rom.read_io() & 15

    def write_4308_io(self, src: int, value: int) -> bool:
        code = int(src) & 0x0F
        rom = self.rom_4308.get((code >> 2) & 3)
        if rom is None:
            return False
        rom.write_io(value)
        return True

    def read_rom_io(self, chip):
        chip &= 0x0F
        reader = self.rom_io_readers.get(chip)
        return (int(reader(chip)) if reader is not None else self.rom_inputs[chip]) & 15

    def write_rom_io(self, chip, value):
        chip &= 0x0F
        value &= 15
        self.rom_outputs[chip] = value
        writer = self.rom_io_writers.get(chip)
        if writer is not None:
            writer(chip, value)

    def _dev(self, bank, chip):
        if bank >= len(self.ram):
            return None
        return self.ram[bank][chip & 3]

    def read_ram(self, b, c, r, ch):
        d = self._dev(b, c)
        return 0 if d is None else d.read(r, ch)

    def write_ram(self, b, c, r, ch, v):
        d = self._dev(b, c)
        if d:
            d.write(r, ch, v)

    def read_ram_status(self, b, c, r, s):
        d = self._dev(b, c)
        return 0 if d is None else d.read_status(s)

    def write_ram_status(self, b, c, r, s, v):
        d = self._dev(b, c)
        if d:
            d.write_status(s, v)

    def read_ram_port(self, b, c):
        d = self._dev(b, c)
        return 0 if d is None else d.read_port()

    def write_ram_port(self, b, c, v):
        d = self._dev(b, c)
        if d:
            d.write_port(v)
