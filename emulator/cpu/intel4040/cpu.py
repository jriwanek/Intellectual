# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections.abc import MutableSequence
from typing import Any, Protocol

from emulator.cpu.cpu import CPUCapabilities, RegisterInfo
from emulator.cpu.intel4004 import Intel4004, Intel4004Bus
from emulator.cpu.intel4040.timing import (
    instruction_clock_periods,
    instruction_timing,
    interrupt_timing,
)


class Intel4040Bus(Intel4004Bus, Protocol):
    def read_program(self, address: int) -> int: ...
    def read_program_memory(self, address: int) -> int: ...
    def write_program_memory(self, address: int, value: int) -> None: ...


class _RegisterView(MutableSequence[int]):
    """Mutable 4040 view of the active 16-register bank."""

    def __init__(self, cpu: "Intel4040") -> None:
        self.cpu = cpu

    def __len__(self) -> int:
        return 16

    def __getitem__(self, index: int | slice) -> int | list[int]:
        if isinstance(index, slice):
            return [int(self[i]) for i in range(*index.indices(16))]  # type: ignore[arg-type]
        index = self._normalize(index)
        if self.cpu._register_bank and index < 8:
            return self.cpu._bank1_low[index]
        return self.cpu.state.registers[index]

    def __setitem__(self, index: int | slice, value: int | Any) -> None:
        if isinstance(index, slice):
            if isinstance(value, int):
                raise TypeError("can only assign an iterable")
            indices = list(range(*index.indices(16)))
            replacement = [int(v) & 0xF for v in list(value)]
            if len(indices) != len(replacement):
                raise ValueError("4040 register view cannot change size")
            for i, v in zip(indices, replacement):
                self[i] = v
            return
        index = self._normalize(index)
        value = int(value) & 0xF
        if self.cpu._register_bank and index < 8:
            self.cpu._bank1_low[index] = value
        else:
            self.cpu.state.registers[index] = value

    def __delitem__(self, index: int | slice) -> None:
        raise TypeError("4040 registers cannot be deleted")

    def insert(self, index: int, value: int) -> None:
        raise TypeError("4040 registers cannot be resized")

    def __iter__(self):
        for i in range(16):
            yield self[i]

    def __repr__(self) -> str:
        return repr(list(self))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _RegisterView):
            return list(self) == list(other)
        if isinstance(other, (list, tuple)):
            return list(self) == list(other)
        return NotImplemented

    @staticmethod
    def _normalize(index: int) -> int:
        if index < 0:
            index += 16
        if not 0 <= index < 16:
            raise IndexError(index)
        return index


class Intel4040(Intel4004):
    """Intel 4040, extending the validated 4004 execution core."""

    name = "Intel 4040"
    capabilities = CPUCapabilities(
        word_size=4,
        address_width=13,
        has_memory_bus=False,
        has_io_ports=True,
        has_interrupts=True,
        cycle_accurate=True,
        supports_call_stack=True,
        supports_step_over=True,
        supports_step_out=True,
    )

    def __init__(self, bus: Intel4040Bus):
        super().__init__(bus)
        # 4040: original 16 registers plus an interrupt-only bank of 8 shadow
        # registers. R8-R15 are common to both banks.
        self._bank1_low = [0] * 8
        self._register_view = _RegisterView(self)
        self._rom_bank = 0
        self._register_bank = 0
        self._command_register = 0
        self._interrupt_enabled = False
        self._interrupt_pending = False
        self._interrupt_active = False
        self._interrupt_saved_src = 0
        self._interrupt_saved_bank = 0
        self._halted = False
        self._stop_input = False
        self._stop_ack = False
        self._pending_rom_bank: int | None = None
        self._rom_bank_delay_cycles = 0
        # The 4040 has an eight-entry PC stack (current PC plus seven saved
        # levels in hardware terminology).
        self.state.stack = [0] * 8
        self.state.stack_depth = 0

    @property
    def register_values(self):
        return self._register_view

    @property
    def rom_bank(self) -> int:
        return self._rom_bank

    @property
    def register_bank(self) -> int:
        return self._register_bank

    @property
    def command_register(self) -> int:
        return self._command_register

    @property
    def halted(self) -> bool:
        return self._halted

    @property
    def stop_input(self) -> bool:
        return self._stop_input

    @property
    def stop_acknowledge(self) -> bool:
        return self._stop_ack

    def set_stop_input(self, active: bool) -> None:
        self._stop_input = bool(active)
        if not self._stop_input:
            self._stop_ack = False

    @property
    def interrupt_enabled(self) -> bool:
        return self._interrupt_enabled

    @property
    def interrupt_pending(self) -> bool:
        return self._interrupt_pending

    def reset(self) -> None:
        super().reset()
        self.state.stack = [0] * 8
        self.state.stack_depth = 0
        self._bank1_low = [0] * 8
        self._rom_bank = 0
        self._register_bank = 0
        self._command_register = 0
        self._interrupt_enabled = False
        self._interrupt_pending = False
        self._interrupt_active = False
        self._interrupt_saved_src = 0
        self._interrupt_saved_bank = 0
        self._halted = False
        self._stop_input = False
        self._stop_ack = False
        self._pending_rom_bank = None
        self._rom_bank_delay_cycles = 0

    def _active_registers(self) -> list[int]:
        return list(self._register_view)

    def _fetch(self) -> int:
        address = (self._rom_bank << 12) | self.pc
        reader = getattr(self.bus, "read_program_memory", None)
        if reader is not None:
            value = reader(address)
        else:
            value = self.bus.read_program(address)
        self.pc = self.pc + 1
        return value & 0xFF

    def step(self) -> int:
        self._timing_events = ()
        if self._stop_input:
            self._stop_ack = True
            self._timing_events = instruction_timing(1, self.pc)
            return 8
        self._stop_ack = False
        if self._halted:
            if (
                self._interrupt_pending
                and self._interrupt_enabled
                and not self._rom_bank_delay_cycles
            ):
                start_pc = self.pc
                self._accept_interrupt()
                self._timing_events = interrupt_timing(start_pc)
                return len(self._timing_events)
            self._timing_events = instruction_timing(1, self.pc)
            return 8
        if self._interrupt_pending and self._interrupt_enabled and not self._rom_bank_delay_cycles:
            start_pc = self.pc
            self._accept_interrupt()
            self._timing_events = interrupt_timing(start_pc)
            return len(self._timing_events)
        start_pc = self.pc
        delay_was_active = self._rom_bank_delay_cycles > 0
        op = self._fetch()
        self._execute(op)
        length = (
            2
            if (
                0x10 <= op <= 0x1F
                or 0x40 <= op <= 0x5F
                or 0x70 <= op <= 0x7F
                or (0x20 <= op <= 0x3F and not (op & 1))
            )
            else 1
        )
        cycles = instruction_clock_periods(length)
        if delay_was_active:
            self._advance_rom_bank_delay(length)
        self._timing_events = instruction_timing(length, start_pc)
        return cycles

    def _advance_rom_bank_delay(self, instruction_cycles: int) -> None:
        if not self._rom_bank_delay_cycles:
            return
        self._rom_bank_delay_cycles = max(0, self._rom_bank_delay_cycles - instruction_cycles)
        if self._rom_bank_delay_cycles == 0 and self._pending_rom_bank is not None:
            self._rom_bank = self._pending_rom_bank
            self._pending_rom_bank = None

    @property
    def timing_events(self):
        return getattr(self, "_timing_events", ())

    def trace_next_instruction(self):
        self.step()
        return self.timing_events

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        while cycles:
            cycles -= self.step()

    def _execute(self, op: int) -> None:
        # 4040-specific single-word instructions occupy 0000 0001 through
        # 0000 1110. 0000 0000 remains NOP; 0000 1111 is unused.
        if 0x01 <= op <= 0x0E:
            self._execute_4040(op)
            return
        if op == 0x0F:
            raise ValueError("unimplemented 4040 opcode 0F")
        super()._execute(op)

    def _execute_4040(self, op: int) -> None:
        if op == 0x01:  # HLT
            if not self._rom_bank_delay_cycles:
                self._halted = True
        elif op == 0x02:  # BBS
            self._branch_back_from_interrupt()
        elif op == 0x03:  # LCR
            self.accumulator = self._command_register
        elif op == 0x04:  # OR4
            self.accumulator |= self._active_registers()[4]
        elif op == 0x05:  # OR5
            self.accumulator |= self._active_registers()[5]
        elif op == 0x06:  # AN6
            self.accumulator &= self._active_registers()[6]
        elif op == 0x07:  # AN7
            self.accumulator &= self._active_registers()[7]
        elif op == 0x08:  # DB0
            self._pending_rom_bank = 0
            self._rom_bank_delay_cycles = 3
            self._command_register &= 0x7
        elif op == 0x09:  # DB1
            self._pending_rom_bank = 1
            self._rom_bank_delay_cycles = 3
            self._command_register |= 0x8
        elif op == 0x0A:  # SB0
            self._register_bank = 0
        elif op == 0x0B:  # SB1
            self._register_bank = 1
        elif op == 0x0C:  # EIN
            self._interrupt_enabled = True
        elif op == 0x0D:  # DIN
            self._interrupt_enabled = False
        elif op == 0x0E:  # RPM
            reader = getattr(self.bus, "read_program_memory_nibble", None)
            if reader is None:
                raise NotImplementedError("RPM requires programmable-memory hardware")
            self.accumulator = reader(self._rom_bank, self.state.src)

    def _push(self, value: int) -> None:
        stack = self.stack
        depth = self.state.stack_depth
        if depth < 8:
            for i in range(depth, 0, -1):
                stack[i] = stack[i - 1]
            self.state.stack_depth = depth + 1
        else:
            for i in range(7, 0, -1):
                stack[i] = stack[i - 1]
        stack[0] = value & 0xFFF

    def _pop(self) -> int:
        if not self.state.stack_depth:
            return 0
        value = self.stack[0]
        for i in range(7):
            self.stack[i] = self.stack[i + 1]
        self.stack[7] = 0
        self.state.stack_depth -= 1
        return value

    def request_interrupt(self) -> None:
        self._interrupt_pending = True

    def _accept_interrupt(self) -> None:
        self._interrupt_saved_src = self.state.src
        self._interrupt_saved_bank = self._register_bank
        self._push(self.pc)
        self._interrupt_active = True
        self._interrupt_pending = False
        self._interrupt_enabled = False
        self._halted = False
        # Interrupt entry is at ROM location 003 in the currently selected
        # ROM bank; the selected ROM bank itself is retained.
        self.pc = 0x003

    def _branch_back_from_interrupt(self) -> None:
        if not self._interrupt_active:
            return
        self.pc = self._pop()
        self.state.src = self._interrupt_saved_src
        self._register_bank = self._interrupt_saved_bank
        self._interrupt_active = False
        self._interrupt_enabled = True

    def save_state(self) -> dict[str, Any]:
        # Do not call Intel4004.save_state(): its register serialization uses
        # the active register view, whereas the 4040 must preserve bank-0's
        # physical 16 registers independently of the selected bank.
        return {
            "pc": self.pc,
            "accumulator": self.accumulator,
            "carry": self.carry,
            "registers": list(self.state.registers),
            "stack": list(self.stack),
            "stack_depth": self.state.stack_depth,
            "dcl": self.state.dcl,
            "src": self.state.src,
            "test": self.state.test,
            "register_bank_1_low": list(self._bank1_low),
            "rom_bank": self._rom_bank,
            "pending_rom_bank": self._pending_rom_bank,
            "rom_bank_delay_cycles": self._rom_bank_delay_cycles,
            "register_bank": self._register_bank,
            "command_register": self._command_register,
            "interrupt_enabled": self._interrupt_enabled,
            "interrupt_pending": self._interrupt_pending,
            "interrupt_active": self._interrupt_active,
            "interrupt_saved_src": self._interrupt_saved_src,
            "interrupt_saved_bank": self._interrupt_saved_bank,
            "halted": self._halted,
            "stop_input": self._stop_input,
            "stop_ack": self._stop_ack,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        # Load the common state manually because the 4004 validator expects a
        # three-entry stack.
        regs = list(state["registers"])
        if len(regs) != 16:
            raise ValueError("invalid 4040 common register state")
        super().load_state({**state, "stack": list(state["stack"])[:3]})
        self.state.stack = [int(v) & 0xFFF for v in state["stack"]]
        if len(self.state.stack) != 8:
            raise ValueError("invalid 4040 stack state")
        self.state.stack_depth = int(state["stack_depth"])
        self._bank1_low = [int(v) & 0xF for v in state["register_bank_1_low"]]
        if len(self._bank1_low) != 8:
            raise ValueError("invalid 4040 bank-1 register state")
        self._rom_bank = int(state["rom_bank"]) & 1
        pending_rom_bank = state.get("pending_rom_bank")
        self._pending_rom_bank = None if pending_rom_bank is None else int(pending_rom_bank) & 1
        self._rom_bank_delay_cycles = max(0, int(state.get("rom_bank_delay_cycles", 0)))
        self._register_bank = int(state["register_bank"]) & 1
        self._command_register = int(state["command_register"]) & 0xF
        self._interrupt_enabled = bool(state["interrupt_enabled"])
        self._interrupt_pending = bool(state["interrupt_pending"])
        self._interrupt_active = bool(state["interrupt_active"])
        self._interrupt_saved_src = int(state["interrupt_saved_src"]) & 0xFF
        self._interrupt_saved_bank = int(state["interrupt_saved_bank"]) & 1
        self._halted = bool(state["halted"])
        self._stop_input = bool(state.get("stop_input", False))
        self._stop_ack = bool(state.get("stop_ack", False))

    def registers(self) -> tuple[RegisterInfo, ...]:
        values = list(self._active_registers())
        return (
            RegisterInfo("PC", 12, self.pc, "control"),
            RegisterInfo("A", 4, self.accumulator, "accumulator"),
            RegisterInfo("CY", 1, self.carry, "flags"),
            RegisterInfo("DCL", 4, self.state.dcl, "control"),
            RegisterInfo("SRC", 8, self.state.src, "control"),
            RegisterInfo("CR", 4, self._command_register, "4040"),
            RegisterInfo("ROMBANK", 1, self._rom_bank, "4040"),
            RegisterInfo("REGBANK", 1, self._register_bank, "4040"),
            RegisterInfo("IE", 1, int(self._interrupt_enabled), "4040"),
            RegisterInfo("HALT", 1, int(self._halted), "4040"),
            *(RegisterInfo(f"R{i:X}", 4, v, "index") for i, v in enumerate(values)),
        )
