# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Protocol, Sequence, cast

from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo

from .instructions import InstructionInfo, instruction
from .timing import Intel8008BusEvent, Intel8008CycleType, Intel8008State, Intel8008StateEvent


class Intel8008Bus(Protocol):
    ready: bool

    def read_program(self, address: int) -> int: ...
    def write_program(self, address: int, value: int) -> None: ...
    def read_port(self, port: int) -> int: ...
    def write_port(self, port: int, value: int) -> None: ...


class Intel8008(CPU):
    """Intel 8008 CPU execution core."""

    name = "Intel 8008"
    capabilities = CPUCapabilities(
        word_size=8,
        address_width=14,
        has_memory_bus=True,
        has_io_ports=True,
        has_interrupts=True,
        cycle_accurate=True,
        supports_call_stack=True,
        supports_step_over=True,
        supports_step_out=True,
    )

    REGISTER_NAMES = ("A", "B", "C", "D", "E", "H", "L")

    # Conditional control opcode groups. Each entry is (condition, call, jump).
    _CONTROL = {
        0x40: (0, False),
        0x42: (0, True),
        0x44: (None, False),
        0x46: (None, True),
        0x48: (2, False),
        0x4A: (2, True),
        0x4C: (None, False),
        0x4E: (None, True),
        0x50: (4, False),
        0x52: (4, True),
        0x54: (None, False),
        0x56: (None, True),
        0x58: (6, False),
        0x5A: (6, True),
        0x5C: (None, False),
        0x5E: (None, True),
        0x60: (1, False),
        0x62: (1, True),
        0x64: (None, False),
        0x66: (None, True),
        0x68: (3, False),
        0x6A: (3, True),
        0x6C: (None, False),
        0x6E: (None, True),
        0x70: (5, False),
        0x72: (5, True),
        0x74: (None, False),
        0x76: (None, True),
        0x78: (7, False),
        0x7A: (7, True),
        0x7C: (None, False),
        0x7E: (None, True),
    }

    # Return conditions: None = unconditional.
    _RETURNS = {
        0x03: 0,
        0x07: None,
        0x0B: 2,
        0x13: 4,
        0x1B: 6,
        0x23: 1,
        0x2B: 3,
        0x33: 5,
        0x3B: 7,
        0x0F: None,
        0x17: None,
        0x1F: None,
        0x27: None,
        0x2F: None,
        0x37: None,
        0x3F: None,
    }

    def __init__(self, bus: Intel8008Bus):
        self.bus = bus
        self.reset()

    def reset(self) -> None:
        self.pc = 0
        self.registers8 = [0] * 7
        self.carry = 0
        self.zero = 0
        self.sign = 0
        self.parity = 1
        self.stack = [0] * 8
        self.stack_depth = 0
        self.halted = False
        self.interrupt_pending = False
        self.interrupt_line = False
        self.startup_remaining = 0
        self._timing_events: Sequence[Intel8008StateEvent] = ()
        self._bus_events: Sequence[Intel8008BusEvent] = ()

    @property
    def accumulator(self) -> int:
        return self.registers8[0]

    @accumulator.setter
    def accumulator(self, value: int) -> None:
        self.registers8[0] = value & 0xFF

    @property
    def registers_values(self) -> list[int]:
        return self.registers8

    def registers(self) -> tuple[RegisterInfo, ...]:
        return (
            RegisterInfo("PC", 14, self.pc, "control"),
            *(
                RegisterInfo(name, 8, self.registers8[i], "general")
                for i, name in enumerate(self.REGISTER_NAMES)
            ),
            RegisterInfo("CY", 1, self.carry, "flags"),
            RegisterInfo("Z", 1, self.zero, "flags"),
            RegisterInfo("S", 1, self.sign, "flags"),
            RegisterInfo("P", 1, self.parity, "flags"),
        )

    def save_state(self) -> dict[str, Any]:
        return {
            "pc": self.pc,
            "registers": list(self.registers8),
            "carry": self.carry,
            "zero": self.zero,
            "sign": self.sign,
            "parity": self.parity,
            "stack": list(self.stack),
            "stack_depth": self.stack_depth,
            "halted": self.halted,
            "interrupt_pending": self.interrupt_pending,
            "interrupt_line": self.interrupt_line,
            "startup_remaining": self.startup_remaining,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        registers = list(state["registers"])
        stack = list(state["stack"])
        if len(registers) != 7 or len(stack) != 8:
            raise ValueError("invalid 8008 state")
        depth = int(state["stack_depth"])
        if not 0 <= depth <= 8:
            raise ValueError("invalid 8008 stack depth")
        self.pc = int(state["pc"]) & 0x3FFF
        self.registers8 = [int(v) & 0xFF for v in registers]
        self.carry = int(state["carry"]) & 1
        self.zero = int(state["zero"]) & 1
        self.sign = int(state["sign"]) & 1
        self.parity = int(state["parity"]) & 1
        self.stack = [int(v) & 0x3FFF for v in stack]
        self.stack_depth = depth
        self.halted = bool(state["halted"])
        self.interrupt_pending = bool(state["interrupt_pending"])
        self.interrupt_line = bool(state.get("interrupt_line", self.interrupt_pending))
        self.startup_remaining = max(0, int(state.get("startup_remaining", 0)))

    @staticmethod
    def instruction_info(opcode: int) -> InstructionInfo:
        return instruction(opcode)

    def request_interrupt(self) -> None:
        """Assert the 8008 interrupt input.

        The request is recognized at the next instruction-fetch boundary.
        A request also releases STOPPED/HALT, matching the hardware behavior.
        """
        self.interrupt_line = True
        self.interrupt_pending = True
        if self.startup_remaining == 0:
            self.halted = False

    def clear_interrupt(self) -> None:
        """Release the external interrupt input before acknowledgement."""
        self.interrupt_line = False
        # A request is recognized only while the interrupt input is asserted
        # at the next instruction-fetch boundary.  If the line is released
        # before that boundary, the request must not be acknowledged.
        self.interrupt_pending = False

    def power_on_reset(self) -> None:
        """Model the documented power-on initialization sequence.

        The real 8008 enters STOPPED and requires sixteen clock periods to
        clear its dynamic state before normal operation can begin. The next
        interrupt releases STOPPED; the startup counter is exposed so a
        system-level emulator can model those clock periods explicitly.
        """
        self.reset()
        self.halted = True
        self.startup_remaining = 16

    def startup_tick(self, clock_periods: int = 1) -> int:
        """Advance the modeled power-on clearing interval."""
        if clock_periods < 0:
            raise ValueError("clock_periods must not be negative")
        consumed = min(clock_periods, self.startup_remaining)
        self.startup_remaining -= consumed
        return consumed

    @property
    def bus_events(self) -> tuple[Intel8008BusEvent, ...]:
        """Return the most recently generated external bus events."""
        return tuple(getattr(self, "_bus_events", ()))

    @property
    def timing_events(self) -> tuple[Intel8008StateEvent, ...]:
        """Return the most recently generated architectural timing events."""
        return tuple(self._timing_events)

    @staticmethod
    def _timing_cycle_type(opcode: int) -> Intel8008CycleType:
        if 0x41 <= opcode <= 0x7F and (opcode & 1):
            return Intel8008CycleType.PCC
        if opcode & 0xC7 == 0x06 or opcode in {
            0x04,
            0x0C,
            0x14,
            0x1C,
            0x24,
            0x2C,
            0x34,
            0x3C,
        }:
            return Intel8008CycleType.PCR
        if 0x80 <= opcode <= 0xBF and (opcode & 7) == 7:
            return Intel8008CycleType.PCR
        if 0xC0 <= opcode <= 0xFE and ((opcode >> 3) & 7) == 7:
            return Intel8008CycleType.PCW
        return Intel8008CycleType.PCI

    @staticmethod
    def _state_sequence(states: int, interrupt: bool = False) -> tuple[Intel8008State, ...]:
        if states == 3:
            return (
                Intel8008State.T1I if interrupt else Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
            )
        if states == 4:
            return (
                Intel8008State.T1I if interrupt else Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.STOPPED,
            )
        if states == 5:
            return (
                Intel8008State.T1I if interrupt else Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T4,
                Intel8008State.T5,
            )
        # Multi-cycle instructions use the normal 3-state bus cycle followed by
        # the execution states of the final cycle. Exact per-cycle bus actions
        # are added in Phase 4c-2.
        if states == 6:
            return (
                Intel8008State.T1I if interrupt else Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
            )
        if states == 7:
            first = Intel8008State.T1I if interrupt else Intel8008State.T1
            return (
                first,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T4,
            )
        if states == 8:
            first = Intel8008State.T1I if interrupt else Intel8008State.T1
            return (
                first,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T4,
                Intel8008State.T5,
            )
        if states == 9:
            first = Intel8008State.T1I if interrupt else Intel8008State.T1
            return (
                first,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
            )
        if states == 11:
            first = Intel8008State.T1I if interrupt else Intel8008State.T1
            return (
                first,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T1,
                Intel8008State.T2,
                Intel8008State.T3,
                Intel8008State.T4,
                Intel8008State.T5,
            )
        raise ValueError(f"unsupported 8008 timing length {states}")

    def trace_next_instruction(self) -> tuple[Intel8008StateEvent, ...]:
        """Execute one instruction and expose its external T-state schedule."""
        self._trace_instruction()
        return self.timing_events

    def trace_next_instruction_bus(self) -> tuple[Intel8008BusEvent, ...]:
        """Execute one instruction and expose its T1/T2/T3 bus transfers.

        This is the Phase 4c-2 external-cycle model. It models the 8008's
        multiplexed address/data bus at the machine-cycle level; T4/T5 remain
        internal execution states and therefore have no external memory-cycle
        transfer.
        """
        self._trace_instruction()
        return self.bus_events

    def _trace_instruction(self) -> None:
        self._bus_events = []
        if self.interrupt_pending:
            interrupted_pc = self.pc
            opcode: Any = getattr(self.bus, "interrupt_opcode", 0x05)
            if callable(opcode):
                opcode = opcode()
            opcode = int(opcode) & 0xFF
            self._accept_interrupt()
            info = instruction(opcode)
            states = info.states[0] if info.states else 3
            wait_states = self._wait_states() if self._ready() else max(1, self._wait_states())
            timing: list[Intel8008StateEvent] = []
            cycle = 1
            for state in self._state_sequence(states, interrupt=True):
                if state in (Intel8008State.T1, Intel8008State.T1I):
                    if state is not Intel8008State.T1I:
                        cycle += 1
                timing.append(
                    Intel8008StateEvent(
                        state, self._timing_cycle_type(opcode), interrupted_pc, interrupt=True
                    )
                )
                if state is Intel8008State.T2:
                    for _ in range(wait_states):
                        timing.append(
                            Intel8008StateEvent(
                                Intel8008State.WAIT,
                                self._timing_cycle_type(opcode),
                                interrupted_pc,
                                interrupt=True,
                                wait=True,
                            )
                        )
            self._timing_events = tuple(timing)
            self._bus_events = self._build_interrupt_bus_trace(
                interrupted_pc, opcode, states, wait_states
            )
            return

        if self.halted:
            self._timing_events = (Intel8008StateEvent(Intel8008State.STOPPED, None, self.pc),)
            self._bus_events = ()
            return

        start_pc = self.pc
        opcode = self._fetch8()
        before = self.pc
        states = self._execute(opcode)
        wait_states = self._wait_states() if self._ready() else max(1, self._wait_states())
        timing: list[Intel8008StateEvent] = []
        for state in self._state_sequence(states):
            timing.append(Intel8008StateEvent(state, self._timing_cycle_type(opcode), self.pc))
            if state is Intel8008State.T2:
                for _ in range(wait_states):
                    timing.append(
                        Intel8008StateEvent(
                            Intel8008State.WAIT, self._timing_cycle_type(opcode), self.pc, wait=True
                        )
                    )
        self._timing_events = tuple(timing)
        self._bus_events = self._build_bus_trace(start_pc, opcode, states, before)

    def _ready(self) -> bool:
        ready = getattr(self.bus, "ready", True)
        return bool(ready() if callable(ready) else ready)

    def _wait_states(self) -> int:
        """Return deterministic WAIT states requested by a simple bus model."""
        value: Any = getattr(self.bus, "wait_states", 0)
        if callable(value):
            value = value()
        return max(0, int(value))

    def _make_cycle_events(
        self,
        address: int,
        cycle_type: Intel8008CycleType,
        interrupt: bool,
        data: int | None,
        cycle: int,
        wait_states: int = 0,
    ) -> tuple[Intel8008BusEvent, ...]:
        address &= 0x3FFF
        control = {
            Intel8008CycleType.PCI: 0b00,
            Intel8008CycleType.PCR: 0b01,
            Intel8008CycleType.PCC: 0b10,
            Intel8008CycleType.PCW: 0b11,
        }[cycle_type]
        events = [
            Intel8008BusEvent(
                Intel8008State.T1I if interrupt else Intel8008State.T1,
                cycle_type,
                address=address,
                data=address & 0xFF,
                direction="out",
                interrupt=interrupt,
                sync=True,
                cycle=cycle,
            ),
            Intel8008BusEvent(
                Intel8008State.T2,
                cycle_type,
                address=address,
                data=((address >> 8) & 0x3F) | (control << 6),
                direction="out",
                interrupt=interrupt,
                cycle=cycle,
            ),
        ]
        for _ in range(wait_states):
            events.append(
                Intel8008BusEvent(
                    Intel8008State.WAIT,
                    cycle_type,
                    address=address,
                    data=None,
                    direction=None,
                    interrupt=interrupt,
                    cycle=cycle,
                )
            )
        if cycle_type == Intel8008CycleType.PCW:
            events.append(
                Intel8008BusEvent(
                    Intel8008State.T3,
                    cycle_type,
                    address=address,
                    data=data,
                    direction="out",
                    interrupt=interrupt,
                    cycle=cycle,
                )
            )
        else:
            events.append(
                Intel8008BusEvent(
                    Intel8008State.T3,
                    cycle_type,
                    address=address,
                    data=data,
                    direction="in",
                    interrupt=interrupt,
                    cycle=cycle,
                )
            )
        return tuple(events)

    def _build_interrupt_bus_trace(
        self, interrupted_pc: int, opcode: int, states: int, wait_states: int
    ) -> tuple[Intel8008BusEvent, ...]:
        """Build the external cycles generated by an accepted interrupt.

        T1I supplies the interrupted PC address without advancing the PC, and
        T3 receives the externally jammed instruction. If that instruction
        needs additional bytes/cycles, those bytes are fetched from the
        interrupted address onward on subsequent machine cycles.
        """
        events: list[Intel8008BusEvent] = []
        events.extend(
            self._make_cycle_events(
                interrupted_pc, Intel8008CycleType.PCI, True, opcode, 1, wait_states
            )
        )

        cycle_type = Intel8008CycleType.PCI
        if opcode in self._CONTROL:
            cycle_type = Intel8008CycleType.PCR
            for n in (0, 1):
                addr = (interrupted_pc + n) & 0x3FFF
                value = self._peek_program(addr)
                events.extend(
                    self._make_cycle_events(addr, cycle_type, True, value, n + 2, wait_states)
                )
        elif 0x41 <= opcode <= 0x7F and (opcode & 1):
            events.extend(
                self._make_cycle_events(
                    interrupted_pc, Intel8008CycleType.PCC, True, None, 2, wait_states
                )
            )
        elif instruction(opcode).length > 1:
            addr = interrupted_pc & 0x3FFF
            value = self._peek_program(addr)
            events.extend(
                self._make_cycle_events(addr, Intel8008CycleType.PCR, True, value, 2, wait_states)
            )

        return tuple(events)

    def _build_bus_trace(
        self, start_pc: int, opcode: int, states: int, before: int
    ) -> tuple[Intel8008BusEvent, ...]:
        events: list[Intel8008BusEvent] = []
        # Cycle 1 is always the instruction fetch (PCI).
        wait_states = self._wait_states() if self._ready() else max(1, self._wait_states())
        events.extend(
            self._make_cycle_events(start_pc, Intel8008CycleType.PCI, False, opcode, 1, wait_states)
        )

        # Additional cycle addresses/data are derived from the instruction
        # encoding and pre-execution machine state. The functional engine has
        # already advanced PC, so reconstruct the operand locations here.
        if opcode in {0x04, 0x0C, 0x14, 0x1C, 0x24, 0x2C, 0x34, 0x3C} or (opcode & 0xC7) == 0x06:
            addr = (start_pc + 1) & 0x3FFF
            value = self._peek_program(addr)
            events.extend(
                self._make_cycle_events(addr, Intel8008CycleType.PCR, False, value, 2, wait_states)
            )
        elif 0x41 <= opcode <= 0x7F and (opcode & 1):
            events.extend(
                self._make_cycle_events(0, Intel8008CycleType.PCC, False, None, 2, wait_states)
            )
        elif opcode in self._CONTROL:
            for n in (1, 2):
                addr = (start_pc + n) & 0x3FFF
                value = self._peek_program(addr)
                events.extend(
                    self._make_cycle_events(
                        addr, Intel8008CycleType.PCR, False, value, n + 1, wait_states
                    )
                )
        elif 0x80 <= opcode <= 0xBF and (opcode & 7) == 7:
            hl = ((self.registers8[5] << 8) | self.registers8[6]) & 0x3FFF
            value = self.bus.read_program(hl) & 0xFF
            events.extend(
                self._make_cycle_events(hl, Intel8008CycleType.PCR, False, value, 2, wait_states)
            )
        elif 0xC0 <= opcode <= 0xFE:
            dst = (opcode >> 3) & 7
            src = opcode & 7
            if dst == 7 and src != 7:
                hl = ((self.registers8[5] << 8) | self.registers8[6]) & 0x3FFF
                # Source value is still available in the destination-independent register.
                value = self.registers8[src]
                events.extend(
                    self._make_cycle_events(
                        hl, Intel8008CycleType.PCW, False, value, 2, wait_states
                    )
                )
            elif src == 7:
                hl = ((self.registers8[5] << 8) | self.registers8[6]) & 0x3FFF
                value = self.bus.read_program(hl) & 0xFF
                events.extend(
                    self._make_cycle_events(
                        hl, Intel8008CycleType.PCR, False, value, 2, wait_states
                    )
                )
        return tuple(events)

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        while cycles:
            cycles -= self.step()

    def step(self) -> int:
        if self.startup_remaining:
            return 4
        if self.interrupt_pending:
            self._accept_interrupt()
            return 4
        if self.halted:
            return 4
        return self._execute(self._fetch8())

    def _peek_program(self, address: int) -> int:
        peek = getattr(self.bus, "peek_program", None)
        if callable(peek):
            return int(cast(Any, peek)(address)) & 0xFF
        return int(self.bus.read_program(address)) & 0xFF

    def _fetch8(self) -> int:
        value = self.bus.read_program(self.pc) & 0xFF
        self.pc = (self.pc + 1) & 0x3FFF
        return value

    def _fetch_address(self) -> int:
        low = self._fetch8()
        high = self._fetch8() & 0x3F
        return low | (high << 8)

    def _hl_address(self) -> int:
        return ((self.registers8[5] << 8) | self.registers8[6]) & 0x3FFF

    def _read_m(self) -> int:
        return self.bus.read_program(self._hl_address()) & 0xFF

    def _write_m(self, value: int) -> None:
        self.bus.write_program(self._hl_address(), value & 0xFF)

    def _push(self, value: int) -> None:
        if self.stack_depth < 8:
            for i in range(self.stack_depth, 0, -1):
                self.stack[i] = self.stack[i - 1]
            self.stack_depth += 1
        else:
            for i in range(7, 0, -1):
                self.stack[i] = self.stack[i - 1]
        self.stack[0] = value & 0x3FFF

    def _pop(self) -> int:
        if self.stack_depth == 0:
            return 0
        value = self.stack[0]
        for i in range(7):
            self.stack[i] = self.stack[i + 1]
        self.stack[7] = 0
        self.stack_depth -= 1
        return value

    @staticmethod
    def _even_parity(value: int) -> int:
        return int((value & 0xFF).bit_count() % 2 == 0)

    def _set_szp(self, value: int) -> None:
        value &= 0xFF
        self.zero = int(value == 0)
        self.sign = (value >> 7) & 1
        self.parity = self._even_parity(value)

    def _add(self, value: int, carry_in: int = 0) -> None:
        total = self.accumulator + (value & 0xFF) + carry_in
        self.carry = int(total > 0xFF)
        self.accumulator = total
        self._set_szp(self.accumulator)

    def _sub(self, value: int, borrow: int = 0) -> None:
        total = self.accumulator - (value & 0xFF) - borrow
        # 8008 carry is set when the subtraction requires a borrow.
        self.carry = int(total < 0)
        self.accumulator = total
        self._set_szp(self.accumulator)

    def _compare(self, value: int) -> None:
        total = self.accumulator - (value & 0xFF)
        self.carry = int(total < 0)
        self._set_szp(total)

    def _condition(self, code: int) -> bool:
        return bool(
            (code == 0 and not self.carry)
            or (code == 1 and self.carry)
            or (code == 2 and not self.zero)
            or (code == 3 and self.zero)
            or (code == 4 and not self.sign)
            or (code == 5 and self.sign)
            or (code == 6 and not self.parity)
            or (code == 7 and self.parity)
        )

    def _execute(self, op: int) -> int:
        # Three encodings are documented as HLT: 000, 001 and 377 octal.
        if op in (0x00, 0x01, 0xFF):
            self.halted = True
            return 4

        # Rotate group.
        if op in (0x02, 0x0A, 0x12, 0x1A):
            old = self.accumulator
            if op == 0x02:  # RLC
                self.carry = old >> 7
                self.accumulator = ((old << 1) | (old >> 7)) & 0xFF
            elif op == 0x0A:  # RRC
                self.carry = old & 1
                self.accumulator = ((old >> 1) | ((old & 1) << 7)) & 0xFF
            elif op == 0x12:  # RAL
                old_carry = self.carry
                self.carry = old >> 7
                self.accumulator = (old << 1) | old_carry
            else:  # RAR
                old_carry = self.carry
                self.carry = old & 1
                self.accumulator = (old >> 1) | (old_carry << 7)
            return 5

        # Conditional/unconditional returns.
        if op in self._RETURNS:
            condition = self._RETURNS[op]
            if condition is None or self._condition(condition):
                self.pc = self._pop()
                return 5
            return 3

        # Restart.
        if op & 0xC7 == 0x05:
            self._push(self.pc)
            self.pc = ((op >> 3) & 7) * 8
            return 5

        # Increment/decrement index registers. r=0 forms are HLT aliases.
        if op & 0xC7 in (0x00, 0x01):
            r = (op >> 3) & 7
            if r == 0:
                self.halted = True
                return 4
            if r == 7:
                raise ValueError(f"reserved 8008 opcode {op:02X}")
            if op & 1:
                self.registers8[r] = (self.registers8[r] - 1) & 0xFF
            else:
                self.registers8[r] = (self.registers8[r] + 1) & 0xFF
            self._set_szp(self.registers8[r])
            return 5

        # Immediate register load / LMI.
        if op & 0xC7 == 0x06:
            r = (op >> 3) & 7
            value = self._fetch8()
            if r == 7:
                self._write_m(value)
                return 9
            self.registers8[r] = value
            return 8

        # Immediate ALU group.
        immediate = {
            0x04: "add",
            0x0C: "adc",
            0x14: "sub",
            0x1C: "sbb",
            0x24: "and",
            0x2C: "xor",
            0x34: "or",
            0x3C: "cmp",
        }
        if op in immediate:
            value = self._fetch8()
            family = immediate[op]
            if family == "add":
                self._add(value)
            elif family == "adc":
                self._add(value, self.carry)
            elif family == "sub":
                self._sub(value)
            elif family == "sbb":
                self._sub(value, self.carry)
            elif family == "and":
                self.accumulator &= value
                self.carry = 0
                self._set_szp(self.accumulator)
            elif family == "xor":
                self.accumulator ^= value
                self.carry = 0
                self._set_szp(self.accumulator)
            elif family == "or":
                self.accumulator |= value
                self.carry = 0
                self._set_szp(self.accumulator)
            else:
                self._compare(value)
            return 8

        # Input/output. Odd opcodes in the 40-7F range are INP; OUT occupies
        # the corresponding odd opcode in the 50-7F range.
        if 0x41 <= op <= 0x7F and (op & 1):
            if op < 0x51:
                port = (op - 0x41) // 2
                self.accumulator = self.bus.read_port(port)
            else:
                port = (op - 0x51) // 2 + 8
                self.bus.write_port(port, self.accumulator)
            return 8 if op < 0x51 else 6

        # Conditional/unconditional jump and call instructions.
        if op in self._CONTROL:
            condition, call = self._CONTROL[op]
            target = self._fetch_address()
            taken = condition is None or self._condition(condition)
            if taken:
                if call:
                    self._push(self.pc)
                self.pc = target
            return 11 if taken else 9

        # Register ALU operations, including M (r=7).
        if 0x80 <= op <= 0xBF:
            family = (op >> 3) & 7
            r = op & 7
            value = self._read_m() if r == 7 else self.registers8[r]
            if family == 0:
                self._add(value)
            elif family == 1:
                self._add(value, self.carry)
            elif family == 2:
                self._sub(value)
            elif family == 3:
                self._sub(value, self.carry)
            elif family == 4:
                self.accumulator &= value
                self.carry = 0
                self._set_szp(self.accumulator)
            elif family == 5:
                self.accumulator ^= value
                self.carry = 0
                self._set_szp(self.accumulator)
            elif family == 6:
                self.accumulator |= value
                self.carry = 0
                self._set_szp(self.accumulator)
            else:
                self._compare(value)
            return 8 if r == 7 else 5

        # Register-to-register, register-to-memory, and memory-to-register.
        if 0xC0 <= op <= 0xFE:
            dst = (op >> 3) & 7
            src = op & 7
            if dst == 7 and src == 7:
                raise ValueError("invalid 8008 LMM opcode")
            if dst == 7:
                self._write_m(self.registers8[src])
                return 7
            if src == 7:
                self.registers8[dst] = self._read_m()
                return 8
            self.registers8[dst] = self.registers8[src]
            return 5

        if instruction(op).mnemonic == "RESERVED":
            raise ValueError(f"reserved 8008 opcode {op:02X}")
        raise ValueError(f"unimplemented 8008 opcode {op:02X}")

    def _accept_interrupt(self) -> None:
        self.interrupt_pending = False
        self.interrupt_line = False
        opcode: Any = getattr(self.bus, "interrupt_opcode", 0x05)
        if callable(opcode):
            opcode = opcode()
        opcode = int(opcode) & 0xFF

        # During T1I the program counter is not advanced. The normal interrupt
        # mechanism supplies a restart or call instruction, while the
        # interrupted PC remains the return address saved by the interrupt
        # sequence. Model that distinction explicitly for CAL instructions.
        interrupted_pc = self.pc
        if opcode in self._CONTROL and self._CONTROL[opcode][1]:
            target = self.bus.read_program(self.pc) & 0xFF
            high = self.bus.read_program((self.pc + 1) & 0x3FFF) & 0x3F
            self._push(interrupted_pc)
            self.pc = target | (high << 8)
            return

        self._execute(opcode)
        if opcode & 0xC7 == 0x05:
            self.stack[0] = interrupted_pc & 0x3FFF
