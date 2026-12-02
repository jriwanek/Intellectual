# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from dataclasses import dataclass, field
from typing import Any, Protocol

from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo

from .instructions import INSTRUCTIONS
from .timing import Intel4004TimingEvent, instruction_clock_periods, instruction_timing


class Intel4004Bus(Protocol):
    def read_program(self, address: int) -> int: ...
    def read_rom_io(self, chip: int) -> int: ...
    def write_rom_io(self, chip: int, value: int) -> None: ...
    def read_ram(self, bank: int, chip: int, register: int, character: int) -> int: ...
    def write_ram(
        self, bank: int, chip: int, register: int, character: int, value: int
    ) -> None: ...
    def read_ram_status(self, bank: int, chip: int, register: int, status: int) -> int: ...
    def write_ram_status(
        self, bank: int, chip: int, register: int, status: int, value: int
    ) -> None: ...
    def read_ram_port(self, bank: int, chip: int) -> int: ...
    def write_ram_port(self, bank: int, chip: int, value: int) -> None: ...


@dataclass(slots=True)
class Intel4004State:
    pc: int = 0
    accumulator: int = 0
    carry: int = 0
    registers: list[int] = field(default_factory=lambda: [0] * 16)
    stack: list[int] = field(default_factory=lambda: [0] * 3)
    stack_depth: int = 0
    dcl: int = 0
    src: int = 0
    test: int = 0


class Intel4004(CPU):
    name = "Intel 4004"
    capabilities = CPUCapabilities(
        word_size=4, address_width=12, has_memory_bus=False, has_io_ports=True, cycle_accurate=True
    )

    def __init__(self, bus: Intel4004Bus):
        self.bus = bus
        self.state = Intel4004State()
        self.reset()

    @property
    def pc(self):
        return self.state.pc

    @pc.setter
    def pc(self, v):
        self.state.pc = v & 0xFFF

    @property
    def accumulator(self):
        return self.state.accumulator

    @accumulator.setter
    def accumulator(self, v):
        self.state.accumulator = v & 0xF

    @property
    def carry(self):
        return self.state.carry

    @carry.setter
    def carry(self, v):
        self.state.carry = v & 1

    @property
    def register_values(self):
        return self.state.registers

    @property
    def stack(self):
        return self.state.stack

    def reset(self):
        self.state = Intel4004State()

    def set_test(self, value):
        self.state.test = int(bool(value))

    def tick(self, cycles=1):
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        while cycles:
            cycles -= self.step()

    def step(self):
        self._timing_events = ()
        start_pc = self.pc
        op = self._fetch()
        self._execute(op)
        info = INSTRUCTIONS.get(op)
        length = info.length if info else 1
        cycles = info.cycles if info else instruction_clock_periods(length)
        timing_cycles = cycles // 8
        self._timing_events = instruction_timing(timing_cycles, start_pc)
        return cycles

    @property
    def timing_events(self) -> tuple[Intel4004TimingEvent, ...]:
        return getattr(self, "_timing_events", ())

    def trace_next_instruction(self) -> tuple[Intel4004TimingEvent, ...]:
        self.step()
        return self.timing_events

    def registers(self):
        vals = self.register_values
        return (
            RegisterInfo("PC", 12, self.pc, "control"),
            RegisterInfo("A", 4, self.accumulator, "accumulator"),
            RegisterInfo("CY", 1, self.carry, "flags"),
            RegisterInfo("DCL", 4, self.state.dcl, "control"),
            RegisterInfo("SRC", 8, self.state.src, "control"),
            *(RegisterInfo(f"R{i:X}", 4, v, "index") for i, v in enumerate(vals)),
        )

    def save_state(self) -> dict[str, Any]:
        return {
            "pc": self.pc,
            "accumulator": self.accumulator,
            "carry": self.carry,
            "registers": list(self.register_values),
            "stack": list(self.stack),
            "stack_depth": self.state.stack_depth,
            "dcl": self.state.dcl,
            "src": self.state.src,
            "test": self.state.test,
        }

    def load_state(self, s):
        regs = list(s["registers"])
        stack = list(s["stack"])
        if len(regs) != 16 or len(stack) != 3:
            raise ValueError("invalid 4004 state")
        self.state = Intel4004State(
            int(s["pc"]) & 0xFFF,
            int(s["accumulator"]) & 0xF,
            int(s["carry"]) & 1,
            [v & 0xF for v in regs],
            [v & 0xFFF for v in stack],
            int(s["stack_depth"]),
            int(s["dcl"]) & 0xF,
            int(s["src"]) & 0xFF,
            int(s["test"]) & 1,
        )

    def _fetch(self):
        v = self.bus.read_program(self.pc) & 0xFF
        self.pc = self.pc + 1
        return v

    def _fetch_byte(self):
        return self._fetch()

    def _execute(self, op):
        if op == 0:
            return
        top = op & 0xF0
        n = op & 0xF
        r = self.register_values
        if top == 0x10:
            self._jcn(n)
        elif top == 0x20:
            if n & 1:
                self.state.src = (r[(n >> 1) * 2] << 4) | r[(n >> 1) * 2 + 1]
            else:
                self._fim(n >> 1)
        elif top == 0x30:
            pair = n >> 1
            if n & 1:
                self.pc = (self.pc & 0xF00) | ((r[pair * 2] << 4) | r[pair * 2 + 1])
            else:
                a = (self.pc & 0xF00) | ((r[0] << 4) | r[1])
                v = self.bus.read_program(a) & 0xFF
                r[pair * 2] = v >> 4
                r[pair * 2 + 1] = v & 0xF
        elif top == 0x40:
            self.pc = (n << 8) | self._fetch_byte()
        elif top == 0x50:
            target = (n << 8) | self._fetch_byte()
            self._push(self.pc)
            self.pc = target
        elif top == 0x60:
            r[n] = (r[n] + 1) & 0xF
        elif top == 0x70:
            self._isz(n)
        elif top == 0x80:
            self._add(r[n])
        elif top == 0x90:
            self._sub(r[n])
        elif top == 0xA0:
            self.accumulator = r[n]
        elif top == 0xB0:
            self.accumulator, r[n] = r[n], self.accumulator
        elif top == 0xC0:
            self.accumulator = n
            self.pc = self._pop()
        elif top == 0xD0:
            self.accumulator = n
        elif top == 0xE0:
            self._io(n)
        elif top == 0xF0:
            self._acc(n)
        else:
            raise ValueError(f"unimplemented 4004 opcode {op:02X}")

    def _fim(self, p):
        v = self._fetch_byte()
        self.register_values[p * 2] = v >> 4
        self.register_values[p * 2 + 1] = v & 0xF

    def _jcn(self, c):
        target = self._fetch_byte()
        cond = bool(
            (c & 4 and self.accumulator == 0)
            or (c & 2 and self.carry)
            or (c & 1 and not self.state.test)
        )
        if c & 8:
            cond = not cond
        if cond:
            self.pc = (self.pc & 0xF00) | target

    def _isz(self, n):
        target = self._fetch_byte()
        self.register_values[n] = (self.register_values[n] + 1) & 0xF
        if self.register_values[n] != 0:
            self.pc = (self.pc & 0xF00) | target

    def _add(self, v):
        x = self.accumulator + v + self.carry
        self.accumulator = x & 0xF
        self.carry = int(x > 15)

    def _sub(self, v):
        # Link is "no borrow": A <- A - v - (1-CY), CY=1 iff no borrow.
        x = self.accumulator - v - (1 - self.carry)
        self.accumulator = x & 0xF
        self.carry = int(x >= 0)

    def _io(self, n):
        bank = self._ram_bank()
        chip = (self.state.src >> 6) & 3
        reg = (self.state.src >> 4) & 3
        char = self.state.src & 15
        romchip = (self.state.src >> 4) & 15
        operation = {
            0: "WRM",
            1: "WMP",
            4: "WRO",
            5: "WR1",
            6: "WR2",
            8: "SBM",
            9: "ROM",
            11: "ADM",
            12: "RDO",
            13: "RD1",
            14: "RD2",
            15: "RD3",
        }.get(n)
        executor = getattr(self.bus, "execute_4269_io", None)
        if operation is not None and executor is not None:
            handled, value = executor(operation, self.accumulator, self.state.src)
            if handled:
                if value is not None:
                    if operation == "ADM":
                        self._add(value)
                    elif operation == "SBM":
                        self._sub(value)
                    else:
                        self.accumulator = value & 0xF
                return
        if n == 0:
            memory_writer = getattr(self.bus, "write_memory_port", None)
            if memory_writer is not None and memory_writer(self.accumulator, self.state.src):
                return
            self.bus.write_ram(bank, chip, reg, char, self.accumulator)
        elif n == 1:
            external = getattr(self.bus, "external_4265", None)
            if external is not None:
                external.wmp(self.accumulator)
            else:
                mode_writer = getattr(self.bus, "write_4269_mode", None)
                if mode_writer is not None and mode_writer(self.accumulator, self.state.src):
                    return
                self.bus.write_ram_port(bank, chip, self.accumulator)
        elif n == 2:
            writer = getattr(self.bus, "write_4269", None)
            if writer is None or not writer(self.accumulator, self.state.src):
                writer = getattr(self.bus, "write_4308_io", None)
                if writer is None or not writer(self.state.src, self.accumulator):
                    self.bus.write_rom_io(romchip, self.accumulator)
        elif n == 3:
            writer = getattr(self.bus, "write_program_memory_nibble", None)
            if writer is None:
                raise NotImplementedError("WPM requires programmable-memory hardware")
            external = getattr(self.bus, "external_4265", None)
            if external is not None:
                external.wmp(self.accumulator)
            else:
                writer(self.state.src, self.accumulator)
        elif n <= 7:
            page_writer = getattr(self.bus, "select_memory_page_write", None)
            if page_writer is not None and page_writer(n - 4, self.accumulator, self.state.src):
                return
            self.bus.write_ram_status(bank, chip, reg, n - 4, self.accumulator)
        elif n == 8:
            memory_reader = getattr(self.bus, "read_memory_port", None)
            value = memory_reader(self.state.src) if memory_reader is not None else None
            self._sub(value if value is not None else self.bus.read_ram(bank, chip, reg, char))
        elif n == 9:
            memory_reader = getattr(self.bus, "read_memory_port", None)
            value = memory_reader(self.state.src) if memory_reader is not None else None
            self.accumulator = (
                value if value is not None else self.bus.read_ram(bank, chip, reg, char)
            )
        elif n == 10:
            reader = getattr(self.bus, "read_4269", None)
            value = reader(self.state.src) if reader is not None else None
            if value is None:
                reader = getattr(self.bus, "read_4308_io", None)
                value = reader(self.state.src) if reader is not None else None
            self.accumulator = self.bus.read_rom_io(romchip) if value is None else value
        elif n == 11:
            memory_reader = getattr(self.bus, "read_memory_port", None)
            value = memory_reader(self.state.src) if memory_reader is not None else None
            self._add(value if value is not None else self.bus.read_ram(bank, chip, reg, char))
        else:
            page_reader = getattr(self.bus, "select_memory_page_read", None)
            value = page_reader(n - 12, self.state.src) if page_reader is not None else None
            self.accumulator = (
                value if value is not None else self.bus.read_ram_status(bank, chip, reg, n - 12)
            )

    def _ram_bank(self) -> int:
        """Translate the 3-bit DCL code to the conventional 0..7 bank number.

        The MCS-4 uses CM-RAM0 directly and CM-RAM1..3 as the three inputs
        to an optional 3-to-8 decoder.  Thus the codes are not numerically
        identical to the resulting bank numbers: 0,1,2,4 select banks 0..3,
        while 3,5,6,7 select decoder banks 4..7.
        """
        code = self.state.dcl & 0x7
        return {0: 0, 1: 1, 2: 2, 4: 3, 3: 4, 5: 5, 6: 6, 7: 7}[code]

    def _acc(self, n):
        if n == 0:
            self.accumulator = 0
            self.carry = 0
        elif n == 1:
            self.carry = 0
        elif n == 2:
            x = self.accumulator + 1
            self.accumulator = x & 15
            self.carry = int(x > 15)
        elif n == 3:
            self.carry ^= 1
        elif n == 4:
            self.accumulator ^= 15
        elif n == 5:
            c = self.carry
            self.carry = (self.accumulator >> 3) & 1
            self.accumulator = ((self.accumulator << 1) | c) & 15
        elif n == 6:
            c = self.carry
            self.carry = self.accumulator & 1
            self.accumulator = ((c << 3) | (self.accumulator >> 1)) & 15
        elif n == 7:
            self.accumulator = self.carry
            self.carry = 0
        elif n == 8:
            old = self.accumulator
            self.accumulator = (old - 1) & 15
            self.carry = int(old != 0)
        elif n == 9:
            self.accumulator = 10 if self.carry else 9
            self.carry = 0
        elif n == 10:
            self.carry = 1
        elif n == 11:
            if self.accumulator > 9 or self.carry:
                x = self.accumulator + 6
                self.accumulator = x & 15
                if x > 15:
                    self.carry = 1
        elif n == 12:
            self.accumulator = {0: 0, 1: 1, 2: 2, 4: 3, 8: 4}.get(self.accumulator, 15)
        elif n == 13:
            self.state.dcl = self.accumulator & 7
        else:
            raise ValueError(f"unimplemented 4004 opcode F{n:X}")

    def _push(self, v):
        s = self.stack
        if self.state.stack_depth < 3:
            for i in range(self.state.stack_depth, 0, -1):
                s[i] = s[i - 1]
            self.state.stack_depth += 1
        else:
            s[2] = s[1]
            s[1] = s[0]
        s[0] = v & 0xFFF

    def _pop(self):
        if not self.state.stack_depth:
            return 0
        v = self.stack[0]
        self.stack[0], self.stack[1] = self.stack[1], self.stack[2]
        self.stack[2] = 0
        self.state.stack_depth -= 1
        return v
