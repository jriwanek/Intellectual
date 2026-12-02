# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from emulator.devices.device import Device
from emulator.devices.mcs4 import MCS4Bus


@dataclass(frozen=True, slots=True)
class MCS40BusCycleEvent:
    """Logical MCS-40 bus phase presented to a 4289-class interface.

    This is phase-accurate at the existing emulator timing-event boundary; it
    intentionally does not model analog propagation, negative-voltage levels,
    or pin slew times.
    """

    phase: str
    cycle: int
    pc: int
    address: int
    operation: str
    program_memory: bool
    io_read: bool
    io_write: bool
    f_l: bool
    program_address: int = 0


class MCS40Bus(MCS4Bus):
    """MCS-40 bus with the 4040's two 4-KiB ROM banks and 4289-style PM hooks."""

    def __init__(self, program: bytes = b"", ram_banks: int = 1):
        if len(program) > 8192:
            raise ValueError("4040 program memory cannot exceed 8192 bytes")
        super().__init__(b"", ram_banks=ram_banks)
        self.program = bytearray(8192)
        self.program[: len(program)] = program
        self.program_write_memory = bytearray(8192)
        self.program_write_page = 0x1F
        self.program_write_half = True
        # 4289 F/L starts low after reset; low selects the last four bits,
        # while the first RPM/WPM toggles it to the first four bits.
        self.rpm_first_half = True
        self.external_4289 = None

    def read_program_write_memory(self, src: int) -> int:
        address = ((self.program_write_page & 0x1F) << 8) | (int(src) & 0xFF)
        return self.program_write_memory[address] & 0xFF

    def set_program_write_page(self, page: int) -> None:
        page = int(page)
        if not 0 <= page < 32:
            raise ValueError("4040 program write page must be 0..31")
        self.program_write_page = page

    def write_program_memory_nibble(self, src: int, value: int) -> None:
        address = ((self.program_write_page & 0x1F) << 8) | (int(src) & 0xFF)
        current = self.program_write_memory[address]
        if self.program_write_half:
            self.program_write_memory[address] = (current & 0xF0) | (int(value) & 0xF)
        else:
            self.program_write_memory[address] = (current & 0x0F) | ((int(value) & 0xF) << 4)
        self.program_write_half = not self.program_write_half

    def describe_timing_cycle(
        self, opcode: int, pc: int, cycle: int, phase: str, program_address: int | None = None
    ) -> MCS40BusCycleEvent:
        """Describe one documented MCS-40 phase at the logical bus boundary.

        The 4289 timing diagram separates program-memory operations from the
        ordinary instruction fetch and I/O paths.  The CPU already exposes the
        A1-A3/M1-M2/X1-X3 phase sequence, so this method translates that
        sequence into a stable machine-facing bus description without adding
        undocumented electrical behavior.
        """
        opcode = int(opcode) & 0xFF
        operation = "FETCH"
        program_memory = False
        io_read = False
        io_write = False
        if opcode == 0x0E:
            operation = "RPM"
            program_memory = True
        elif opcode == 0xE3:
            operation = "WPM"
            program_memory = True
            io_write = True
        elif 0xE0 <= opcode <= 0xE7:
            operation = "I/O"
            io_write = True
        elif 0xE8 <= opcode <= 0xEF:
            operation = "I/O"
            io_read = True
        address = int(pc) & 0x1FFF if program_address is None else int(program_address) & 0x1FFF
        return MCS40BusCycleEvent(
            phase=str(phase),
            cycle=int(cycle),
            pc=int(pc) & 0xFFF,
            address=address,
            operation=operation,
            program_memory=program_memory,
            io_read=io_read,
            io_write=io_write,
            f_l=self.rpm_first_half,
            program_address=address,
        )

    def read_program(self, address: int) -> int:
        address = int(address) & 0x1FFF
        if self.external_4289 is not None:
            mapped = self.external_4289.read_mapped_program_word(address)
            if mapped is not None:
                return mapped
        rom4308 = self._read_attached_4308(address & 0xFFF)
        if rom4308 is not None:
            return rom4308
        return self.program[address]

    def read_program_memory(self, address: int) -> int:
        return self.program[address & 0x1FFF]

    def write_program_memory(self, address: int, value: int) -> None:
        self.program[address & 0x1FFF] = value & 0xFF

    def read_program_memory_nibble(self, rom_bank: int, src: int) -> int:
        address = ((rom_bank & 1) << 12) | (src & 0xFF)
        value = self.program[address]
        # The 4289 F/L output is low after reset.  Low selects the last four
        # bits; each RPM toggles F/L, so consecutive RPM instructions read
        # the low and high nibbles of the selected program byte.
        result = (value & 0x0F) if self.rpm_first_half else ((value >> 4) & 0x0F)
        self.rpm_first_half = not self.rpm_first_half
        return result


class Intel4289TimingAdapter:
    """Connect an existing phase-accurate 4040 timing stream to a 4289.

    The adapter translates the emulator's A1-A3/M1-M2/X1-X3 timing events to
    the logical 4289 pin boundary.  It does not claim to reproduce the analog
    -1/-5 V waveform or propagation delays shown in Intel's timing diagrams.
    """

    def __init__(self, interface):
        self.interface = interface
        self.events = ()

    def apply(
        self,
        bus: MCS40Bus,
        timing_events,
        opcode: int,
        pc: int,
        program_address: int | None = None,
        src: int | None = None,
    ):
        events = []
        if src is not None:
            self.interface.set_src(src)
        for event in timing_events:
            cycle = bus.describe_timing_cycle(
                opcode, pc, event.cycle, event.phase.value, program_address
            )
            events.append(cycle)
            self.interface.latch_address(cycle.address & 0xFFF)
            self.interface.set_cpu_pins(
                phi1=event.phase.value == "X1",
                phi2=event.phase.value in ("X2", "X3"),
                sync=event.phase.value == "A1",
                cm=cycle.program_memory or cycle.operation == "FETCH",
            )
            if cycle.program_memory:
                self.interface.program_memory_strobe = True
                self.interface.in_strobe = cycle.io_read
                self.interface.out_strobe = cycle.io_write
            else:
                self.interface.program_memory_strobe = False
                self.interface.in_strobe = cycle.io_read
                self.interface.out_strobe = cycle.io_write
        self.events = tuple(events)
        return self.events


class Intel4008:
    """Functional model of the MCS-4/40 4008 address-latching unit."""

    name = "4008"

    def __init__(self):
        self.address = 0
        self.io_port = 0
        self.phase = 0
        self.address_nibbles = [0, 0, 0]

    def reset(self):
        self.address = 0
        self.io_port = 0
        self.phase = 0
        self.address_nibbles = [0, 0, 0]

    def latch_address_nibble(self, value: int) -> None:
        self.address_nibbles[self.phase % 3] = value & 0xF
        self.phase = (self.phase + 1) % 3
        self.address = (
            (self.address_nibbles[0] << 8)
            | (self.address_nibbles[1] << 4)
            | self.address_nibbles[2]
        ) & 0xFFF

    def latch_address(self, address: int) -> None:
        self.address = address & 0xFFF
        self.address_nibbles = [
            (self.address >> 8) & 0xF,
            (self.address >> 4) & 0xF,
            self.address & 0xF,
        ]
        self.phase = 0

    def latch_io_port(self, port: int) -> None:
        self.io_port = port & 0xF

    def selected_page(self) -> int:
        return (self.address >> 8) & 0xF

    def save_state(self):
        return {
            "address": self.address,
            "io_port": self.io_port,
            "phase": self.phase,
            "address_nibbles": self.address_nibbles[:],
        }

    def load_state(self, state):
        nibbles = list(state["address_nibbles"])
        if len(nibbles) != 3:
            raise ValueError("invalid 4008 state")
        self.address = int(state["address"]) & 0xFFF
        self.io_port = int(state["io_port"]) & 0xF
        self.phase = int(state["phase"]) % 3
        self.address_nibbles = [v & 0xF for v in nibbles]

    def peek(self, selector=0):
        if selector == 0:
            return self.address
        if selector == 1:
            return self.io_port
        if selector == 2:
            return self.phase
        raise ValueError("4008 peek selector must be 0, 1, or 2")


class Intel4308(Device):
    """Intel 4308 1024 x 8 MCS-40 mask ROM with programmable four-bit I/O.

    The ROM address/package selection and four I/O lines are modeled at the
    externally useful logical level.  The real device used metal-mask options
    to define package selection and individual I/O behavior; those options are
    represented explicitly by constructor state rather than inferred from a
    machine configuration.
    """

    name = "4308"
    ROM_SIZE = 1024

    def __init__(
        self,
        program=b"",
        chip=0,
        io_modes=None,
        input_invert=None,
        output_invert=None,
        buffered_inputs=None,
        clear_on_strobe=None,
    ):
        if len(program) > self.ROM_SIZE:
            raise ValueError("4308 program memory cannot exceed 1024 bytes")
        if not 0 <= int(chip) <= 3:
            raise ValueError("4308 chip must be 0..3")
        self.program = bytearray(self.ROM_SIZE)
        self.program[: len(program)] = program
        self.chip = int(chip)
        self.io_modes = self._normalize_modes(io_modes)
        self.input_invert = self._normalize_flags(input_invert)
        self.output_invert = self._normalize_flags(output_invert)
        self.buffered_inputs = self._normalize_flags(buffered_inputs)
        self.clear_on_strobe = self._normalize_flags(clear_on_strobe)
        self.io_input = 0
        self.io_latched_input = 0
        self.io_output = 0
        self.strobe = False
        self.reset()

    @staticmethod
    def _normalize_modes(modes):
        values = ["input", "input", "input", "input"] if modes is None else list(modes)
        if len(values) != 4 or any(v not in ("input", "output") for v in values):
            raise ValueError("4308 io_modes must contain four input/output values")
        return values

    @staticmethod
    def _normalize_flags(flags):
        values = [False] * 4 if flags is None else [bool(v) for v in flags]
        if len(values) != 4:
            raise ValueError("4308 I/O option flags must contain four values")
        return values

    def read_program(self, address):
        return self.program[address & 0x3FF]

    def write_program(self, address, value):
        raise TypeError("4308 ROM contents are mask-programmed and read-only")

    def set_input(self, value):
        self.io_input = value & 0xF
        pass

    def _latch_inputs(self):
        value = 0
        for bit in range(4):
            if self.io_modes[bit] == "input":
                level = (self.io_input >> bit) & 1
                if level:
                    value |= 1 << bit
        self.io_latched_input = value

    def set_strobe(self, active):
        active = bool(active)
        rising = active and not self.strobe
        self.strobe = active
        if rising:
            self._latch_inputs()
        if active:
            for bit in range(4):
                if self.io_modes[bit] == "output" and self.clear_on_strobe[bit]:
                    self.io_output &= ~(1 << bit)

    def read_io(self):
        value = 0
        source = self.io_latched_input
        for bit in range(4):
            if self.io_modes[bit] == "input":
                if self.buffered_inputs[bit]:
                    level = (source >> bit) & 1
                else:
                    level = (self.io_input >> bit) & 1
                if self.input_invert[bit]:
                    level ^= 1
            else:
                level = (self.io_output >> bit) & 1
                if self.output_invert[bit]:
                    level ^= 1
            value |= level << bit
        return value

    def write_io(self, value):
        value &= 0xF
        for bit in range(4):
            if self.io_modes[bit] == "output":
                level = (value >> bit) & 1
                if level:
                    self.io_output |= 1 << bit
                else:
                    self.io_output &= ~(1 << bit)

    def clear_outputs(self):
        self.io_output = 0

    def peek(self, selector=0):
        if selector == 0:
            return self.read_io()
        if selector == 1:
            return self.io_input
        if selector == 2:
            return self.io_latched_input
        if selector == 3:
            return self.io_output
        if selector == 4:
            return int(self.strobe)
        if 5 <= selector <= 1028:
            return self.program[selector - 5]
        raise ValueError("4308 peek selector must be 0..4 or a ROM offset 5..1028")

    def reset(self):
        self.io_output = 0
        self.io_latched_input = 0
        self.strobe = False

    def save_state(self):
        return {
            "program": list(self.program),
            "chip": self.chip,
            "io_modes": self.io_modes[:],
            "input_invert": self.input_invert[:],
            "output_invert": self.output_invert[:],
            "buffered_inputs": self.buffered_inputs[:],
            "clear_on_strobe": self.clear_on_strobe[:],
            "io_input": self.io_input,
            "io_latched_input": self.io_latched_input,
            "io_output": self.io_output,
            "strobe": self.strobe,
        }

    def load_state(self, state):
        program = list(state["program"])
        if len(program) != self.ROM_SIZE:
            raise ValueError("invalid 4308 ROM state")
        self.program = bytearray(v & 0xFF for v in program)
        self.chip = int(state["chip"]) & 3
        self.io_modes = self._normalize_modes(state["io_modes"])
        self.input_invert = self._normalize_flags(state["input_invert"])
        self.output_invert = self._normalize_flags(state["output_invert"])
        self.buffered_inputs = self._normalize_flags(state["buffered_inputs"])
        self.clear_on_strobe = self._normalize_flags(state["clear_on_strobe"])
        self.io_input = int(state["io_input"]) & 0xF
        self.io_latched_input = int(state["io_latched_input"]) & 0xF
        self.io_output = int(state["io_output"]) & 0xF
        self.strobe = bool(state["strobe"])


class Intel4316(Device):
    """Intel 4316 2048 x 8 static MCS-40-era ROM.

    The ROM contents are mask-programmed.  The three chip-select inputs have
    mask-programmable active polarities; when all three inputs match those
    programmed levels, the device drives its eight-bit output.  Otherwise its
    outputs are high impedance for OR-tie memory expansion.
    """

    name = "4316"
    ROM_SIZE = 2048

    def __init__(self, program=b"", chip_select_active=(False, False, False)):
        if len(program) > self.ROM_SIZE:
            raise ValueError("4316 program memory cannot exceed 2048 bytes")
        levels = tuple(bool(v) for v in chip_select_active)
        if len(levels) != 3:
            raise ValueError("4316 chip_select_active must contain three levels")
        self.program = bytearray(self.ROM_SIZE)
        self.program[: len(program)] = program
        self.chip_select_active = levels
        self.chip_select_inputs = (False, False, False)

    def read_program(self, address: int) -> int:
        return self.program[int(address) & 0x7FF]

    def write_program(self, address: int, value: int) -> None:
        raise TypeError("4316 ROM contents are mask-programmed and read-only")

    def set_chip_selects(self, cs1: bool, cs2: bool, cs3: bool) -> None:
        self.chip_select_inputs = (bool(cs1), bool(cs2), bool(cs3))

    @property
    def selected(self) -> bool:
        return self.chip_select_inputs == self.chip_select_active

    def read_data(self, address: int) -> int | None:
        """Return ROM data when selected, or None for a high-impedance bus."""
        return self.read_program(address) if self.selected else None

    def bus_drive(self, address: int) -> int | None:
        return self.read_data(address)

    def peek(self, selector=0, index=0):
        selector = int(selector)
        if selector == 0:
            return int(self.selected)
        if selector == 1:
            return self.read_program(index)
        if selector == 2:
            return tuple(int(v) for v in self.chip_select_inputs)
        if selector == 3:
            return tuple(int(v) for v in self.chip_select_active)
        if selector == 4:
            return self.read_data(index)
        raise ValueError("4316 peek selector must be 0..4")

    def reset(self) -> None:
        self.chip_select_inputs = (False, False, False)

    def save_state(self):
        return {
            "program": list(self.program),
            "chip_select_active": list(self.chip_select_active),
            "chip_select_inputs": list(self.chip_select_inputs),
        }

    def load_state(self, state):
        program = list(state["program"])
        if len(program) != self.ROM_SIZE:
            raise ValueError("invalid 4316 ROM state")
        active = tuple(bool(v) for v in state["chip_select_active"])
        inputs = tuple(bool(v) for v in state["chip_select_inputs"])
        if len(active) != 3 or len(inputs) != 3:
            raise ValueError("invalid 4316 chip-select state")
        self.program = bytearray(int(v) & 0xFF for v in program)
        self.chip_select_active = active
        self.chip_select_inputs = inputs


class Intel4702(Device):
    """Intel 4702A 256 x 8 UV-EPROM.

    The normal read path is static and three-state.  Programming is exposed
    explicitly through ``program_byte()`` rather than being conflated with a
    normal memory write.  UV erase is represented as a complete-device erase.
    The model intentionally does not simulate programming-voltage waveforms,
    UV exposure physics, or pulse-width analog behavior.
    """

    name = "4702A"
    ROM_SIZE = 256
    ERASED_VALUE = 0xFF

    def __init__(self, program=b"", chip_select_active=False):
        if len(program) > self.ROM_SIZE:
            raise ValueError("4702A program memory cannot exceed 256 bytes")
        self.program = bytearray([self.ERASED_VALUE] * self.ROM_SIZE)
        self.program[: len(program)] = program
        self.chip_select_active = bool(chip_select_active)
        self.chip_select = False
        self.programming_enabled = False
        self.programming_data = self.ERASED_VALUE
        self.programming_address = 0
        self.programming_cycle = 0
        self.programming_elapsed_us = 0
        self.programming_active = False
        self.programming_cycle = 0
        self.programming_elapsed_us = 0
        self.programming_active = False

    def read_program(self, address: int) -> int:
        return self.program[int(address) & 0xFF]

    @property
    def selected(self) -> bool:
        return self.chip_select == self.chip_select_active

    def set_chip_select(self, level: bool) -> None:
        self.chip_select = bool(level)

    def read_data(self, address: int) -> int | None:
        return self.read_program(address) if self.selected else None

    def bus_drive(self, address: int) -> int | None:
        return self.read_data(address)

    def set_programming_enabled(self, enabled: bool) -> None:
        self.programming_enabled = bool(enabled)

    def program_byte(self, address: int, value: int) -> None:
        if not self.programming_enabled:
            raise RuntimeError("4702A programming is not enabled")
        address = int(address) & 0xFF
        value = int(value) & 0xFF
        self.programming_address = address
        self.programming_data = value
        # EPROM programming can only change erased 1-bits to programmed 0-bits.
        self.program[address] &= value

    def begin_programming_cycle(self, address: int, value: int) -> None:
        """Begin one modeled 4702A programming location sequence.

        Intel's Intellec 4/MOD 40 programmer documentation describes a
        programmer-level cycle of about 3.25 ms followed by the next cycle
        after a 15 ms interval, with 32 cycles applied to each location.
        Voltage waveforms are intentionally represented only by phase names.
        """
        if not self.programming_enabled:
            raise RuntimeError("4702A programming is not enabled")
        self.programming_address = int(address) & 0xFF
        self.programming_data = int(value) & 0xFF
        self.programming_cycle = 0
        self.programming_elapsed_us = 0
        self.programming_active = True

    def advance_programming(self, microseconds: int) -> str:
        """Advance the programmer timing model and return its current phase."""
        if not self.programming_active:
            return "idle"
        delta = int(microseconds)
        if delta < 0:
            raise ValueError("microseconds must not be negative")
        self.programming_elapsed_us += delta
        cycle_us = 3250
        interval_us = 15000
        if self.programming_elapsed_us < cycle_us:
            return "program"
        if self.programming_elapsed_us < interval_us:
            return "intercycle"
        self.programming_cycle += 1
        self.programming_elapsed_us -= interval_us
        self.program_byte(self.programming_address, self.programming_data)
        if self.programming_cycle >= 32:
            self.programming_active = False
            return "complete"
        return "program"

    def erase(self) -> None:
        self.program[:] = bytes([self.ERASED_VALUE]) * self.ROM_SIZE

    def peek(self, selector=0, index=0):
        selector = int(selector)
        if selector == 0:
            return int(self.selected)
        if selector == 1:
            return self.read_program(index)
        if selector == 2:
            return int(self.chip_select)
        if selector == 3:
            return int(self.programming_enabled)
        if selector == 4:
            return self.read_data(index)
        raise ValueError("4702A peek selector must be 0..4")

    def reset(self) -> None:
        self.chip_select = False
        self.programming_enabled = False
        self.programming_data = self.ERASED_VALUE
        self.programming_address = 0

    def save_state(self):
        return {
            "program": list(self.program),
            "chip_select_active": self.chip_select_active,
            "chip_select": self.chip_select,
            "programming_enabled": self.programming_enabled,
            "programming_data": self.programming_data,
            "programming_address": self.programming_address,
            "programming_cycle": self.programming_cycle,
            "programming_elapsed_us": self.programming_elapsed_us,
            "programming_active": self.programming_active,
        }

    def load_state(self, state):
        program = list(state["program"])
        if len(program) != self.ROM_SIZE:
            raise ValueError("invalid 4702A ROM state")
        self.program = bytearray(int(v) & 0xFF for v in program)
        self.chip_select_active = bool(state["chip_select_active"])
        self.chip_select = bool(state["chip_select"])
        self.programming_enabled = bool(state["programming_enabled"])
        self.programming_data = int(state["programming_data"]) & 0xFF
        self.programming_address = int(state["programming_address"]) & 0xFF
        self.programming_cycle = int(state.get("programming_cycle", 0))
        self.programming_elapsed_us = int(state.get("programming_elapsed_us", 0))
        self.programming_active = bool(state.get("programming_active", False))
        if self.programming_cycle < 0 or self.programming_cycle > 32:
            raise ValueError("invalid 4702A programming cycle")
        if self.programming_elapsed_us < 0:
            raise ValueError("invalid 4702A programming elapsed time")


class Intel4201(Device):
    """Standalone functional model of the Intel 4201 MCS-40 clock generator.

    The 4201 uses an external crystal, generates the two non-overlapping MCS-40
    phases with the documented 7-counter/4-counter modes, provides TTL and MOS
    clock outputs, supplies the MCS-40 reset signal,
    and contains the single-step control used by the 4040 STOP/STOP ACK lines.

    The internal CMOS ring/phase decoder is represented as a deterministic
    logical divider. This models the externally useful timing relationship
    without claiming transistor-level equivalence.
    """

    name = "4201"
    DEFAULT_CRYSTAL_HZ = 5_185_000
    # Intel documents Mode 1 as the 7-bit counter and Mode 2 as the
    # 4-bit counter.  The resulting clock periods are 7*tXTAL and
    # 4*tXTAL respectively.
    DIVIDE_MODE_1 = 7
    DIVIDE_MODE_2 = 4

    def __init__(self, crystal_hz: int = DEFAULT_CRYSTAL_HZ, mode: int = 1):
        if crystal_hz <= 0:
            raise ValueError("4201 crystal_hz must be positive")
        self.crystal_hz = int(crystal_hz)
        self.mode = 1
        self.divider = 0
        self.phase = 0
        self.phase1_mos = False
        self.phase2_mos = False
        self.phase1_ttl = False
        self.phase2_ttl = False
        self.ground_connected = True
        self.reset_input = False
        self.reset_output = False
        self.n_open = False
        self.n_closed = False
        self.acknowledge = False
        self.stop_output = False
        self.single_step_pending = False
        self.single_step_active = False
        self.set_mode(mode)
        self.reset()

    @property
    def divide_factor(self) -> int:
        return self.DIVIDE_MODE_2 if self.mode == 2 else self.DIVIDE_MODE_1

    @property
    def output_clock_hz(self) -> float:
        return self.crystal_hz / self.divide_factor

    @property
    def phase1(self) -> bool:
        return self.phase1_mos

    @property
    def phase2(self) -> bool:
        return self.phase2_mos

    @property
    def phase1_t(self) -> bool:
        return self.phase1_ttl and self.ground_connected

    @property
    def phase2_t(self) -> bool:
        return self.phase2_ttl and self.ground_connected

    def set_mode(self, mode: int) -> None:
        mode = int(mode)
        if mode not in (1, 2):
            raise ValueError("4201 mode must be 1 or 2")
        self.mode = mode
        self.divider %= self.divide_factor

    def set_crystal_hz(self, crystal_hz: int) -> None:
        if crystal_hz <= 0:
            raise ValueError("4201 crystal_hz must be positive")
        self.crystal_hz = int(crystal_hz)

    def set_ground_connected(self, connected: bool) -> None:
        self.ground_connected = bool(connected)
        self.phase1_ttl = bool(self.phase1_mos and self.ground_connected)
        self.phase2_ttl = bool(self.phase2_mos and self.ground_connected)

    def set_reset_input(self, active: bool) -> None:
        self.reset_input = bool(active)
        self.reset_output = self.reset_input
        if self.reset_input:
            self.divider = 0
            self.phase = 0
            self._set_phases(False, False)
            self.single_step_pending = False
            self.single_step_active = False
            self.stop_output = False

    def request_single_step(self) -> None:
        self.single_step_pending = True
        self.single_step_active = False
        self.stop_output = False

    def set_stop_acknowledge(self, active: bool) -> None:
        previous = self.acknowledge
        self.acknowledge = bool(active)
        if not previous and self.acknowledge and self.single_step_active:
            self.single_step_pending = False
            self.single_step_active = False
            self.stop_output = True

    def set_single_step_contacts(self, *, n_open: bool, n_closed: bool) -> None:
        self.n_open = bool(n_open)
        self.n_closed = bool(n_closed)
        if self.n_open and not self.n_closed:
            self.request_single_step()

    def _set_phases(self, phase1: bool, phase2: bool) -> None:
        if phase1 and phase2:
            raise ValueError("4201 phases must not overlap")
        self.phase1_mos = bool(phase1)
        self.phase2_mos = bool(phase2)
        self.phase1_ttl = bool(phase1 and self.ground_connected)
        self.phase2_ttl = bool(phase2 and self.ground_connected)

    def clock_tick(self) -> dict[str, bool | int]:
        """Advance one external-crystal tick and return logical outputs."""
        if self.reset_input:
            return self.outputs()
        divisor = self.divide_factor
        position = self.divider
        if self.mode == 2:
            # Four-counter mode: equal quarter-period phase widths and
            # equal non-overlap intervals.
            phase1 = position == 0
            phase2 = position == 2
        else:
            # Seven-counter mode: phi1 and phi2 are each 2/7 of the
            # crystal period, with 2/7 non-overlap before phi2 and 1/7
            # non-overlap before the next phi1.
            phase1 = position in (0, 1)
            phase2 = position in (4, 5)
        self._set_phases(phase1, phase2)
        self.phase = position
        self.divider = (position + 1) % divisor
        if self.single_step_pending:
            self.single_step_active = True
        return self.outputs()

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("4201 cycles must not be negative")
        for _ in range(cycles):
            self.clock_tick()

    def outputs(self) -> dict[str, bool | int]:
        return {
            "phase1": self.phase1,
            "phase2": self.phase2,
            "phase1_ttl": self.phase1_t,
            "phase2_ttl": self.phase2_t,
            "reset": self.reset_output,
            "stop": self.stop_output,
            "divider": self.divider,
        }

    def peek(self, selector: int = 0) -> int:
        values = (
            self.crystal_hz,
            self.mode,
            self.divider,
            int(self.phase1),
            int(self.phase2),
            int(self.reset_output),
            int(self.stop_output),
            int(self.single_step_pending),
            int(self.single_step_active),
        )
        selector = int(selector)
        if not 0 <= selector < len(values):
            raise ValueError("4201 peek selector must be 0..8")
        return values[selector]

    def reset(self) -> None:
        self.divider = 0
        self.phase = 0
        self.phase1_mos = False
        self.phase2_mos = False
        self.phase1_ttl = False
        self.phase2_ttl = False
        self.reset_input = False
        self.reset_output = True
        self.n_open = False
        self.n_closed = False
        self.acknowledge = False
        self.stop_output = False
        self.single_step_pending = False
        self.single_step_active = False

    def save_state(self) -> dict[str, Any]:
        return {
            "crystal_hz": self.crystal_hz,
            "mode": self.mode,
            "divider": self.divider,
            "phase": self.phase,
            "phase1_mos": self.phase1_mos,
            "phase2_mos": self.phase2_mos,
            "ground_connected": self.ground_connected,
            "reset_input": self.reset_input,
            "reset_output": self.reset_output,
            "n_open": self.n_open,
            "n_closed": self.n_closed,
            "acknowledge": self.acknowledge,
            "stop_output": self.stop_output,
            "single_step_pending": self.single_step_pending,
            "single_step_active": self.single_step_active,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.crystal_hz = int(state["crystal_hz"])
        self.set_mode(int(state["mode"]))
        self.divider = int(state["divider"]) % self.divide_factor
        self.phase = int(state["phase"]) % self.divide_factor
        self.phase1_mos = bool(state["phase1_mos"])
        self.phase2_mos = bool(state["phase2_mos"])
        self.ground_connected = bool(state["ground_connected"])
        self.reset_input = bool(state["reset_input"])
        self.reset_output = bool(state["reset_output"])
        self.n_open = bool(state["n_open"])
        self.n_closed = bool(state["n_closed"])
        self.acknowledge = bool(state["acknowledge"])
        self.stop_output = bool(state["stop_output"])
        self.single_step_pending = bool(state["single_step_pending"])
        self.single_step_active = bool(state["single_step_active"])
        self.phase1_ttl = bool(self.phase1_mos and self.ground_connected)
        self.phase2_ttl = bool(self.phase2_mos and self.ground_connected)


class Intel4201A(Intel4201):
    """Compatibility model for the later Intel 4201A clock-generator variant."""

    name = "4201A"


class Intel4101:
    """Functional model of the Intel 4101 256 x 4 static RAM.

    The 4101 has separate four-bit data inputs and outputs, two chip-enable
    inputs, an active-high read / active-low write R/W input, and an output
    disable input.  Control pins are represented explicitly so the model can
    later be connected to a 4289 or another MCS-40 memory topology without
    inventing a board-specific decoder.
    """

    name = "4101"

    def __init__(self, data=None):
        if data is None:
            self.data = bytearray(256)
        else:
            if len(data) != 256:
                raise ValueError("4101 data must contain exactly 256 words")
            self.data = bytearray(value & 0xF for value in data)
        self.ce1 = False
        self.ce2 = True
        self.output_disable = False
        self.read_write = True
        self.last_address = 0
        self.last_input = 0

    @property
    def selected(self):
        """Return whether the 4101 is selected (CE1 low, CE2 high)."""
        return not self.ce1 and self.ce2

    @property
    def output_enabled(self):
        return self.selected and not self.output_disable and self.read_write

    def set_control(self, *, ce1=None, ce2=None, output_disable=None, read_write=None):
        if ce1 is not None:
            self.ce1 = bool(ce1)
        if ce2 is not None:
            self.ce2 = bool(ce2)
        if output_disable is not None:
            self.output_disable = bool(output_disable)
        if read_write is not None:
            self.read_write = bool(read_write)

    def read(self, address: int):
        address &= 0xFF
        self.last_address = address
        if not self.selected:
            return None
        return self.data[address] & 0xF

    def write(self, address: int, value: int) -> bool:
        address &= 0xFF
        value &= 0xF
        self.last_address = address
        self.last_input = value
        if not self.selected or self.read_write:
            return False
        self.data[address] = value
        return True

    def data_output(self, address: int):
        """Return the four-bit output, or None for a high-impedance output."""
        address &= 0xFF
        self.last_address = address
        if not self.output_enabled:
            return None
        return self.data[address] & 0xF

    def peek(self, address=0):
        if not 0 <= int(address) <= 0xFF:
            raise ValueError("4101 address must be 0..255")
        return self.data[int(address)] & 0xF

    def reset(self):
        self.ce1 = False
        self.ce2 = True
        self.output_disable = False
        self.read_write = True
        self.last_address = 0
        self.last_input = 0

    def save_state(self):
        return {
            "data": list(self.data),
            "ce1": self.ce1,
            "ce2": self.ce2,
            "output_disable": self.output_disable,
            "read_write": self.read_write,
            "last_address": self.last_address,
            "last_input": self.last_input,
        }

    def load_state(self, state):
        data = list(state["data"])
        if len(data) != 256:
            raise ValueError("invalid 4101 data state")
        self.data = bytearray(value & 0xF for value in data)
        self.ce1 = bool(state["ce1"])
        self.ce2 = bool(state["ce2"])
        self.output_disable = bool(state["output_disable"])
        self.read_write = bool(state["read_write"])
        self.last_address = int(state["last_address"]) & 0xFF
        self.last_input = int(state["last_input"]) & 0xF


class _Intel42xIO(Device):
    """Common functional core for the MCS-40 4207/4209/4211 GPI/O family.

    The devices share the same four-bit MCS-40 CPU-side interface and four
    selectable logical ports.  The variant classes define which ports are
    inputs and outputs and whether CLR/LD is a clear or an input-load strobe.
    CPU X2/CM phase timing is intentionally left to the eventual MCS-40 bus
    integration rather than being invented here.
    """

    output_ports: frozenset[int] = frozenset()
    input_ports: frozenset[int] = frozenset()
    load_ports: frozenset[int] = frozenset()
    clear_on_clr_ld = False
    name = "42x"

    def __init__(self):
        self.selected_port = 0
        self.output_latches = [0, 0, 0, 0]
        self.input_values = [0, 0, 0, 0]
        self.input_latches = [0, 0, 0, 0]
        self.clr_ld = False
        self.last_read = 0
        self.last_write = 0

    def _validate_port(self, port: int) -> int:
        port = int(port)
        if not 0 <= port < 4:
            raise ValueError("MCS-40 GPI/O port must be 0..3")
        return port

    def select_port(self, port: int) -> None:
        self.selected_port = self._validate_port(port)

    def src(self, port_code: int) -> None:
        """Select one of the four GPI/O ports as SRC would."""
        self.select_port(int(port_code) & 0x3)

    def set_input(self, port: int, value: int) -> None:
        port = self._validate_port(port)
        self.input_values[port] = int(value) & 0xF

    def input_value(self, port: int | None = None) -> int:
        port = self.selected_port if port is None else self._validate_port(port)
        if port not in self.input_ports:
            raise ValueError(f"{self.name} port {port} is not an input port")
        if port in self.load_ports and self.clr_ld:
            return self.input_latches[port] & 0xF
        return self.input_values[port] & 0xF

    def output_value(self, port: int | None = None) -> int:
        port = self.selected_port if port is None else self._validate_port(port)
        if port not in self.output_ports:
            raise ValueError(f"{self.name} port {port} is not an output port")
        return self.output_latches[port] & 0xF

    def read_port(self, port: int | None = None) -> int:
        port = self.selected_port if port is None else self._validate_port(port)
        if port in self.output_ports:
            value = self.output_latches[port] & 0xF
        elif port in self.input_ports:
            value = self.input_value(port)
        else:
            raise ValueError(f"{self.name} port {port} is undefined")
        self.last_read = value
        return value

    def rdr(self) -> int:
        """Perform the logical RDR operation on the selected port."""
        return self.read_port()

    def write_port(self, value: int, port: int | None = None) -> bool:
        port = self.selected_port if port is None else self._validate_port(port)
        value = int(value) & 0xF
        self.last_write = value
        if port not in self.output_ports:
            return False
        self.output_latches[port] = value
        return True

    def wrr(self, value: int) -> bool:
        """Perform the logical WRR operation on the selected port."""
        return self.write_port(value)

    def clear_outputs(self) -> None:
        for port in self.output_ports:
            self.output_latches[port] = 0

    def load_inputs(self) -> None:
        for port in self.load_ports:
            self.input_latches[port] = self.input_values[port] & 0xF

    def set_clr_ld(self, level: bool) -> None:
        level = bool(level)
        rising = not self.clr_ld and level
        self.clr_ld = level
        if not rising:
            return
        if self.clear_on_clr_ld:
            self.clear_outputs()
        else:
            self.load_inputs()

    def peek(self, port: int | None = None) -> int:
        """Return selected-port data without consuming or changing state."""
        port = self.selected_port if port is None else self._validate_port(port)
        if port in self.output_ports:
            return self.output_latches[port] & 0xF
        if port in self.input_ports:
            return self.input_value(port) & 0xF
        raise ValueError(f"{self.name} port {port} is undefined")

    def reset(self) -> None:
        self.selected_port = 0
        self.output_latches = [0, 0, 0, 0]
        self.input_values = [0, 0, 0, 0]
        self.input_latches = [0, 0, 0, 0]
        self.clr_ld = False
        self.last_read = 0
        self.last_write = 0

    def save_state(self):
        return {
            "selected_port": self.selected_port,
            "output_latches": self.output_latches[:],
            "input_values": self.input_values[:],
            "input_latches": self.input_latches[:],
            "clr_ld": self.clr_ld,
            "last_read": self.last_read,
            "last_write": self.last_write,
        }

    def load_state(self, state):
        for key in ("output_latches", "input_values", "input_latches"):
            values = list(state[key])
            if len(values) != 4:
                raise ValueError(f"invalid {self.name} {key} state")
        self.selected_port = self._validate_port(state["selected_port"])
        self.output_latches = [int(v) & 0xF for v in state["output_latches"]]
        self.input_values = [int(v) & 0xF for v in state["input_values"]]
        self.input_latches = [int(v) & 0xF for v in state["input_latches"]]
        self.clr_ld = bool(state["clr_ld"])
        self.last_read = int(state["last_read"]) & 0xF
        self.last_write = int(state["last_write"]) & 0xF


class Intel4207(_Intel42xIO):
    """Intel 4207 general-purpose 8-bit output GPI/O."""

    name = "4207"
    output_ports = frozenset({0, 1, 2})
    input_ports = frozenset({3})
    clear_on_clr_ld = True


class Intel4209(_Intel42xIO):
    """Intel 4209 general-purpose 8-bit input GPI/O."""

    name = "4209"
    output_ports = frozenset({2})
    input_ports = frozenset({0, 1, 3})
    load_ports = frozenset({0, 1})


class Intel4211(_Intel42xIO):
    """Intel 4211 general-purpose byte input/output GPI/O."""

    name = "4211"
    output_ports = frozenset({0, 1})
    input_ports = frozenset({2, 3})
    load_ports = frozenset({2, 3})


class Intel4265(Device):
    """Standalone functional model of the Intel 4265 programmable MCS-40 I/O device.

    The device contains four software-selectable 4-bit ports and supports 14
    operating modes.  The documented functional direction/buffering matrix,
    enable/disable WMP operands, and mode-12 memory interface are modeled.
    Exact CM/X2 electrical handshake waveforms and target-specific non-mode-12
    bus attachment remain outside this logical model.
    """

    name = "4265"
    MODE_COUNT = 14
    MEMORY_MODE = 12

    def __init__(self, memory=None):
        self.mode = 0
        self.enabled = True
        self.selected_port = 0
        self.input_values = [0, 0, 0, 0]
        self.input_latches = [0, 0, 0, 0]
        self.output_latches = [0, 0, 0, 0]
        self.port_input_enabled = [True, True, True, True]
        self.port_output_enabled = [False, False, False, False]
        self.buffered_inputs = [False, False, False, False]
        self.synchronous_outputs = [False, False, False, False]
        self.control_port = True
        self.input_strobe = False
        self.output_strobe = False
        self.memory_page = 0
        self.memory_address = 0
        self.attached_memory = None
        if memory is not None:
            self.attach_memory(memory)
        self.last_read = 0
        self.last_write = 0

    def _validate_port(self, port: int) -> int:
        port = int(port)
        if not 0 <= port < 4:
            raise ValueError("4265 port must be 0..3")
        return port

    def _validate_mode(self, mode: int) -> int:
        mode = int(mode)
        if not 0 <= mode < self.MODE_COUNT:
            raise ValueError("4265 mode must be 0..13")
        return mode

    def set_mode(self, mode: int) -> None:
        self.mode = self._validate_mode(mode)
        # Functional mode matrix transcribed from Intel's 4265 documentation.
        # ``input_enabled`` and ``output_enabled`` are independent because
        # Modes 3, 12 and 13 contain bidirectional ports.
        inputs = [False] * 4
        outputs = [False] * 4
        buffered = [False] * 4
        sync_out = [False] * 4
        if self.mode == 0:
            inputs = [True, True, True, True]
        elif self.mode == 1:
            inputs = [True, True, True, False]
            buffered[0:2] = [True, True]
        elif self.mode == 2:
            inputs = [True, True, False, False]
            outputs[2] = True
            buffered[0:2] = [True, True]
        elif self.mode == 3:
            inputs[0:2] = [True, True]
            outputs[0:3] = [True, True, True]
            buffered[0:2] = [True, True]
            sync_out[0:3] = [True, True, True]
        elif 4 <= self.mode <= 7:
            # 0 = buffered/static output, 1 = unbuffered input.
            input_masks = (0b0000, 0b0001, 0b0011, 0b0111)
            mask = input_masks[self.mode - 4]
            inputs = [bool(mask & (1 << port)) for port in range(4)]
            outputs = [not value for value in inputs]
        elif 8 <= self.mode <= 11:
            # W/X/Y are synchronously buffered outputs or asynchronously
            # buffered inputs; Z supplies the corresponding control lines.
            input_masks = (0b000, 0b001, 0b011, 0b111)
            mask = input_masks[self.mode - 8]
            inputs[:3] = [bool(mask & (1 << port)) for port in range(3)]
            outputs[:3] = [not value for value in inputs[:3]]
            buffered[:3] = [True, True, True]
            sync_out[:3] = outputs[:3]
        elif self.mode in (12, 13):
            outputs[0:2] = [True, True]
            inputs[2] = True
            outputs[2] = True
            buffered[2] = True
            sync_out[2] = True
        self.port_input_enabled = inputs
        self.port_output_enabled = outputs
        self.buffered_inputs = buffered
        self.synchronous_outputs = sync_out
        self.control_port = self.mode not in (0, 4, 5, 6, 7)

    def wmp(self, mode: int) -> None:
        """Model WMP selecting a documented 4265 mode or enable state."""
        mode = int(mode) & 0xF
        if mode == 14:
            self.enabled = False
            return
        if mode == 15:
            self.enabled = True
            return
        self.enabled = True
        self.set_mode(mode)

    def select_port(self, port: int) -> None:
        self.selected_port = self._validate_port(port)

    def src(self, port: int) -> None:
        self.select_port(int(port) & 0x3)

    def configure_port(self, port: int, *, input_enabled=None, output_enabled=None) -> None:
        port = self._validate_port(port)
        if input_enabled is not None:
            self.port_input_enabled[port] = bool(input_enabled)
        if output_enabled is not None:
            self.port_output_enabled[port] = bool(output_enabled)

    def set_input(self, port: int, value: int) -> None:
        port = self._validate_port(port)
        self.input_values[port] = int(value) & 0xF

    def load_inputs(self) -> None:
        for port in range(4):
            if self.port_input_enabled[port]:
                self.input_latches[port] = self.input_values[port] & 0xF

    def set_input_strobe(self, level: bool) -> None:
        level = bool(level)
        rising = not self.input_strobe and level
        self.input_strobe = level
        if rising:
            self.load_inputs()

    def set_output_strobe(self, level: bool) -> None:
        self.output_strobe = bool(level)

    def write_port(self, value: int, port: int | None = None) -> bool:
        port = self.selected_port if port is None else self._validate_port(port)
        value = int(value) & 0xF
        self.last_write = value
        if not self.port_output_enabled[port]:
            return False
        self.output_latches[port] = value
        return True

    def wrr(self, value: int) -> bool:
        return self.write_port(value)

    def read_port(self, port: int | None = None) -> int:
        port = self.selected_port if port is None else self._validate_port(port)
        if self.port_input_enabled[port]:
            value = self.input_latches[port] if self.input_strobe else self.input_values[port]
        elif self.port_output_enabled[port]:
            value = self.output_latches[port]
        else:
            raise ValueError(f"4265 port {port} has no enabled direction")
        value &= 0xF
        self.last_read = value
        return value

    def rdr(self) -> int:
        return self.read_port()

    def _memory_index(self) -> int:
        if self.attached_memory is None:
            raise RuntimeError("4265 mode 12 has no attached external memory")
        if len(self.attached_memory) == 256:
            if self.memory_page:
                raise ValueError("4265 256-nibble memory has no external page select")
            return self.memory_address
        return (self.memory_page << 8) | self.memory_address

    def write_memory(self, address: int, value: int) -> bool:
        if self.mode != self.MEMORY_MODE:
            return False
        self.memory_address = int(address) & 0xFF
        self.last_write = int(value) & 0xF
        if self.attached_memory is None:
            return True
        self.attached_memory[self._memory_index()] = self.last_write
        return True

    def read_memory(self, address: int | None = None) -> int:
        if self.mode != self.MEMORY_MODE:
            raise RuntimeError("4265 memory access requires mode 12")
        if address is not None:
            self.memory_address = int(address) & 0xFF
        if self.attached_memory is None:
            raise RuntimeError("no 4265 memory attached")
        value = self.attached_memory[self._memory_index()] & 0xF
        self.last_read = value
        return value

    def attach_memory(self, memory) -> None:
        """Attach an external 256 x 4 or 1024 x 4 SRAM backing store.

        A 256-nibble backing store represents one selected page.  A 1024-nibble
        backing store represents all four values of the 4265's two-bit external
        page/chip-select field.  The SRAM remains external to the 4265.
        """
        if len(memory) not in (256, 1024):
            raise ValueError("4265 attached memory must contain 256 or 1024 nibbles")
        self.attached_memory = memory

    def set_memory_address(self, address: int) -> None:
        self.memory_address = int(address) & 0xFF

    def set_memory_page(self, page: int) -> None:
        self.memory_page = int(page) & 0x3

    def rd_page(self, page: int) -> int:
        self.set_memory_page(page)
        return self.read_memory()

    def wr_page(self, page: int, value: int) -> bool:
        self.set_memory_page(page)
        return self.write_memory(self.memory_address, value)

    def peek(self, selector=0, index=0):
        selector = int(selector)
        if selector == 0:
            return self.mode
        if selector == 1:
            return self.selected_port
        if selector == 2:
            return self.input_values[self._validate_port(index)]
        if selector == 3:
            return self.output_latches[self._validate_port(index)]
        if selector == 4:
            return self.input_latches[self._validate_port(index)]
        if selector == 5:
            if self.attached_memory is None:
                return None
            address = int(index) & 0xFF
            if len(self.attached_memory) == 256:
                if self.memory_page:
                    raise ValueError("4265 256-nibble memory has no external page select")
                physical = address
            else:
                physical = (self.memory_page << 8) | address
            return self.attached_memory[physical] & 0xF
        if selector == 6:
            return self.memory_page
        if selector == 7:
            return self.memory_address
        raise ValueError("4265 peek selector must be 0..7")

    def reset(self) -> None:
        self.mode = 0
        self.enabled = True
        self.selected_port = 0
        self.input_values = [0, 0, 0, 0]
        self.input_latches = [0, 0, 0, 0]
        self.output_latches = [0, 0, 0, 0]
        self.port_input_enabled = [True, True, True, True]
        self.port_output_enabled = [False, False, False, False]
        self.buffered_inputs = [False, False, False, False]
        self.synchronous_outputs = [False, False, False, False]
        self.control_port = True
        self.input_strobe = False
        self.output_strobe = False
        self.set_mode(0)
        self.memory_page = 0
        self.memory_address = 0
        self.attached_memory = None
        self.last_read = 0
        self.last_write = 0

    def save_state(self):
        return {
            "mode": self.mode,
            "enabled": self.enabled,
            "selected_port": self.selected_port,
            "input_values": self.input_values[:],
            "input_latches": self.input_latches[:],
            "output_latches": self.output_latches[:],
            "port_input_enabled": self.port_input_enabled[:],
            "port_output_enabled": self.port_output_enabled[:],
            "buffered_inputs": self.buffered_inputs[:],
            "synchronous_outputs": self.synchronous_outputs[:],
            "control_port": self.control_port,
            "input_strobe": self.input_strobe,
            "output_strobe": self.output_strobe,
            "memory_page": self.memory_page,
            "memory_address": self.memory_address,
            "attached_memory": None if self.attached_memory is None else list(self.attached_memory),
            "last_read": self.last_read,
            "last_write": self.last_write,
        }

    def load_state(self, state):
        for key in (
            "input_values",
            "input_latches",
            "output_latches",
            "port_input_enabled",
            "port_output_enabled",
        ):
            values = list(state[key])
            if len(values) != 4:
                raise ValueError(f"invalid 4265 {key} state")
        attached_memory = state.get("attached_memory")
        if attached_memory is not None and len(attached_memory) not in (256, 1024):
            raise ValueError("invalid 4265 attached-memory state")
        self.mode = self._validate_mode(state["mode"])
        self.enabled = bool(state.get("enabled", True))
        self.selected_port = self._validate_port(state["selected_port"])
        self.input_values = [int(v) & 0xF for v in state["input_values"]]
        self.input_latches = [int(v) & 0xF for v in state["input_latches"]]
        self.output_latches = [int(v) & 0xF for v in state["output_latches"]]
        self.port_input_enabled = [bool(v) for v in state["port_input_enabled"]]
        self.port_output_enabled = [bool(v) for v in state["port_output_enabled"]]
        self.buffered_inputs = [bool(v) for v in state.get("buffered_inputs", [False] * 4)]
        self.synchronous_outputs = [bool(v) for v in state.get("synchronous_outputs", [False] * 4)]
        self.control_port = bool(state.get("control_port", True))
        self.input_strobe = bool(state["input_strobe"])
        self.output_strobe = bool(state["output_strobe"])
        self.memory_page = int(state["memory_page"]) & 0x3
        self.memory_address = int(state["memory_address"]) & 0xFF
        self.attached_memory = (
            None if attached_memory is None else bytearray(int(v) & 0xF for v in attached_memory)
        )
        self.last_read = int(state["last_read"]) & 0xF
        self.last_write = int(state["last_write"]) & 0xF


class Intel4269(Device):
    """Standalone functional model of the Intel 4269 programmable keyboard/display device.

    The 4269 is modeled at the externally useful functional level documented for
    the MCS-40 family: seven logical four-bit CPU-visible registers, a bounded
    eight-entry keyboard character FIFO, a 128-element display store, keyboard
    matrix/sensor state, interrupt indication, and the documented WRO input/output
    mode encoding. Exact CM/X2 bus timing, scan oscillator details, and target
    machine attachment remain deferred.
    """

    name = "4269"
    PORT_COUNT = 7
    FIFO_SIZE = 8
    KEY_ROWS = 8
    KEY_COLS = 8
    DISPLAY_SIZE = 128

    KEYBOARD_MODE_ENCODED = "encoded"
    KEYBOARD_MODE_SCANNED = "scanned"
    KEYBOARD_MODE_SENSOR = "sensor"

    def __init__(self):
        self.selected_port = 0
        self.ports = [0] * self.PORT_COUNT
        self.keyboard_mode = self.KEYBOARD_MODE_SCANNED
        self.display_mode = "individual"
        self.keys = [[False] * self.KEY_COLS for _ in range(self.KEY_ROWS)]
        self.sensors = [[False] * self.KEY_COLS for _ in range(self.KEY_ROWS)]
        self.display = [0] * self.DISPLAY_SIZE
        self.fifo = []
        self.interrupt_pending = False
        self.scan_row = 0
        self.scan_enabled = True
        self.debounce_scans = 2
        self._key_stability = [[0] * self.KEY_COLS for _ in range(self.KEY_ROWS)]
        self._reported_keys = [[False] * self.KEY_COLS for _ in range(self.KEY_ROWS)]
        self._scan_events = 0
        self.display_pointer = 0
        self.sensor_pointer = 0
        self.sensor_ram = [False] * 64
        self.overrun = False

    def _validate_port(self, port: int) -> int:
        port = int(port)
        if not 0 <= port < self.PORT_COUNT:
            raise ValueError("4269 port must be 0..6")
        return port

    def _validate_index(self, index: int) -> int:
        index = int(index)
        if not 0 <= index < self.DISPLAY_SIZE:
            raise ValueError("4269 display index must be 0..127")
        return index

    def select_port(self, port: int) -> None:
        self.selected_port = self._validate_port(port)

    def src(self, port: int) -> None:
        self.select_port(int(port) % self.PORT_COUNT)

    def read_port(self, port: int | None = None) -> int:
        port = self.selected_port if port is None else self._validate_port(port)
        if port == 0 and self.fifo:
            value = self.fifo.pop(0) & 0xFF
            self.interrupt_pending = bool(self.fifo)
            return value & 0xF
        return self.ports[port] & 0xF

    def rdr(self, port: int | None = None) -> int:
        return self.read_port(port)

    def write_port(self, value: int, port: int | None = None) -> None:
        port = self.selected_port if port is None else self._validate_port(port)
        self.ports[port] = int(value) & 0xF

    def wrr(self, value: int, port: int | None = None) -> None:
        self.write_port(value, port)

    def configure_modes_from_wro(self, accumulator: int) -> None:
        """Decode the documented WRO mode-selection operand.

        D1/D0 select individual display, 20/18/16-character gas discharge;
        D3/D2 select sensor, scanned keyboard, or encoded keyboard input.
        """
        value = int(accumulator) & 0xF
        input_mode = (value >> 2) & 0x3
        output_mode = value & 0x3
        input_modes = {
            0: self.KEYBOARD_MODE_SENSOR,
            1: self.KEYBOARD_MODE_SCANNED,
            2: self.KEYBOARD_MODE_ENCODED,
        }
        output_modes = {0: "individual", 1: "self_scan_20", 2: "self_scan_18", 3: "self_scan_16"}
        if input_mode not in input_modes:
            raise ValueError("4269 WRO input mode 11 is reserved")
        self.keyboard_mode = input_modes[input_mode]
        self.display_mode = output_modes[output_mode]

    def set_keyboard_mode(self, mode: str) -> None:
        mode = str(mode).lower()
        if mode not in {
            self.KEYBOARD_MODE_ENCODED,
            self.KEYBOARD_MODE_SCANNED,
            self.KEYBOARD_MODE_SENSOR,
        }:
            raise ValueError("unsupported 4269 keyboard mode")
        self.keyboard_mode = mode

    def set_display_mode(self, mode: str) -> None:
        mode = str(mode).lower()
        if mode not in {
            "individual",
            "16x8",
            "32x4",
            "self_scan",
            "self_scan_20",
            "self_scan_18",
            "self_scan_16",
            "128_indicators",
        }:
            raise ValueError("unsupported 4269 display mode")
        self.display_mode = mode

    def clear_display_and_keyboard(self) -> None:
        """Clear the keyboard FIFO/sensor RAM and interrupt indication."""
        self.fifo.clear()
        self.sensor_ram = [False] * 64
        self.overrun = False
        self.interrupt_pending = False
        self.display[:] = [0xFF if self.display_mode == "individual" else 0x20] * self.DISPLAY_SIZE
        self._key_stability = [[0] * self.KEY_COLS for _ in range(self.KEY_ROWS)]
        self._reported_keys = [[False] * self.KEY_COLS for _ in range(self.KEY_ROWS)]

    def set_key(self, row: int, column: int, pressed: bool = True) -> None:
        row = int(row)
        column = int(column)
        if not 0 <= row < self.KEY_ROWS or not 0 <= column < self.KEY_COLS:
            raise ValueError("4269 key position must be within 8x8 matrix")
        self.keys[row][column] = bool(pressed)

    def set_sensor(self, row: int, column: int, active: bool = True) -> None:
        row = int(row)
        column = int(column)
        if not 0 <= row < self.KEY_ROWS or not 0 <= column < self.KEY_COLS:
            raise ValueError("4269 sensor position must be within 8x8 matrix")
        self.sensors[row][column] = bool(active)

    def receive_encoded_key(self, code: int) -> bool:
        """Queue one already-encoded keyboard character."""
        if len(self.fifo) >= self.FIFO_SIZE:
            return False
        self.fifo.append(int(code) & 0xFF)
        self.interrupt_pending = True
        return True

    def scan_keyboard(self) -> int:
        """Advance one logical scan and enqueue newly stable key closures.

        The exact internal scan oscillator and debounce timing are not modeled.
        ``debounce_scans`` provides a deterministic functional approximation.
        """
        if not self.scan_enabled or self.keyboard_mode == self.KEYBOARD_MODE_ENCODED:
            return 0
        matrix = self.sensors if self.keyboard_mode == self.KEYBOARD_MODE_SENSOR else self.keys
        row = self.scan_row
        generated = 0
        for column, active in enumerate(matrix[row]):
            if active:
                self._key_stability[row][column] += 1
                if (
                    self._key_stability[row][column] >= max(1, self.debounce_scans)
                    and not self._reported_keys[row][column]
                ):
                    if self.keyboard_mode == self.KEYBOARD_MODE_SENSOR:
                        self.sensor_ram[(row << 3) | column] = True
                        self.interrupt_pending = True
                        generated += 1
                    elif len(self.fifo) < self.FIFO_SIZE:
                        code = ((row & 0x7) << 3) | (column & 0x7)
                        self.fifo.append(code)
                        self.interrupt_pending = True
                        generated += 1
                    else:
                        self.overrun = True
                        self.interrupt_pending = True
                    self._reported_keys[row][column] = True
            else:
                self._key_stability[row][column] = 0
                self._reported_keys[row][column] = False
        self.scan_row = (row + 1) % self.KEY_ROWS
        self._scan_events += 1
        return generated

    def io_instruction(self, operation: str, value: int = 0) -> int | None:
        """Execute the documented CPU I/O operation selected by the 4269.

        The logical instruction boundary is implemented here; CM/X2 waveform
        timing remains represented by the surrounding MCS-4 timing engine.
        """
        operation = str(operation).upper()
        if operation == "WRO":
            self.configure_modes_from_wro(value)
            return None
        if operation == "WR1":
            self.display_pointer = 0
            self.display[:] = [0x20] * self.DISPLAY_SIZE
            return None
        if operation == "WR2":
            self.clear_display_and_keyboard()
            return None
        if operation == "WRM":
            self.set_display(self.display_pointer, value)
            self.display_pointer = (self.display_pointer + 1) % self.DISPLAY_SIZE
            return None
        if operation == "WMP":
            self.set_display(self.display_pointer, value)
            return None
        if operation == "ROM":
            value = self.get_display(self.display_pointer) & 0xF
            self.display_pointer = (self.display_pointer + 1) % self.DISPLAY_SIZE
            return value
        if operation == "RD3":
            return self.get_display(self.display_pointer) & 0xF
        if operation == "ADM":
            return self.get_display(self.display_pointer) & 0xF
        if operation == "SBM":
            return self.get_display(self.display_pointer) & 0xF
        if operation == "RDO":
            if self.keyboard_mode == self.KEYBOARD_MODE_SENSOR:
                return sum(1 for bit in self.sensor_ram if bit) & 0xF
            return 15 if self.overrun else min(len(self.fifo), 8)
        if operation == "RD1":
            if self.keyboard_mode == self.KEYBOARD_MODE_SENSOR:
                return sum((self.sensor_ram[(self.sensor_pointer * 8) + i] << i) for i in range(4))
            if not self.fifo:
                return 0
            return self.fifo[0] >> 4
        if operation == "RD2":
            if self.keyboard_mode == self.KEYBOARD_MODE_SENSOR:
                value = sum(
                    (self.sensor_ram[(self.sensor_pointer * 8) + 4 + i] << i) for i in range(4)
                )
                self.sensor_pointer = (self.sensor_pointer + 1) & 7
                return value
            if not self.fifo:
                return 0
            value = self.fifo.pop(0) & 0xF
            self.interrupt_pending = bool(self.fifo) or self.overrun
            return value
        raise ValueError(f"unsupported 4269 I/O operation {operation}")

    def key_fifo_count(self) -> int:
        return len(self.fifo)

    def clear_interrupt(self) -> None:
        self.interrupt_pending = False

    def set_display(self, index: int, value: int) -> None:
        self.display[self._validate_index(index)] = int(value) & 0xFF

    def get_display(self, index: int) -> int:
        return self.display[self._validate_index(index)] & 0xFF

    def load_display(self, values, start: int = 0) -> None:
        start = self._validate_index(start)
        values = list(values)
        if start + len(values) > self.DISPLAY_SIZE:
            raise ValueError("4269 display data exceeds 128 elements")
        for offset, value in enumerate(values):
            self.display[start + offset] = int(value) & 0xFF

    def read_fifo(self) -> int | None:
        if not self.fifo:
            self.interrupt_pending = False
            return None
        value = self.fifo.pop(0) & 0xFF
        self.interrupt_pending = bool(self.fifo)
        return value

    def tick(self, cycles: int) -> None:
        for _ in range(max(0, int(cycles))):
            self.scan_keyboard()

    def peek(self, selector=0, index=0):
        selector = int(selector)
        if selector == 0:
            return self.selected_port
        if selector == 1:
            return self.ports[self._validate_port(index)] & 0xF
        if selector == 2:
            return len(self.fifo)
        if selector == 3:
            return int(self.interrupt_pending)
        if selector == 4:
            return self.scan_row
        if selector == 5:
            return self.get_display(index)
        if selector == 6:
            row = int(index) >> 3
            column = int(index) & 0x7
            if not 0 <= row < self.KEY_ROWS:
                raise ValueError("4269 key index must be 0..63")
            return int(self.keys[row][column])
        if selector == 7:
            return self._scan_events
        raise ValueError("4269 peek selector must be 0..7")

    def reset(self) -> None:
        self.__init__()

    def save_state(self):
        return {
            "selected_port": self.selected_port,
            "ports": self.ports[:],
            "keyboard_mode": self.keyboard_mode,
            "display_mode": self.display_mode,
            "keys": [row[:] for row in self.keys],
            "sensors": [row[:] for row in self.sensors],
            "display": self.display[:],
            "fifo": self.fifo[:],
            "interrupt_pending": self.interrupt_pending,
            "scan_row": self.scan_row,
            "scan_enabled": self.scan_enabled,
            "debounce_scans": self.debounce_scans,
            "key_stability": [row[:] for row in self._key_stability],
            "reported_keys": [row[:] for row in self._reported_keys],
            "scan_events": self._scan_events,
            "display_pointer": self.display_pointer,
            "sensor_pointer": self.sensor_pointer,
            "sensor_ram": self.sensor_ram[:],
            "overrun": self.overrun,
        }

    def load_state(self, state):
        if len(state["ports"]) != self.PORT_COUNT or len(state["display"]) != self.DISPLAY_SIZE:
            raise ValueError("invalid 4269 state dimensions")
        for key in ("keys", "sensors", "key_stability", "reported_keys"):
            rows = state[key]
            if len(rows) != self.KEY_ROWS or any(len(row) != self.KEY_COLS for row in rows):
                raise ValueError(f"invalid 4269 {key} state")
        fifo = list(state["fifo"])
        if len(fifo) > self.FIFO_SIZE:
            raise ValueError("invalid 4269 FIFO state")
        self.selected_port = self._validate_port(state["selected_port"])
        self.ports = [int(v) & 0xF for v in state["ports"]]
        self.set_keyboard_mode(state["keyboard_mode"])
        self.set_display_mode(state["display_mode"])
        self.keys = [[bool(v) for v in row] for row in state["keys"]]
        self.sensors = [[bool(v) for v in row] for row in state["sensors"]]
        self.display = [int(v) & 0xFF for v in state["display"]]
        self.fifo = [int(v) & 0xFF for v in fifo]
        self.interrupt_pending = bool(state["interrupt_pending"])
        self.scan_row = int(state["scan_row"]) % self.KEY_ROWS
        self.scan_enabled = bool(state["scan_enabled"])
        self.debounce_scans = max(1, int(state["debounce_scans"]))
        self._key_stability = [[int(v) for v in row] for row in state["key_stability"]]
        self._reported_keys = [[bool(v) for v in row] for row in state["reported_keys"]]
        self._scan_events = int(state["scan_events"])
        self.display_pointer = int(state.get("display_pointer", 0)) % self.DISPLAY_SIZE
        self.sensor_pointer = int(state.get("sensor_pointer", 0)) & 7
        sensor_ram = list(state.get("sensor_ram", [False] * 64))
        if len(sensor_ram) != 64:
            raise ValueError("invalid 4269 sensor RAM state")
        self.sensor_ram = [bool(v) for v in sensor_ram]
        self.overrun = bool(state.get("overrun", False))


class Intel4009:
    """Functional model of the MCS-4/40 4009 memory/I/O converter."""

    name = "4009"

    def __init__(self, memory=None):
        self.memory = memory if memory is not None else bytearray(4096)
        if len(self.memory) < 4096:
            raise ValueError("4009 memory must provide at least 4096 bytes")
        self.io_inputs = [0] * 16
        self.io_outputs = [0] * 16
        self.last_memory_value = 0
        self.last_io_value = 0

    def read_memory(self, address: int) -> int:
        value = self.memory[address & 0xFFF] & 0xFF
        self.last_memory_value = value
        return value

    def write_memory(self, address: int, value: int) -> None:
        self.memory[address & 0xFFF] = value & 0xFF
        self.last_memory_value = value & 0xFF

    def read_io(self, port: int) -> int:
        value = self.io_inputs[port & 0xF] & 0xF
        self.last_io_value = value
        return value

    def write_io(self, port: int, value: int) -> None:
        value &= 0xF
        self.io_outputs[port & 0xF] = value
        self.last_io_value = value

    def set_io_input(self, port: int, value: int) -> None:
        self.io_inputs[port & 0xF] = value & 0xF

    def peek(self, selector=0, index=0):
        if selector == 0:
            return self.memory[index & 0xFFF] & 0xFF
        if selector == 1:
            return self.io_inputs[index & 0xF]
        if selector == 2:
            return self.io_outputs[index & 0xF]
        if selector == 3:
            return self.last_memory_value
        if selector == 4:
            return self.last_io_value
        raise ValueError("4009 peek selector must be 0..4")

    def reset(self):
        self.io_outputs = [0] * 16
        self.last_memory_value = 0
        self.last_io_value = 0

    def save_state(self):
        return {
            "memory": list(self.memory[:4096]),
            "io_inputs": self.io_inputs[:],
            "io_outputs": self.io_outputs[:],
            "last_memory_value": self.last_memory_value,
            "last_io_value": self.last_io_value,
        }

    def load_state(self, state):
        memory = list(state["memory"])
        if len(memory) != 4096:
            raise ValueError("invalid 4009 memory state")
        self.memory[:4096] = [v & 0xFF for v in memory]
        self.io_inputs = [v & 0xF for v in state["io_inputs"]]
        self.io_outputs = [v & 0xF for v in state["io_outputs"]]
        self.last_memory_value = int(state["last_memory_value"]) & 0xFF
        self.last_io_value = int(state["last_io_value"]) & 0xF


class Intel4289(Device):
    """Standalone functional model of the Intel 4289 standard memory interface.

    The 4289 combines the functional roles of the 4008/4009 for a 4004/4040
    system.  It latches a 12-bit program-memory address, stores the 8-bit SRC
    value used for I/O and RPM/WPM operations, provides sixteen logical
    four-bit I/O channels, and exposes the PM/F-L/IN/OUT control state needed
    to connect standard memory and I/O devices.

    This class models the externally useful logical interface and supports a
    decoder-backed standard-memory map.  It deliberately does not claim
    transistor-level X1/X2/X3 waveforms or external TTL decoder propagation.
    """

    name = "4289"
    IO_PORT_COUNT = 16
    PROGRAM_MEMORY_SIZE = 4096

    def __init__(self, program_memory=None):
        self.program_memory = program_memory
        self.program_devices = []
        if program_memory is not None and len(program_memory) < self.PROGRAM_MEMORY_SIZE:
            raise ValueError("4289 program memory must provide at least 4096 bytes")
        self.address = 0
        self.address_nibbles = [0, 0, 0]
        self.address_phase = 0
        self.src_register = 0
        self.io_inputs = [0] * self.IO_PORT_COUNT
        self.io_outputs = [0] * self.IO_PORT_COUNT
        self.program_data = 0
        self.first_half = True
        self.in_strobe = False
        self.out_strobe = False
        self.program_memory_strobe = False
        self.last_operation = None
        self.last_data = 0
        # Logical 4289 external pin state.  These are intentionally level
        # signals; X1/X2/X3 phase generation remains outside this standalone
        # device model.
        self.cpu_data = 0
        self.opr_data = 0
        self.opa_data = 0
        self.phi1 = False
        self.phi2 = False
        self.sync = False
        self.cm = False
        self.reset_input = False

    @staticmethod
    def _nibble(value: int) -> int:
        return int(value) & 0xF

    @staticmethod
    def _address(value: int) -> int:
        return int(value) & 0xFFF

    def latch_address_nibble(self, value: int) -> None:
        """Latch A1/A2/A3 address nibbles sequentially."""
        self.address_nibbles[self.address_phase] = self._nibble(value)
        self.address_phase = (self.address_phase + 1) % 3
        self.address = (
            (self.address_nibbles[2] << 8)
            | (self.address_nibbles[1] << 4)
            | self.address_nibbles[0]
        ) & 0xFFF

    def latch_address(self, address: int) -> None:
        """Load the complete twelve-bit program-memory address."""
        self.address = self._address(address)
        self.address_nibbles = [
            self.address & 0xF,
            (self.address >> 4) & 0xF,
            (self.address >> 8) & 0xF,
        ]
        self.address_phase = 0

    def address_lines(self):
        """Return the externally visible A0-A7/C0-C3 decoded address."""
        return {
            "a0_a7": self.address & 0xFF,
            "c0_c3": (self.address >> 8) & 0xF,
        }

    def set_src(self, value: int) -> None:
        """Store the eight-bit SRC value used for subsequent I/O/PM access."""
        self.src_register = int(value) & 0xFF

    def set_cpu_pins(
        self,
        *,
        data: int = 0,
        opr: int = 0,
        opa: int = 0,
        phi1: bool = False,
        phi2: bool = False,
        sync: bool = False,
        cm: bool = False,
        reset: bool = False,
    ) -> None:
        """Set the logical CPU-side 4289 pin inputs.

        ``data`` is the four-bit bidirectional D bus.  ``opr`` and ``opa``
        are the four-bit program-memory buses.  Clock, SYNC, CM and RESET are
        retained as logical levels so a later phase-accurate machine can drive
        the same interface without changing the device API.
        """
        self.cpu_data = int(data) & 0xF
        self.opr_data = int(opr) & 0xF
        self.opa_data = int(opa) & 0xF
        self.phi1 = bool(phi1)
        self.phi2 = bool(phi2)
        self.sync = bool(sync)
        self.cm = bool(cm)
        self.reset_input = bool(reset)
        if self.reset_input:
            self.first_half = True

    def pin_outputs(self):
        """Return the externally visible logical 4289 output pins.

        ``in_asserted``, ``out_asserted`` and ``pm_asserted`` use positive
        Python booleans even though the physical pins are active-low.
        ``f_l`` is the physical FIRST/LAST level: high selects the first
        (OPA/lower) half-byte and low selects the last (OPR/upper) half-byte.
        During RPM/WPM, C0-C3 are forced high by the 4289 rather than carrying
        the normal program-memory page address; external logic can use that
        condition to select read/write program memory.
        """
        pm = self.program_memory_strobe
        return {
            "a0_a7": self.address & 0xFF,
            "c0_c3": 0xF if pm else ((self.address >> 8) & 0xF),
            "io_data": self.last_data & 0xF
            if self.last_operation in ("RDR", "WRR")
            else self.cpu_data,
            "in_asserted": self.in_strobe,
            "out_asserted": self.out_strobe,
            "pm_asserted": self.program_memory_strobe,
            "f_l": self.first_half,
        }

    def src(self, value: int) -> None:
        self.set_src(value)

    @property
    def io_port(self) -> int:
        return self.src_register & 0x0F

    @property
    def io_page(self) -> int:
        return (self.src_register >> 4) & 0x0F

    def src_address_lines(self):
        """Return the 8-bit address and page-select value generated from SRC."""
        return {
            "a0_a7": self.src_register & 0xFF,
            "c0_c3": (self.src_register >> 4) & 0xF,
        }

    def set_io_input(self, port: int, value: int) -> None:
        port = int(port)
        if not 0 <= port < self.IO_PORT_COUNT:
            raise ValueError("4289 I/O port must be 0..15")
        self.io_inputs[port] = int(value) & 0xF

    def read_io(self, port: int | None = None) -> int:
        port = self.io_port if port is None else int(port)
        if not 0 <= port < self.IO_PORT_COUNT:
            raise ValueError("4289 I/O port must be 0..15")
        value = self.io_inputs[port] & 0xF
        self.in_strobe = True
        self.out_strobe = False
        self.program_memory_strobe = False
        self.last_operation = "RDR"
        self.last_data = value
        return value

    def write_io(self, value: int, port: int | None = None) -> None:
        port = self.io_port if port is None else int(port)
        if not 0 <= port < self.IO_PORT_COUNT:
            raise ValueError("4289 I/O port must be 0..15")
        value = int(value) & 0xF
        self.io_outputs[port] = value
        self.in_strobe = False
        self.out_strobe = True
        self.program_memory_strobe = False
        self.last_operation = "WRR"
        self.last_data = value

    def rdr(self) -> int:
        return self.read_io()

    def wrr(self, value: int) -> None:
        self.write_io(value)

    def present_program_word(self, value: int) -> None:
        """Present an external 8-bit program-memory word to OPR/OPA inputs."""
        self.program_data = int(value) & 0xFF

    def attach_program_device(self, device, base: int, size: int | None = None) -> None:
        """Attach a standard 8-bit program-memory device to a 4289 address range.

        The address range is external-decoder territory; the 4289 supplies the
        address/chip-select boundary while the attached device supplies the data.
        This covers the documented 4702A/4316A-style PROM arrangements without
        pretending to reproduce the external TTL decoder propagation delays.
        """
        base = int(base) & 0xFFF
        if size is None:
            size = int(getattr(device, "ROM_SIZE", 0))
        size = int(size)
        if size <= 0 or base + size > self.PROGRAM_MEMORY_SIZE:
            raise ValueError("4289 program-memory mapping must fit within 4 KiB")
        for old_base, old_size, _ in self.program_devices:
            if base < old_base + old_size and old_base < base + size:
                raise ValueError("4289 program-memory mappings overlap")
        if not hasattr(device, "read_data"):
            raise TypeError("4289 program-memory device must provide read_data()")
        self.program_devices.append((base, size, device))
        self.program_devices.sort(key=lambda item: item[0])

    def detach_program_device(self, device):
        for index, (_, _, attached) in enumerate(self.program_devices):
            if attached is device:
                self.program_devices.pop(index)
                return attached
        return None

    def read_mapped_program_word(self, address: int) -> int | None:
        address = int(address) & 0x1FFF
        local = address & 0xFFF
        for base, size, device in self.program_devices:
            if base <= local < base + size:
                offset = local - base
                if hasattr(device, "set_chip_select"):
                    device.set_chip_select(bool(getattr(device, "chip_select_active", False)))
                elif hasattr(device, "set_chip_selects"):
                    active = tuple(getattr(device, "chip_select_active", (False, False, False)))
                    device.set_chip_selects(*active)
                return device.read_data(offset)
        return None

    def read_program_word(self, address: int | None = None) -> int:
        """Read an attached external program-memory word, when supplied."""
        if address is not None:
            self.latch_address(address)
        if self.program_memory is None:
            raise RuntimeError("4289 has no attached program memory")
        value = self.program_memory[self.address & 0xFFF] & 0xFF
        self.present_program_word(value)
        return value

    def program_fetch_nibble(self, first: bool) -> int:
        """Return the OPA (first/lower) or OPR (last/upper) program nibble."""
        return (self.program_data & 0x0F) if first else ((self.program_data >> 4) & 0x0F)

    def execute_rpm(self, value: int | None = None) -> int:
        """Perform the logical RPM operation and toggle FIRST/LAST."""
        if value is not None:
            self.present_program_word(value)
        result = self.program_fetch_nibble(self.first_half)
        self.in_strobe = False
        self.out_strobe = False
        self.program_memory_strobe = True
        self.last_operation = "RPM"
        self.last_data = result
        self.first_half = not self.first_half
        return result

    def execute_wpm(self, value: int) -> int:
        """Perform the logical WPM operation and toggle FIRST/LAST."""
        value = int(value) & 0xF
        self.program_data = value
        self.in_strobe = False
        self.out_strobe = True
        self.program_memory_strobe = True
        self.last_operation = "WPM"
        self.last_data = value
        self.first_half = not self.first_half
        return value

    def reset(self) -> None:
        self.address = 0
        self.address_nibbles = [0, 0, 0]
        self.address_phase = 0
        self.src_register = 0
        self.io_outputs = [0] * self.IO_PORT_COUNT
        self.program_data = 0
        self.first_half = True
        self.in_strobe = False
        self.out_strobe = False
        self.program_memory_strobe = False
        self.last_operation = None
        self.last_data = 0
        self.cpu_data = 0
        self.opr_data = 0
        self.opa_data = 0
        self.phi1 = False
        self.phi2 = False
        self.sync = False
        self.cm = False
        self.reset_input = False

    def peek(self, selector=0, index=0):
        if selector == 0:
            return self.address
        if selector == 1:
            return self.src_register
        if selector == 2:
            return self.io_inputs[int(index) & 0xF]
        if selector == 3:
            return self.io_outputs[int(index) & 0xF]
        if selector == 4:
            return self.program_data
        if selector == 5:
            return int(self.first_half)
        if selector == 6:
            return self.last_data
        raise ValueError("4289 peek selector must be 0..6")

    def save_state(self):
        return {
            "address": self.address,
            "address_nibbles": self.address_nibbles[:],
            "address_phase": self.address_phase,
            "src_register": self.src_register,
            "io_inputs": self.io_inputs[:],
            "io_outputs": self.io_outputs[:],
            "program_data": self.program_data,
            "first_half": self.first_half,
            "in_strobe": self.in_strobe,
            "out_strobe": self.out_strobe,
            "program_memory_strobe": self.program_memory_strobe,
            "last_operation": self.last_operation,
            "last_data": self.last_data,
            "cpu_data": self.cpu_data,
            "opr_data": self.opr_data,
            "opa_data": self.opa_data,
            "phi1": self.phi1,
            "phi2": self.phi2,
            "sync": self.sync,
            "cm": self.cm,
            "reset_input": self.reset_input,
            "program_devices": [
                (base, size, device.save_state()) for base, size, device in self.program_devices
            ],
        }

    def load_state(self, state):
        nibbles = list(state["address_nibbles"])
        if len(nibbles) != 3:
            raise ValueError("invalid 4289 address nibble state")
        for key in ("io_inputs", "io_outputs"):
            values = list(state[key])
            if len(values) != self.IO_PORT_COUNT:
                raise ValueError(f"invalid 4289 {key} state")
        self.address = self._address(state["address"])
        self.address_nibbles = [self._nibble(v) for v in nibbles]
        self.address_phase = int(state["address_phase"]) % 3
        self.src_register = int(state["src_register"]) & 0xFF
        self.io_inputs = [self._nibble(v) for v in state["io_inputs"]]
        self.io_outputs = [self._nibble(v) for v in state["io_outputs"]]
        self.program_data = int(state["program_data"]) & 0xFF
        self.first_half = bool(state["first_half"])
        self.in_strobe = bool(state["in_strobe"])
        self.out_strobe = bool(state["out_strobe"])
        self.program_memory_strobe = bool(state["program_memory_strobe"])
        self.last_operation = state["last_operation"]
        self.last_data = self._nibble(state["last_data"])
        self.cpu_data = self._nibble(state.get("cpu_data", 0))
        self.opr_data = self._nibble(state.get("opr_data", 0))
        self.opa_data = self._nibble(state.get("opa_data", 0))
        self.phi1 = bool(state.get("phi1", False))
        self.phi2 = bool(state.get("phi2", False))
        self.sync = bool(state.get("sync", False))
        self.cm = bool(state.get("cm", False))
        self.reset_input = bool(state.get("reset_input", False))
        saved_devices = list(state.get("program_devices", []))
        if saved_devices and len(saved_devices) != len(self.program_devices):
            raise ValueError("4289 program-device topology does not match saved state")
        for (_, _, device), (_, _, device_state) in zip(self.program_devices, saved_devices):
            device.load_state(device_state)
