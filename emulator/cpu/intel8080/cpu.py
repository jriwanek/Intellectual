# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Protocol, cast

from emulator.bus.io import IOTransaction
from emulator.bus.mcs80_cycle import MCS80TimingTrace
from emulator.bus.mcs80_transaction import MCS80PlanningBus, MCS80ReplayBus, MCS80TransactionPlan
from emulator.bus.memory import MemoryTransaction
from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo
from emulator.cpu.intel8 import sign_zero_parity

from .timing import (
    Intel8080InstructionTiming,
    Intel8080MachineCycle,
    Intel8080State,
    Intel8080TimingEvent,
    instruction_timing,
    iter_timing_events,
    to_mcs80_timing_event,
)


class Intel8080Bus(Protocol):
    ready: bool
    hold: bool

    def read_program(self, address: int) -> int: ...
    def peek_program(self, address: int) -> int: ...
    def write_program(self, address: int, value: int) -> None: ...
    def read_port(self, port: int) -> int: ...
    def peek_port(self, port: int) -> int: ...
    def write_port(self, port: int, value: int) -> None: ...


class _8080PlanningBus(MCS80PlanningBus):
    """Compatibility name for the shared MCS-80 planning bus."""


class _8080ReplayBus(MCS80ReplayBus):
    """Compatibility name for the shared MCS-80 replay bus."""


class Intel8080(CPU):
    """Intel 8080 functional execution core.

    This class intentionally models instruction semantics rather than the
    later cycle-accurate machine-state behavior. Timing is a separate Phase 10
    task, as it is for the earlier CPU implementations.
    """

    name = "Intel 8080"
    capabilities = CPUCapabilities(
        word_size=8,
        address_width=16,
        has_memory_bus=True,
        has_io_ports=True,
        has_interrupts=True,
        cycle_accurate=False,
        supports_call_stack=True,
        supports_step_over=True,
        supports_step_out=True,
    )

    REGISTER_NAMES = ("A", "B", "C", "D", "E", "H", "L")

    def __init__(self, bus: Intel8080Bus):
        self.bus: Any = bus
        self.reset()

    @staticmethod
    def instruction_timing(opcode: int, *, taken: bool | None = None) -> Intel8080InstructionTiming:
        return instruction_timing(opcode, taken=taken)

    def reset(self) -> None:
        self.pc = 0
        self.sp = 0
        self.registers8 = [0] * 7
        self.sign = 0
        self.zero = 0
        self.auxiliary_carry = 0
        self.parity = 0
        self.carry = 0
        self.halted = False
        self.interrupt_enabled = False
        self.interrupt_enable_pending = False
        self.interrupt_pending = False
        self.interrupt_opcode = None
        self.hold_requested = False
        self.hlda = False

    @property
    def accumulator(self) -> int:
        return self.registers8[0]

    @accumulator.setter
    def accumulator(self, value: int) -> None:
        self.registers8[0] = value & 0xFF

    @property
    def a(self) -> int:
        return self.accumulator

    @a.setter
    def a(self, value: int) -> None:
        self.accumulator = value

    @property
    def b(self) -> int:
        return self.registers8[1]

    @b.setter
    def b(self, value: int) -> None:
        self.registers8[1] = value & 0xFF

    @property
    def c(self) -> int:
        return self.registers8[2]

    @c.setter
    def c(self, value: int) -> None:
        self.registers8[2] = value & 0xFF

    @property
    def d(self) -> int:
        return self.registers8[3]

    @d.setter
    def d(self, value: int) -> None:
        self.registers8[3] = value & 0xFF

    @property
    def e(self) -> int:
        return self.registers8[4]

    @e.setter
    def e(self, value: int) -> None:
        self.registers8[4] = value & 0xFF

    @property
    def h(self) -> int:
        return self.registers8[5]

    @h.setter
    def h(self, value: int) -> None:
        self.registers8[5] = value & 0xFF

    # `l` is the public name of register L (E743 would flag it as ambiguous).
    @property
    def l(self) -> int:  # noqa: E743
        return self.registers8[6]

    @l.setter
    def l(self, value: int) -> None:  # noqa: E743
        self.registers8[6] = value & 0xFF

    @property
    def registers_values(self) -> list[int]:
        return self.registers8

    def registers(self) -> tuple[RegisterInfo, ...]:
        return (
            RegisterInfo("PC", 16, self.pc, "control"),
            RegisterInfo("SP", 16, self.sp, "control"),
            *(
                RegisterInfo(name, 8, self.registers8[i], "general")
                for i, name in enumerate(self.REGISTER_NAMES)
            ),
            RegisterInfo("S", 1, self.sign, "flags"),
            RegisterInfo("Z", 1, self.zero, "flags"),
            RegisterInfo("AC", 1, self.auxiliary_carry, "flags"),
            RegisterInfo("P", 1, self.parity, "flags"),
            RegisterInfo("CY", 1, self.carry, "flags"),
        )

    def save_state(self) -> dict[str, Any]:
        return {
            "pc": self.pc,
            "sp": self.sp,
            "registers": list(self.registers8),
            "sign": self.sign,
            "zero": self.zero,
            "auxiliary_carry": self.auxiliary_carry,
            "parity": self.parity,
            "carry": self.carry,
            "halted": self.halted,
            "interrupt_enabled": self.interrupt_enabled,
            "interrupt_enable_pending": self.interrupt_enable_pending,
            "interrupt_pending": self.interrupt_pending,
            "interrupt_opcode": self.interrupt_opcode,
            "hold_requested": self.hold_requested,
            "hlda": self.hlda,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        registers = list(state["registers"])
        if len(registers) != 7:
            raise ValueError("invalid 8080 register state")
        self.pc = int(state["pc"]) & 0xFFFF
        self.sp = int(state["sp"]) & 0xFFFF
        self.registers8 = [int(v) & 0xFF for v in registers]
        self.sign = int(state["sign"]) & 1
        self.zero = int(state["zero"]) & 1
        self.auxiliary_carry = int(state["auxiliary_carry"]) & 1
        self.parity = int(state["parity"]) & 1
        self.carry = int(state["carry"]) & 1
        self.halted = bool(state["halted"])
        self.interrupt_enabled = bool(state["interrupt_enabled"])
        self.interrupt_enable_pending = bool(state.get("interrupt_enable_pending", False))
        self.interrupt_pending = bool(state.get("interrupt_pending", False))
        opcode = state.get("interrupt_opcode")
        self.interrupt_opcode = None if opcode is None else int(opcode) & 0xFF
        self.hold_requested = bool(state.get("hold_requested", False))
        self.hlda = bool(state.get("hlda", False))

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for _ in range(cycles):
            self.step()

    def step(self) -> int:
        """Execute one instruction and return one functional instruction unit."""
        if self._reset_requested():
            return cast(Any, _Intel8080ResetSession(self))
        if self.hlda:
            return 1
        if self.interrupt_pending and self.interrupt_enabled:
            opcode = self.interrupt_opcode
            self.interrupt_pending = False
            self.interrupt_opcode = None
            self.interrupt_enabled = False
            self.halted = False
            self._execute(opcode if opcode is not None else 0xFF)
            return 1

        if self.halted:
            return 1

        enable_after_instruction = self.interrupt_enable_pending
        self.interrupt_enable_pending = False
        opcode = self._fetch8()
        result = self._execute(opcode)
        if enable_after_instruction and opcode != 0xF3:
            self.interrupt_enabled = True
        return result

    def request_hold(self) -> None:
        """Assert the external 8080 HOLD request input."""
        self.hold_requested = True

    def release_hold(self) -> None:
        """Release HOLD and clear HLDA."""
        self.hold_requested = False
        self.hlda = False

    def assert_reset(self) -> None:
        """Assert the external 8080 RESET input."""
        if hasattr(self.bus, "reset"):
            self.bus.reset = True
        else:
            self._external_reset()

    def release_reset(self) -> None:
        """Release the external 8080 RESET input."""
        if hasattr(self.bus, "reset"):
            self.bus.reset = False

    def _external_reset(self) -> None:
        """Apply hardware RESET without clearing working registers/flags."""
        self.pc = 0
        self.halted = False
        self.interrupt_enabled = False
        self.interrupt_enable_pending = False
        self.interrupt_pending = False
        self.interrupt_opcode = None
        self.hlda = False

    def _reset_requested(self) -> bool:
        return bool(getattr(self.bus, "reset", False))

    def begin_timed_instruction(self):
        """Begin a stateful instruction session with real T3 bus transactions.

        The instruction is first planned against non-observing bus reads. No
        architectural state is committed during planning. The returned session
        advances one 8080 T-state at a time; each planned bus transaction is
        performed on the real bus at its machine-cycle T3, and architectural
        state is committed only after the final T-state.
        """
        if self._reset_requested():
            return _Intel8080ResetSession(self)
        if self.hlda:
            raise RuntimeError("stateful timed execution is suspended in HOLD; release HOLD first")
        if self.interrupt_pending and self.interrupt_enabled:
            opcode = self.interrupt_opcode if self.interrupt_opcode is not None else 0xFF
            if opcode not in (0xCD,) and (opcode & 0xC7) != 0xC7 and (opcode & 0xC7) != 0xC4:
                raise RuntimeError(
                    "stateful timed interrupt execution supports supplied RST/CALL opcodes"
                )
            return _Intel8080NativeTimedInstruction(self, opcode, interrupt=True)
        if self.halted:
            raise RuntimeError("stateful timed execution requires an interrupt to leave HALT")
        opcode = self.bus.peek_program(self.pc)
        if (
            opcode in (0x00, 0x76)
            or (0x40 <= opcode <= 0x7F and opcode != 0x76)
            or (opcode & 0xC7) == 0x06
            or (opcode & 0xC7) in (0x04, 0x05)
            or 0x80 <= opcode <= 0xBF
            or opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE)
            or opcode in (0x02, 0x0A, 0x12, 0x1A)
            or opcode in (0x22, 0x2A, 0x32, 0x3A)
            or opcode in (0x01, 0x11, 0x21, 0x31)
            or opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B)
            or opcode in (0x09, 0x19, 0x29, 0x39, 0xE9, 0xEB, 0xF9)
            or opcode in (0xC1, 0xC5, 0xD1, 0xD5, 0xE1, 0xE3, 0xE5, 0xF1, 0xF5)
            or opcode == 0xC3
            or (opcode & 0xC7) in (0xC2, 0xC4, 0xC0)
            or opcode in (0xCD, 0xC9, 0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF)
            or opcode in (0xDB, 0xD3, 0xF3, 0xFB)
            or opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F)
            or opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38)
            or opcode in (0xCB, 0xD9, 0xDD, 0xED, 0xFD)
        ):
            return _Intel8080NativeTimedInstruction(self, opcode)
        planner = _8080PlanningBus(self.bus)
        state = self.save_state()
        planning_bus = self.bus
        self.bus = planner
        try:
            self.step()
        finally:
            self.bus = planning_bus
            self.load_state(state)
        if not planner.transactions:
            opcode = planning_bus.peek_program(self.pc)
            timing = instruction_timing(opcode)
        else:
            opcode = planner.transactions[0].value
            timing = instruction_timing(opcode)
        return _Intel8080TimedInstruction(self, timing, planner.transactions, state)

    def timed_step(
        self, *, trace: MCS80TimingTrace | None = None
    ) -> tuple[int, list[Intel8080TimingEvent]]:
        """Execute one functional instruction and annotate its bus activity.

        This is an integration bridge between the atomic execution core and
        the T-state event model. The instruction still executes atomically;
        however, memory/I/O transactions produced by the real bus are
        attached to the corresponding machine-cycle T3 events. A later step
        can replace this bridge with true per-T-state architectural execution
        without changing the event vocabulary.
        """
        transactions = []
        subscribe = getattr(self.bus, "subscribe_transactions", None)
        unsubscribe = getattr(self.bus, "unsubscribe_transactions", None)
        if subscribe is not None:
            subscribe(transactions.append)
        try:
            before_pc = self.pc
            result = self.step()
        finally:
            if unsubscribe is not None:
                unsubscribe(transactions.append)

        if not transactions:
            events = list(
                iter_timing_events(
                    instruction_timing(0x76 if self.halted else 0x00), address=before_pc
                )
            )
            if trace is not None:
                trace.extend(to_mcs80_timing_event(event) for event in events)
            return result, events

        memory_transactions = [tx for tx in transactions if isinstance(tx, MemoryTransaction)]
        opcode = memory_transactions[0].value if memory_transactions else 0x00
        timing = instruction_timing(opcode)
        if timing.conditional:
            taken = len(transactions) > len(timing.machine_cycles)
            timing = instruction_timing(opcode, taken=taken)

        events = list(iter_timing_events(timing, address=before_pc))
        cycle_events = {}
        for event_index, event in enumerate(events):
            if event.state == Intel8080State.T3:
                cycle_events.setdefault(event.cycle, []).append(event_index)

        cycle_positions = {cycle: 0 for cycle in cycle_events}
        for transaction in transactions:
            if isinstance(transaction, IOTransaction):
                cycle = (
                    Intel8080MachineCycle.INPUT
                    if transaction.operation == "read"
                    else Intel8080MachineCycle.OUTPUT
                )
                value = transaction.value
                address = transaction.port
            else:
                if transaction is memory_transactions[0]:
                    cycle = Intel8080MachineCycle.FETCH
                else:
                    cycle = self._timing_memory_cycle(timing, transaction, cycle_positions)
                value = transaction.value
                address = transaction.address
            indexes = cycle_events.get(cycle, [])
            position = cycle_positions.get(cycle, 0)
            if position < len(indexes):
                index = indexes[position]
                event = events[index]
                events[index] = Intel8080TimingEvent(
                    event.cycle,
                    event.state,
                    address,
                    value,
                    event.status,
                    event.sync,
                    event.dbin,
                    event.write,
                    event.wait,
                    event.ready,
                    transaction.operation,
                )
                cycle_positions[cycle] = position + 1
        if trace is not None:
            trace.extend(to_mcs80_timing_event(event) for event in events)
        return result, events

    @staticmethod
    def _timing_memory_cycle(
        timing: Intel8080InstructionTiming, transaction, positions
    ) -> Intel8080MachineCycle:
        candidates = [
            cycle
            for cycle in timing.machine_cycles
            if cycle
            in {
                Intel8080MachineCycle.MEMORY_READ,
                Intel8080MachineCycle.MEMORY_WRITE,
                Intel8080MachineCycle.STACK_READ,
                Intel8080MachineCycle.STACK_WRITE,
            }
        ]
        for cycle in candidates:
            if positions.get(cycle, 0) == 0:
                if transaction.operation == "read" and cycle in {
                    Intel8080MachineCycle.MEMORY_READ,
                    Intel8080MachineCycle.STACK_READ,
                }:
                    return cycle
                if transaction.operation == "write" and cycle in {
                    Intel8080MachineCycle.MEMORY_WRITE,
                    Intel8080MachineCycle.STACK_WRITE,
                }:
                    return cycle
        return candidates[-1] if candidates else Intel8080MachineCycle.MEMORY_READ

    def request_interrupt(self, opcode: int = 0xFF) -> None:
        self.interrupt_pending = True
        self.interrupt_opcode = opcode & 0xFF

    def clear_interrupt(self) -> None:
        self.interrupt_pending = False
        self.interrupt_opcode = None

    def _fetch8(self) -> int:
        value = self.bus.read_program(self.pc) & 0xFF
        self.pc = (self.pc + 1) & 0xFFFF
        return value

    def _fetch16(self) -> int:
        lo = self._fetch8()
        hi = self._fetch8()
        return lo | (hi << 8)

    @staticmethod
    def _register_index(code: int) -> int | None:
        # 8080 register encoding: B,C,D,E,H,L,M,A.
        return (1, 2, 3, 4, 5, 6, None, 0)[code & 7]

    def _read_r(self, code: int) -> int:
        index = self._register_index(code)
        if index is None:
            return self.bus.read_program(self._hl()) & 0xFF
        return self.registers8[index] & 0xFF

    def _write_r(self, code: int, value: int) -> None:
        value &= 0xFF
        index = self._register_index(code)
        if index is None:
            self.bus.write_program(self._hl(), value)
        else:
            self.registers8[index] = value

    def _hl(self) -> int:
        return ((self.registers8[5] << 8) | self.registers8[6]) & 0xFFFF

    def _set_hl(self, value: int) -> None:
        value &= 0xFFFF
        self.registers8[5] = (value >> 8) & 0xFF
        self.registers8[6] = value & 0xFF

    def _pair(self, code: int) -> int:
        if code == 0:
            return (self.registers8[1] << 8) | self.registers8[2]
        if code == 1:
            return (self.registers8[3] << 8) | self.registers8[4]
        if code == 2:
            return self._hl()
        return self.sp

    def _set_pair(self, code: int, value: int) -> None:
        value &= 0xFFFF
        if code == 0:
            self.registers8[1], self.registers8[2] = (value >> 8) & 0xFF, value & 0xFF
        elif code == 1:
            self.registers8[3], self.registers8[4] = (value >> 8) & 0xFF, value & 0xFF
        elif code == 2:
            self._set_hl(value)
        else:
            self.sp = value

    def _set_szp(self, value: int) -> None:
        self.sign, self.zero, self.parity = sign_zero_parity(value)

    def _add(self, value: int, carry: int = 0) -> None:
        a = self.accumulator
        value &= 0xFF
        total = a + value + (carry & 1)
        self.auxiliary_carry = int(((a & 0x0F) + (value & 0x0F) + (carry & 1)) > 0x0F)
        self.carry = int(total > 0xFF)
        self.accumulator = total
        self._set_szp(self.accumulator)

    def _sub(self, value: int, borrow: int = 0, *, store: bool = True) -> int:
        a = self.accumulator
        value &= 0xFF
        total = a - value - (borrow & 1)
        result = total & 0xFF
        # The 8080 subtracts by adding the complement, so AC is the carry out of bit 3:
        # set when there is no borrow out of the low nibble.
        self.auxiliary_carry = int((a & 0x0F) >= ((value & 0x0F) + (borrow & 1)))
        self.carry = int(total < 0)
        if store:
            self.accumulator = result
            self._set_szp(result)
        return result

    def _and_auxiliary_carry(self, accumulator: int, value: int) -> int:
        """Return the auxiliary carry set by ANA/ANI.

        The 8080 sets AC to the logical OR of bit 3 of the two operands; the 8085
        overrides this because it always sets AC for AND.
        """
        return int(((accumulator | value) & 0x08) != 0)

    def _logic(self, result: int, auxiliary_carry: int = 0) -> None:
        self.accumulator = result
        self.auxiliary_carry = auxiliary_carry & 1
        self.carry = 0
        self._set_szp(self.accumulator)

    def _execute(self, opcode: int) -> int:
        # NOP and HLT.
        if opcode == 0x00:
            return 1
        if opcode == 0x76:
            self.halted = True
            return 1

        # MOV r,r / MOV r,M / MOV M,r.
        if 0x40 <= opcode <= 0x7F:
            dst = (opcode >> 3) & 7
            src = opcode & 7
            if dst != 6 or src != 6:
                self._write_r(dst, self._read_r(src))
            return 1

        # MVI r,data.
        if (opcode & 0xC7) == 0x06:
            self._write_r((opcode >> 3) & 7, self._fetch8())
            return 1

        # LXI rp,data16.
        if (opcode & 0xCF) == 0x01:
            self._set_pair((opcode >> 4) & 3, self._fetch16())
            return 1

        # INX/DCX rp.
        if (opcode & 0xCF) in (0x03, 0x0B):
            code = (opcode >> 4) & 3
            delta = 1 if (opcode & 0x08) == 0 else -1
            self._set_pair(code, self._pair(code) + delta)
            return 1

        # INR/DCR r.
        if (opcode & 0xC7) in (0x04, 0x05):
            index = (opcode >> 3) & 7
            old = self._read_r(index)
            delta = 1 if (opcode & 1) == 0 else -1
            result = (old + delta) & 0xFF
            # INR: AC is the carry out of bit 3. DCR adds 0xFF, so AC is set when
            # there is no borrow out of bit 3 (the low nibble was nonzero).
            self.auxiliary_carry = (
                int((old & 0x0F) == 0x0F) if delta == 1 else int((old & 0x0F) != 0)
            )
            self._write_r(index, result)
            self._set_szp(result)
            return 1

        # ALU register/memory groups.
        if 0x80 <= opcode <= 0xBF:
            operation = (opcode >> 3) & 7
            value = self._read_r(opcode & 7)
            if operation == 0:
                self._add(value)
            elif operation == 1:
                self._add(value, self.carry)
            elif operation == 2:
                self._sub(value)
            elif operation == 3:
                self._sub(value, self.carry)
            elif operation == 4:
                self._logic(
                    self.accumulator & value,
                    self._and_auxiliary_carry(self.accumulator, value),
                )
            elif operation == 5:
                self._logic(self.accumulator ^ value)
            elif operation == 6:
                self._logic(self.accumulator | value)
            else:
                self._sub(value, store=False)
                self.accumulator = self.accumulator
                self._set_szp((self.accumulator - value) & 0xFF)
            return 1

        # Immediate ALU operations.
        if opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
            value = self._fetch8()
            operation = (opcode >> 3) & 7
            if operation == 0:
                self._add(value)
            elif operation == 1:
                self._add(value, self.carry)
            elif operation == 2:
                self._sub(value)
            elif operation == 3:
                self._sub(value, self.carry)
            elif operation == 4:
                self._logic(
                    self.accumulator & value,
                    self._and_auxiliary_carry(self.accumulator, value),
                )
            elif operation == 5:
                self._logic(self.accumulator ^ value)
            elif operation == 6:
                self._logic(self.accumulator | value)
            else:
                result = self._sub(value, store=False)
                self._set_szp(result)
            return 1

        # Rotates.
        if opcode == 0x07:
            a = self.accumulator
            self.carry = (a >> 7) & 1
            self.accumulator = (a << 1) | self.carry
            return 1
        if opcode == 0x0F:
            a = self.accumulator
            self.carry = a & 1
            self.accumulator = (a >> 1) | (self.carry << 7)
            return 1
        if opcode == 0x17:
            a = self.accumulator
            old_carry = self.carry
            self.carry = (a >> 7) & 1
            self.accumulator = (a << 1) | old_carry
            return 1
        if opcode == 0x1F:
            a = self.accumulator
            old_carry = self.carry
            self.carry = a & 1
            self.accumulator = (a >> 1) | (old_carry << 7)
            return 1

        # Register-pair indirect accumulator transfers.
        if opcode in (0x02, 0x0A, 0x12, 0x1A):
            address = self._pair(0 if opcode in (0x02, 0x0A) else 1)
            if opcode in (0x02, 0x12):
                self.bus.write_program(address, self.accumulator)
            else:
                self.accumulator = self.bus.read_program(address)
            return 1

        # Undocumented 8080 opcodes: seven are NOPs; five alias control flow.
        if opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
            return 1
        if opcode == 0xCB:  # JMP a16
            self.pc = self._fetch16()
            return 1
        if opcode == 0xD9:  # RET
            self.pc = self._pop_word()
            return 1
        if opcode in (0xDD, 0xED, 0xFD):  # CALL a16
            address = self._fetch16()
            self._call(address)
            return 1

        # Direct memory transfers.
        if opcode in (0x3A, 0x32, 0x2A, 0x22):
            address = self._fetch16()
            if opcode == 0x3A:
                self.accumulator = self.bus.read_program(address)
            elif opcode == 0x32:
                self.bus.write_program(address, self.accumulator)
            elif opcode == 0x2A:
                self.registers8[6] = self.bus.read_program(address)
                self.registers8[5] = self.bus.read_program((address + 1) & 0xFFFF)
            else:
                self.bus.write_program(address, self.registers8[6])
                self.bus.write_program((address + 1) & 0xFFFF, self.registers8[5])
            return 1

        # 16-bit arithmetic.
        if opcode == 0x09:
            self._dad(0)
            return 1
        if opcode == 0x19:
            self._dad(1)
            return 1
        if opcode == 0x29:
            self._dad(2)
            return 1
        if opcode == 0x39:
            self._dad(3)
            return 1

        # Miscellaneous accumulator/flag operations.
        if opcode == 0x27:
            self._daa()
            return 1
        if opcode == 0x2F:
            self.accumulator ^= 0xFF
            return 1
        if opcode == 0x37:
            self.carry = 1
            return 1
        if opcode == 0x3F:
            self.carry ^= 1
            return 1

        # I/O and interrupt-enable controls.
        if opcode == 0xDB:
            self.accumulator = self.bus.read_port(self._fetch8())
            return 1
        if opcode == 0xD3:
            self.bus.write_port(self._fetch8(), self.accumulator)
            return 1
        if opcode == 0xF3:
            self.interrupt_enabled = False
            self.interrupt_enable_pending = False
            return 1
        if opcode == 0xFB:
            self.interrupt_enable_pending = True
            return 1

        # Remaining control/stack instructions are implemented here as
        # functional semantics; cycle-accurate behavior is deferred to Phase 10.
        if opcode == 0xE9:
            self.pc = self._hl()
            return 1
        if opcode == 0xF9:
            self.sp = self._hl()
            return 1
        if opcode == 0xE3:
            lo = self.bus.read_program(self.sp)
            hi = self.bus.read_program((self.sp + 1) & 0xFFFF)
            self.bus.write_program(self.sp, self.registers8[6])
            self.bus.write_program((self.sp + 1) & 0xFFFF, self.registers8[5])
            self.registers8[6], self.registers8[5] = lo, hi
            return 1
        if opcode == 0xEB:
            self.registers8[3], self.registers8[4], self.registers8[5], self.registers8[6] = (
                self.registers8[5],
                self.registers8[6],
                self.registers8[3],
                self.registers8[4],
            )
            return 1

        if opcode in (0xC5, 0xD5, 0xE5):
            self._push((opcode >> 4) & 3)
            return 1
        if opcode in (0xC1, 0xD1, 0xE1):
            self._pop((opcode >> 4) & 3)
            return 1
        if opcode == 0xF1:
            self._pop_psw()
            return 1
        if opcode == 0xF5:
            self._push_psw()
            return 1

        # Unconditional and conditional control flow.
        if opcode == 0xC3:
            self.pc = self._fetch16()
            return 1
        if (opcode & 0xC7) == 0xC2:
            condition = (opcode >> 3) & 7
            address = self._fetch16()
            if self._condition(condition):
                self.pc = address
            return 1
        if opcode == 0xCD:
            address = self._fetch16()
            self._call(address)
            return 1
        if (opcode & 0xC7) == 0xC4:
            condition = (opcode >> 3) & 7
            address = self._fetch16()
            if self._condition(condition):
                self._call(address)
            return 1
        if opcode == 0xC9:
            self.pc = self._pop_word()
            return 1
        if (opcode & 0xC7) == 0xC0:
            condition = (opcode >> 3) & 7
            if self._condition(condition):
                self.pc = self._pop_word()
            return 1
        if (
            opcode == 0xE7
            or opcode == 0xEF
            or opcode == 0xF7
            or opcode == 0xFF
            or opcode == 0xCF
            or opcode == 0xD7
            or opcode == 0xDF
        ):
            self._call(opcode & 0x38)
            return 1
        if opcode == 0xC7:
            self._call(0)
            return 1

        raise ValueError(f"unsupported 8080 opcode: {opcode:02X} at {(self.pc - 1) & 0xFFFF:04X}")

    def _dad(self, code: int) -> None:
        hl = self._hl()
        total = hl + self._pair(code)
        self.carry = int(total > 0xFFFF)
        self._set_hl(total)

    def _daa(self) -> None:
        old = self.accumulator
        correction = 0
        carry = self.carry
        if (old & 0x0F) > 9 or self.auxiliary_carry:
            correction |= 0x06
        # The high-digit correction depends on the original value and CY only: a low nibble
        # above 9 is corrected by the +6 above and must not also trigger +0x60.
        if old > 0x99 or self.carry:
            correction |= 0x60
            carry = 1
        total = old + correction
        self.auxiliary_carry = int(((old & 0x0F) + (correction & 0x0F)) > 0x0F)
        self.carry = carry
        self.accumulator = total
        self._set_szp(self.accumulator)

    def _push(self, code: int) -> None:
        value = self._pair(code)
        self.sp = (self.sp - 2) & 0xFFFF
        self.bus.write_program(self.sp, value & 0xFF)
        self.bus.write_program((self.sp + 1) & 0xFFFF, value >> 8)

    def _pop(self, code: int) -> None:
        value = self._pop_word()
        self._set_pair(code, value)

    def _push_psw(self) -> None:
        flags = (
            0x02
            | (self.sign << 7)
            | (self.zero << 6)
            | (self.auxiliary_carry << 4)
            | (self.parity << 2)
            | self.carry
        )
        self.sp = (self.sp - 2) & 0xFFFF
        self.bus.write_program(self.sp, flags)
        self.bus.write_program((self.sp + 1) & 0xFFFF, self.accumulator)

    def _pop_psw(self) -> None:
        flags = self.bus.read_program(self.sp)
        self.accumulator = self.bus.read_program((self.sp + 1) & 0xFFFF)
        self.sp = (self.sp + 2) & 0xFFFF
        self.sign = (flags >> 7) & 1
        self.zero = (flags >> 6) & 1
        self.auxiliary_carry = (flags >> 4) & 1
        self.parity = (flags >> 2) & 1
        self.carry = flags & 1

    def _pop_word(self) -> int:
        lo = self.bus.read_program(self.sp)
        hi = self.bus.read_program((self.sp + 1) & 0xFFFF)
        self.sp = (self.sp + 2) & 0xFFFF
        return lo | (hi << 8)

    def _call(self, address: int) -> None:
        old_pc = self.pc
        self.sp = (self.sp - 2) & 0xFFFF
        self.bus.write_program(self.sp, old_pc & 0xFF)
        self.bus.write_program((self.sp + 1) & 0xFFFF, old_pc >> 8)
        self.pc = address & 0xFFFF

    def _condition(self, code: int) -> bool:
        return (
            not self.zero
            if code == 0
            else self.zero == 1
            if code == 1
            else not self.carry
            if code == 2
            else self.carry == 1
            if code == 3
            else not self.parity
            if code == 4
            else self.parity == 1
            if code == 5
            else not self.sign
            if code == 6
            else self.sign == 1
        )


class _Intel8080ResetSession:
    """Model the externally asserted 8080 RESET input as a three-state session."""

    def __init__(self, cpu: Intel8080):
        self.cpu = cpu
        self.index = 0
        self.complete = False
        self.result = None
        self._events = [
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T1, status=0x00, operation="reset"
            ),
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T2, status=0x00, operation="reset"
            ),
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T3, status=0x00, operation="reset"
            ),
        ]
        self.cpu._external_reset()

    def step(self, *, ready: bool | None = None) -> Intel8080TimingEvent:
        if self.complete:
            raise RuntimeError("timed reset already complete")
        event = self._events[self.index]
        self.index += 1
        if self.index == len(self._events):
            self.complete = True
            self.result = 1
        return event


class _Intel8080NativeTimedInstruction:
    """True per-T-state executor for the native 8080 instruction slice.

    The native path covers instructions whose bus activity and architectural
    commit points are now explicit: NOP, MOV, MVI, INR/DCR, register/memory
    ALU operations, immediate ALU operations, register-pair/direct-memory
    operations, stack/control-flow operations, I/O, and DI/EI. Instructions
    outside this slice continue to use the compatibility timing session.
    """

    _REG_NAMES = ("b", "c", "d", "e", "h", "l", None, "a")

    def __init__(self, cpu: Intel8080, opcode: int, interrupt: bool = False):
        self.cpu = cpu
        self.opcode = opcode & 0xFF
        self.interrupt = bool(interrupt)
        self.interrupted_pc = cpu.pc & 0xFFFF
        if self.interrupt:
            cpu.interrupt_pending = False
            cpu.interrupt_opcode = None
            cpu.interrupt_enabled = False
            cpu.halted = False
        self.timing = instruction_timing(self.opcode)
        self.index = 0
        self.complete = False
        self.result = None
        self._opcode_fetched = False
        self._operand_fetched = False
        self._pending_value = None
        self._effective_address = None
        self._address_low = None
        self._address_high = None
        self._direct_data_cycle = 0
        self._pc_override = None
        self._stack_low = None
        self._stack_high = None
        self._stack_old_low = self.cpu.l & 0xFF
        self._stack_old_high = self.cpu.h & 0xFF
        self._taken = self._control_condition()
        self._enable_after_instruction = self.cpu.interrupt_enable_pending
        if self._enable_after_instruction:
            self.cpu.interrupt_enable_pending = False
        self._events = self._build_events()
        self._hold_pending = False

    def _fetch_events(self, cycle, address, status):
        read_cycle = cycle in (
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.INPUT,
            Intel8080MachineCycle.INTERRUPT,
        )
        write_cycle = cycle in (
            Intel8080MachineCycle.MEMORY_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.OUTPUT,
        )
        return [
            Intel8080TimingEvent(cycle, Intel8080State.T1, address, status=status, sync=True),
            Intel8080TimingEvent(cycle, Intel8080State.T2, address, status=status),
            Intel8080TimingEvent(
                cycle, Intel8080State.T3, address, status=status, dbin=read_cycle, write=write_cycle
            ),
        ]

    def _control_condition(self):
        if (self.opcode & 0xC7) in (0xC2, 0xC4, 0xC0):
            return self.cpu._condition((self.opcode >> 3) & 7)
        return True

    def _append_operand_cycle(self, events, address, final=False):
        events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
        if final:
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.MEMORY_READ, Intel8080State.T4, address, status=0x82
                )
            )

    def _build_events(self):
        events = []
        pc = self.cpu.pc & 0xFFFF
        cycle = Intel8080MachineCycle.INTERRUPT if self.interrupt else Intel8080MachineCycle.FETCH
        status = 0x23 if self.interrupt else 0xA2
        events.extend(
            (
                Intel8080TimingEvent(cycle, Intel8080State.T1, pc, status=status, sync=True),
                Intel8080TimingEvent(cycle, Intel8080State.T2, pc, status=status),
                Intel8080TimingEvent(cycle, Intel8080State.T3, pc, status=status, dbin=True),
            )
        )

        if self.interrupt:
            events.append(Intel8080TimingEvent(cycle, Intel8080State.T4, pc, status=status))
            if self.opcode in (0xCD, 0xDD, 0xED, 0xFD) or (self.opcode & 0xC7) == 0xC4:
                low = pc
                high = (pc + 1) & 0xFFFF
                self._interrupt_operand_base = pc
                self._interrupt_operand_addresses = (low, high)
                self._append_operand_cycle(events, low)
                self._append_operand_cycle(events, high)
                sp = self.cpu.sp & 0xFFFF
                events.extend(
                    self._stack_cycle(
                        Intel8080MachineCycle.STACK_WRITE, (sp - 1) & 0xFFFF, pc >> 8, 3
                    )
                )
                events.extend(
                    self._stack_cycle(
                        Intel8080MachineCycle.STACK_WRITE, (sp - 2) & 0xFFFF, pc & 0xFF, 4
                    )
                )
                return events
            sp = self.cpu.sp & 0xFFFF
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_WRITE, (sp - 1) & 0xFFFF, pc >> 8, 3)
            )
            events.extend(
                self._stack_cycle(
                    Intel8080MachineCycle.STACK_WRITE, (sp - 2) & 0xFFFF, pc & 0xFF, 4
                )
            )
            return events

        if self.opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            return events

        if self.opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F):
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            return events

        if self.opcode == 0x76:
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            events.extend(
                (
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.HALT, Intel8080State.T1, pc, status=0x8A, sync=True
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.HALT, Intel8080State.T2, pc, status=0x8A
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.HALT, Intel8080State.T3, pc, status=0x8A
                    ),
                )
            )
            return events

        if self.opcode == 0x00:
            events.extend(
                (
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                    ),
                )
            )
            return events

        if 0x40 <= self.opcode <= 0x7F:
            dst, src = (self.opcode >> 3) & 7, self.opcode & 7
            if dst == 6 or src == 6:
                address = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
                cycle = (
                    Intel8080MachineCycle.MEMORY_WRITE
                    if dst == 6
                    else Intel8080MachineCycle.MEMORY_READ
                )
                events.extend(
                    self._fetch_events(
                        cycle,
                        address,
                        0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82,
                    )
                )
                events[-1] = Intel8080TimingEvent(
                    cycle,
                    Intel8080State.T3,
                    address,
                    status=0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82,
                    dbin=cycle == Intel8080MachineCycle.MEMORY_READ,
                    write=cycle == Intel8080MachineCycle.MEMORY_WRITE,
                )
                events.append(
                    Intel8080TimingEvent(
                        cycle,
                        Intel8080State.T4,
                        address,
                        status=0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82,
                    )
                )
            else:
                events.extend(
                    (
                        Intel8080TimingEvent(
                            Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                        ),
                        Intel8080TimingEvent(
                            Intel8080MachineCycle.FETCH, Intel8080State.T5, pc, status=0xA2
                        ),
                    )
                )
            return events

        if (self.opcode & 0xC7) in (0x04, 0x05):
            register = (self.opcode >> 3) & 7
            if register == 6:
                address = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
                events.append(
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.MEMORY_READ, Intel8080State.T4, address, status=0x82
                    )
                )
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_WRITE, address, 0x02))
                events[-1] = Intel8080TimingEvent(
                    Intel8080MachineCycle.MEMORY_WRITE,
                    Intel8080State.T3,
                    address,
                    status=0x02,
                    write=True,
                )
            else:
                events.extend(
                    (
                        Intel8080TimingEvent(
                            Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                        ),
                        Intel8080TimingEvent(
                            Intel8080MachineCycle.FETCH, Intel8080State.T5, pc, status=0xA2
                        ),
                    )
                )
            return events

        if (self.opcode & 0xC7) == 0x06:
            address = (pc + 1) & 0xFFFF
            events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.MEMORY_READ, Intel8080State.T4, address, status=0x82
                )
            )
            if ((self.opcode >> 3) & 7) == 6:
                target = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_WRITE, target, 0x02))
                events[-1] = Intel8080TimingEvent(
                    Intel8080MachineCycle.MEMORY_WRITE,
                    Intel8080State.T3,
                    target,
                    status=0x02,
                    write=True,
                )
            return events

        if 0x80 <= self.opcode <= 0xBF:
            src = self.opcode & 7
            if src == 6:
                address = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
                events.append(
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.MEMORY_READ, Intel8080State.T4, address, status=0x82
                    )
                )
            else:
                events.extend(
                    (
                        Intel8080TimingEvent(
                            Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                        ),
                    )
                )
            return events

        if self.opcode in (0x09, 0x19, 0x29, 0x39):
            events.extend(
                (
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T1, pc, status=0x00
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T2, pc, status=0x00
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T3, pc, status=0x00
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T4, pc, status=0x00
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T5, pc, status=0x00
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.INTERNAL, Intel8080State.T1, pc, status=0x00
                    ),
                )
            )
            return events

        if self.opcode in (0xE9, 0xF9):
            events.extend(
                (
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T5, pc, status=0xA2
                    ),
                )
            )
            return events

        if self.opcode == 0xEB:
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            return events

        if self.opcode in (0x02, 0x0A, 0x12, 0x1A):
            pair = (self.opcode >> 4) & 3
            address = self._pair_value(pair)
            cycle = (
                Intel8080MachineCycle.MEMORY_WRITE
                if self.opcode & 0x08 == 0
                else Intel8080MachineCycle.MEMORY_READ
            )
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            events.extend(
                self._fetch_events(
                    cycle, address, 0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82
                )
            )
            return events

        if self.opcode in (0x01, 0x11, 0x21, 0x31):
            low = (pc + 1) & 0xFFFF
            high = (pc + 2) & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            for address in (low, high):
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
            return events

        if self.opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B):
            events.extend(
                (
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                    ),
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T5, pc, status=0xA2
                    ),
                )
            )
            return events

        if self.opcode in (0x22, 0x2A, 0x32, 0x3A):
            low = (pc + 1) & 0xFFFF
            high = (pc + 2) & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            for address in (low, high):
                events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
            if self.opcode in (0x22, 0x2A):
                cycle = (
                    Intel8080MachineCycle.MEMORY_WRITE
                    if self.opcode == 0x22
                    else Intel8080MachineCycle.MEMORY_READ
                )
                for _ in range(2):
                    events.extend(
                        self._fetch_events(
                            cycle, 0, 0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82
                        )
                    )
            else:
                cycle = (
                    Intel8080MachineCycle.MEMORY_WRITE
                    if self.opcode == 0x32
                    else Intel8080MachineCycle.MEMORY_READ
                )
                events.extend(
                    self._fetch_events(
                        cycle, 0, 0x02 if cycle == Intel8080MachineCycle.MEMORY_WRITE else 0x82
                    )
                )
            return events

        if self.opcode in (0xC3, 0xCB) or (self.opcode & 0xC7) == 0xC2:
            low = (pc + 1) & 0xFFFF
            high = (pc + 2) & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            self._append_operand_cycle(events, low)
            self._append_operand_cycle(events, high)
            return events

        if self.opcode in (0xCD, 0xDD, 0xED, 0xFD) or (self.opcode & 0xC7) == 0xC4:
            low = (pc + 1) & 0xFFFF
            high = (pc + 2) & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            self._append_operand_cycle(events, low)
            self._append_operand_cycle(events, high, final=self._taken is False)
            if self._taken:
                sp = self.cpu.sp & 0xFFFF
                events.extend(
                    self._stack_cycle(
                        Intel8080MachineCycle.STACK_WRITE, (sp - 1) & 0xFFFF, (pc + 3) >> 8, 3
                    )
                )
                events.extend(
                    self._stack_cycle(
                        Intel8080MachineCycle.STACK_WRITE, (sp - 2) & 0xFFFF, (pc + 3) & 0xFF, 4
                    )
                )
            return events

        if self.opcode in (0xC9, 0xD9) or (self.opcode & 0xC7) == 0xC0:
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            if not self._taken:
                events.append(
                    Intel8080TimingEvent(
                        Intel8080MachineCycle.FETCH, Intel8080State.T5, pc, status=0xA2
                    )
                )
            if self._taken:
                sp = self.cpu.sp & 0xFFFF
                events.extend(self._stack_cycle(Intel8080MachineCycle.STACK_READ, sp, None, 3))
                events.extend(
                    self._stack_cycle(
                        Intel8080MachineCycle.STACK_READ,
                        (sp + 1) & 0xFFFF,
                        None,
                        3 if self.opcode in (0xC9, 0xD9) else 4,
                    )
                )
            return events

        if self.opcode & 0xC7 == 0xC7:
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            sp = self.cpu.sp & 0xFFFF
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_WRITE, (sp - 1) & 0xFFFF, pc >> 8, 3)
            )
            events.extend(
                self._stack_cycle(
                    Intel8080MachineCycle.STACK_WRITE, (sp - 2) & 0xFFFF, pc & 0xFF, 4
                )
            )
            return events

        if self.opcode in (0xC5, 0xD5, 0xE5, 0xF5):
            pair = (self.opcode >> 4) & 3
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            sp = self.cpu.sp & 0xFFFF
            high, low = self._stack_push_bytes(pair)
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_WRITE, (sp - 1) & 0xFFFF, high, 3)
            )
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_WRITE, (sp - 2) & 0xFFFF, low, 4)
            )
            return events

        if self.opcode in (0xC1, 0xD1, 0xE1, 0xF1):
            sp = self.cpu.sp & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            events.extend(self._stack_cycle(Intel8080MachineCycle.STACK_READ, sp, None, 3))
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_READ, (sp + 1) & 0xFFFF, None, 3)
            )
            return events

        if self.opcode == 0xE3:
            sp = self.cpu.sp & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            events.extend(self._stack_cycle(Intel8080MachineCycle.STACK_READ, sp, None, 3))
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_READ, (sp + 1) & 0xFFFF, None, 3)
            )
            events.extend(
                self._stack_cycle(Intel8080MachineCycle.STACK_WRITE, sp, self._stack_old_low, 3)
            )
            events.extend(
                self._stack_cycle(
                    Intel8080MachineCycle.STACK_WRITE, (sp + 1) & 0xFFFF, self._stack_old_high, 5
                )
            )
            return events

        if self.opcode in (0xDB, 0xD3):
            port_address = (pc + 1) & 0xFFFF
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, port_address, 0x82))
            cycle = (
                Intel8080MachineCycle.INPUT if self.opcode == 0xDB else Intel8080MachineCycle.OUTPUT
            )
            events.extend(self._io_cycle(cycle, None, 3))
            return events

        if self.opcode in (0xF3, 0xFB):
            events.append(
                Intel8080TimingEvent(
                    Intel8080MachineCycle.FETCH, Intel8080State.T4, pc, status=0xA2
                )
            )
            return events

        # Immediate ALU operations: the immediate byte is the second cycle.
        address = (pc + 1) & 0xFFFF
        events.extend(self._fetch_events(Intel8080MachineCycle.MEMORY_READ, address, 0x82))
        events.append(
            Intel8080TimingEvent(
                Intel8080MachineCycle.MEMORY_READ, Intel8080State.T4, address, status=0x82
            )
        )
        return events

    def _io_cycle(self, cycle, port, states):
        status = 0x42 if cycle == Intel8080MachineCycle.INPUT else 0x10
        return [
            Intel8080TimingEvent(cycle, Intel8080State.T1, port, status=status, sync=True),
            Intel8080TimingEvent(cycle, Intel8080State.T2, port, status=status),
            Intel8080TimingEvent(
                cycle,
                Intel8080State.T3,
                port,
                status=status,
                dbin=cycle == Intel8080MachineCycle.INPUT,
                write=cycle == Intel8080MachineCycle.OUTPUT,
            ),
        ][:states]

    def _stack_cycle(self, cycle, address, data, states):
        status = 0x86 if cycle == Intel8080MachineCycle.STACK_READ else 0x04
        events = [Intel8080TimingEvent(cycle, Intel8080State.T1, address, status=status, sync=True)]
        if states >= 2:
            events.append(Intel8080TimingEvent(cycle, Intel8080State.T2, address, status=status))
        if states >= 3:
            events.append(
                Intel8080TimingEvent(
                    cycle,
                    Intel8080State.T3,
                    address,
                    data=data,
                    status=status,
                    dbin=cycle == Intel8080MachineCycle.STACK_READ,
                    write=cycle == Intel8080MachineCycle.STACK_WRITE,
                )
            )
        if states >= 4:
            events.append(
                Intel8080TimingEvent(cycle, Intel8080State.T4, address, data=data, status=status)
            )
        if states >= 5:
            events.append(
                Intel8080TimingEvent(cycle, Intel8080State.T5, address, data=data, status=status)
            )
        return events

    def _stack_push_bytes(self, pair):
        if pair == 3:
            flags = (
                0x02
                | (self.cpu.sign << 7)
                | (self.cpu.zero << 6)
                | (self.cpu.auxiliary_carry << 4)
                | (self.cpu.parity << 2)
                | self.cpu.carry
            )
            return self.cpu.accumulator & 0xFF, flags & 0xFF
        value = self._pair_value(pair)
        return (value >> 8) & 0xFF, value & 0xFF

    def _read_ready(self):
        return bool(getattr(self.cpu.bus, "ready", True))

    def _hold_requested(self) -> bool:
        return bool(self.cpu.hold_requested or getattr(self.cpu.bus, "hold", False))

    def _queue_hold(self, event, ready: bool) -> None:
        if self._hold_pending or self.cpu.hlda or not ready or not self._hold_requested():
            return
        if event.state in (Intel8080State.T2, Intel8080State.WAIT):
            self._hold_pending = True

    def _activate_hold(self, event) -> None:
        if not self._hold_pending or self.cpu.hlda:
            return
        if event.state == Intel8080State.T3 and event.cycle in (
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
            Intel8080MachineCycle.STACK_READ,
            Intel8080MachineCycle.INPUT,
            Intel8080MachineCycle.INTERRUPT,
            Intel8080MachineCycle.HALT,
        ):
            # Intel acknowledges HOLD at T3 for read/input cycles.  The
            # processor may still execute T4/T5 internal work before it
            # actually comes to rest.
            self._hold_pending = False
            self.cpu.hlda = True
            return
        if event.state == Intel8080State.T3 and event.cycle in (
            Intel8080MachineCycle.MEMORY_WRITE,
            Intel8080MachineCycle.STACK_WRITE,
            Intel8080MachineCycle.OUTPUT,
        ):
            # Intel places the write/output acknowledgement in the clock
            # period following T3.  The event model exposes that transition
            # immediately after the T3 event; any following T4/T5 internal
            # work still executes before the HOLD state is entered.
            self._hold_pending = False
            self.cpu.hlda = True

    def _insert_hold_at_cycle_end(self, event) -> None:
        if not self.cpu.hlda or event.state == Intel8080State.HOLD:
            return
        next_event = self._events[self.index] if self.index < len(self._events) else None
        if next_event is not None and next_event.cycle == event.cycle:
            return
        self._events.insert(
            self.index,
            Intel8080TimingEvent(
                Intel8080MachineCycle.HOLD,
                Intel8080State.HOLD,
                status=0x00,
                operation="hlda",
                hlda=True,
                bus_floating=True,
            ),
        )

    def _insert_hold_at_halt(self) -> None:
        if not self._hold_pending or self.cpu.hlda:
            return
        self._events.insert(
            self.index,
            Intel8080TimingEvent(
                Intel8080MachineCycle.HOLD,
                Intel8080State.HOLD,
                status=0x00,
                operation="hlda",
                hlda=True,
                bus_floating=True,
            ),
        )
        self._hold_pending = False
        self.cpu.hlda = True

    def _finish_instruction(self) -> None:
        one_byte = (
            self.opcode == 0x00
            or 0x40 <= self.opcode <= 0xBF
            or (self.opcode & 0xC7) in (0x04, 0x05)
            or self.opcode
            in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38)
            or self.opcode
            in (
                0x02,
                0x03,
                0x07,
                0x09,
                0x0A,
                0x0B,
                0x0F,
                0x12,
                0x13,
                0x17,
                0x19,
                0x1A,
                0x1B,
                0x1F,
                0x23,
                0x27,
                0x29,
                0x2B,
                0x2F,
                0x33,
                0x37,
                0x39,
                0x3B,
                0x3F,
                0xC1,
                0xC5,
                0xD1,
                0xD5,
                0xE1,
                0xE3,
                0xE5,
                0xF1,
                0xF3,
                0xF5,
                0xFB,
                0xE9,
                0xEB,
                0xF9,
            )
        )
        three_byte = self.opcode in (
            0x01,
            0x11,
            0x21,
            0x22,
            0x2A,
            0x31,
            0x32,
            0x3A,
            0xC3,
            0xCB,
            0xCD,
            0xDD,
            0xED,
            0xFD,
        ) or (self.opcode & 0xC7) in (0xC2, 0xC4)
        if self.interrupt and (self.opcode & 0xC7) == 0xC7:
            self.cpu.pc = self.opcode & 0x38
        elif self._pc_override is not None:
            self.cpu.pc = self._pc_override
        elif self.opcode in (0xC9, 0xD9) or (self.opcode & 0xC7) == 0xC0:
            if not self._taken:
                self.cpu.pc = (self.cpu.pc + 1) & 0xFFFF
        else:
            self.cpu.pc = (self.cpu.pc + (1 if one_byte else 3 if three_byte else 2)) & 0xFFFF
        if self._enable_after_instruction and self.opcode != 0xF3:
            self.cpu.interrupt_enabled = True
        self.result = 1
        self.complete = True

    def _enter_reset(self) -> None:
        """Abort the current timed instruction when external RESET is asserted."""
        self.cpu._external_reset()
        self._events = [
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T1, status=0x00, operation="reset"
            ),
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T2, status=0x00, operation="reset"
            ),
            Intel8080TimingEvent(
                Intel8080MachineCycle.RESET, Intel8080State.T3, status=0x00, operation="reset"
            ),
        ]
        self.index = 0
        self.complete = False
        self.result = None
        self._hold_pending = False

    def step(self, *, ready: bool | None = None) -> Intel8080TimingEvent:
        if self.complete:
            raise RuntimeError("timed instruction already complete")
        if self.cpu._reset_requested():
            if not self._events or self._events[self.index].cycle != Intel8080MachineCycle.RESET:
                self._enter_reset()
        if (
            self.index < len(self._events)
            and self._events[self.index].cycle == Intel8080MachineCycle.RESET
        ):
            event = self._events[self.index]
            self.index += 1
            if self.index == len(self._events):
                self.complete = True
                self.result = 1
            return event
        if self.index < len(self._events) and self._events[self.index].state == Intel8080State.HOLD:
            event = self._events[self.index]
            if self._hold_requested():
                return event
            self.cpu.hlda = False
            self.index += 1
            released = Intel8080TimingEvent(
                Intel8080MachineCycle.HOLD,
                Intel8080State.HOLD,
                status=0x00,
                operation="hlda_release",
                hlda=False,
                bus_floating=False,
            )
            if self.index == len(self._events):
                self._finish_instruction()
            return released
        ready = self._read_ready() if ready is None else bool(ready)
        event = self._events[self.index]
        self._queue_hold(event, ready)
        if event.state == Intel8080State.T2 and not ready:
            self._events.insert(
                self.index + 1,
                Intel8080TimingEvent(
                    event.cycle,
                    Intel8080State.WAIT,
                    event.address,
                    status=event.status,
                    wait=True,
                    ready=False,
                ),
            )
        elif event.state == Intel8080State.WAIT and not ready:
            event = Intel8080TimingEvent(
                event.cycle,
                Intel8080State.WAIT,
                event.address,
                status=event.status,
                wait=True,
                ready=False,
            )
            self._events.insert(self.index + 1, event)
        elif event.state == Intel8080State.T3:
            event = self._perform_t3(event)
        elif event.state in (Intel8080State.T4, Intel8080State.T5):
            self._perform_internal(event.state)
        self.index += 1
        self._activate_hold(event)
        self._insert_hold_at_cycle_end(event)
        if self.index == len(self._events):
            self._finish_instruction()
        return event

    def _pair_value(self, pair):
        if pair == 0:
            return ((self.cpu.b << 8) | self.cpu.c) & 0xFFFF
        if pair == 1:
            return ((self.cpu.d << 8) | self.cpu.e) & 0xFFFF
        if pair == 2:
            return ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
        return self.cpu.sp & 0xFFFF

    def _set_pair(self, pair, value):
        value &= 0xFFFF
        if pair == 0:
            self.cpu.b, self.cpu.c = (value >> 8) & 0xFF, value & 0xFF
        elif pair == 1:
            self.cpu.d, self.cpu.e = (value >> 8) & 0xFF, value & 0xFF
        elif pair == 2:
            self.cpu.h, self.cpu.l = (value >> 8) & 0xFF, value & 0xFF
        else:
            self.cpu.sp = value

    def _pair_address_from_bytes(self):
        return ((self._address_high or 0) << 8 | (self._address_low or 0)) & 0xFFFF

    def _perform_t3(self, event):
        if event.cycle == Intel8080MachineCycle.INTERRUPT:
            value = self.opcode
            self._opcode_fetched = True
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                event.address,
                value,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                "interrupt",
            )
        if event.cycle == Intel8080MachineCycle.FETCH:
            value = self.cpu.bus.read_program(event.address)
            if value != self.opcode:
                raise RuntimeError("8080 opcode changed before FETCH T3")
            self._opcode_fetched = True
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                event.address,
                value,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                "read",
            )
        if event.cycle == Intel8080MachineCycle.HALT:
            if event.state == Intel8080State.T3:
                self.cpu.halted = True
            return event
        if event.cycle == Intel8080MachineCycle.STACK_WRITE:
            if self.opcode in (0xC5, 0xD5, 0xE5, 0xF5):
                value = self._stack_push_bytes((self.opcode >> 4) & 3)[
                    0 if event.address == ((self.cpu.sp - 1) & 0xFFFF) else 1
                ]
            elif self.opcode in (0xCD, 0xDD, 0xED, 0xFD) or (self.opcode & 0xC7) == 0xC4:
                return_address = (
                    self.interrupted_pc if self.interrupt else (self.cpu.pc + 3) & 0xFFFF
                )
                value = (
                    (return_address >> 8) & 0xFF
                    if event.address == ((self.cpu.sp - 1) & 0xFFFF)
                    else return_address & 0xFF
                )
            elif self.opcode & 0xC7 == 0xC7:
                return_address = self.interrupted_pc if self.interrupt else self.cpu.pc
                value = (
                    (return_address >> 8) & 0xFF
                    if event.address == ((self.cpu.sp - 1) & 0xFFFF)
                    else return_address & 0xFF
                )
            else:
                value = (
                    self._stack_old_low if event.address == self.cpu.sp else self._stack_old_high
                )
            self.cpu.bus.write_program(event.address, value)
            if (
                self.opcode in (0xC5, 0xD5, 0xE5, 0xF5)
                or self.opcode in (0xCD, 0xDD, 0xED, 0xFD)
                or (self.opcode & 0xC7) in (0xC4, 0xC7)
            ) and event.address == ((self.cpu.sp - 2) & 0xFFFF):
                self.cpu.sp = (self.cpu.sp - 2) & 0xFFFF
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                event.address,
                value,
                event.status,
                event.sync,
                event.dbin,
                True,
                event.wait,
                event.ready,
                "write",
            )
        if event.cycle == Intel8080MachineCycle.STACK_READ:
            value = self.cpu.bus.read_program(event.address) & 0xFF
            if self.opcode == 0xE3:
                if event.address == self.cpu.sp:
                    self._stack_low = value
                else:
                    self._stack_high = value
            elif self.opcode == 0xF1:
                if event.address == self.cpu.sp:
                    self._stack_low = value
                else:
                    self._stack_high = value
            elif event.address == self.cpu.sp:
                self._stack_low = value
            else:
                self._stack_high = value
            if self.opcode in (0xC9, 0xD9) or (self.opcode & 0xC7) == 0xC0:
                if event.address == self.cpu.sp:
                    self._stack_low = value
                else:
                    self._stack_high = value
                if event.address == ((self.cpu.sp + 1) & 0xFFFF):
                    assert self._stack_low is not None and self._stack_high is not None
                    self.cpu.pc = self._stack_low | (self._stack_high << 8)
                    self.cpu.sp = (self.cpu.sp + 2) & 0xFFFF
            if self.opcode in (0xC1, 0xD1, 0xE1, 0xF1) and event.address == (
                (self.cpu.sp + 1) & 0xFFFF
            ):
                assert self._stack_low is not None and self._stack_high is not None
                if self.opcode == 0xF1:
                    self.cpu.accumulator = self._stack_high
                    flags = self._stack_low
                    self.cpu.sign = (flags >> 7) & 1
                    self.cpu.zero = (flags >> 6) & 1
                    self.cpu.auxiliary_carry = (flags >> 4) & 1
                    self.cpu.parity = (flags >> 2) & 1
                    self.cpu.carry = flags & 1
                else:
                    self._set_pair(
                        (self.opcode >> 4) & 3, self._stack_low | (self._stack_high << 8)
                    )
                self.cpu.sp = (self.cpu.sp + 2) & 0xFFFF
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                event.address,
                value,
                event.status,
                event.sync,
                True,
                event.write,
                event.wait,
                event.ready,
                "read",
            )
        if event.cycle == Intel8080MachineCycle.INPUT:
            port = self._pending_value if self._pending_value is not None else 0
            value = self.cpu.bus.read_port(port & 0xFF) & 0xFF
            self.cpu.accumulator = value
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                port & 0xFF,
                value,
                event.status,
                event.sync,
                True,
                event.write,
                event.wait,
                event.ready,
                "read",
            )
        if event.cycle == Intel8080MachineCycle.OUTPUT:
            port = self._pending_value if self._pending_value is not None else 0
            value = self.cpu.accumulator & 0xFF
            self.cpu.bus.write_port(port & 0xFF, value)
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                port & 0xFF,
                value,
                event.status,
                event.sync,
                event.dbin,
                True,
                event.wait,
                event.ready,
                "write",
            )
        if event.cycle == Intel8080MachineCycle.MEMORY_READ:
            read_address = event.address
            if (
                self.opcode in (0x2A, 0x3A)
                and event.address == 0
                and self._address_low is not None
                and self._address_high is not None
            ):
                read_address = (
                    self._pair_address_from_bytes() + (1 if self._direct_data_cycle else 0)
                ) & 0xFFFF
            value = self.cpu.bus.read_program(read_address)
            self._pending_value = value & 0xFF
            self._operand_fetched = True
            if self.opcode in (0xC3, 0xCB, 0xC2, 0xCD, 0xDD, 0xED, 0xFD, 0xC4):
                if self.interrupt:
                    low_address = self.interrupted_pc
                    high_address = (self.interrupted_pc + 1) & 0xFFFF
                else:
                    low_address = (self.cpu.pc + 1) & 0xFFFF
                    high_address = (self.cpu.pc + 2) & 0xFFFF
                if event.address == low_address:
                    self._address_low = value & 0xFF
                elif event.address == high_address:
                    self._address_high = value & 0xFF
                    if (
                        self.opcode in (0xC3, 0xCB)
                        or (self.opcode == 0xC2 and self._taken)
                        or (self.opcode in (0xCD, 0xDD, 0xED, 0xFD) and self._taken)
                        or ((self.opcode & 0xC7) == 0xC4 and self._taken)
                    ):
                        self._pc_override = self._pair_address_from_bytes()
                return Intel8080TimingEvent(
                    event.cycle,
                    event.state,
                    event.address,
                    value,
                    event.status,
                    event.sync,
                    event.dbin,
                    event.write,
                    event.wait,
                    event.ready,
                    "read",
                )
            if self.opcode in (0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A):
                if event.address == ((self.cpu.pc + 1) & 0xFFFF):
                    self._address_low = value & 0xFF
                elif event.address == ((self.cpu.pc + 2) & 0xFFFF):
                    self._address_high = value & 0xFF
                    if self.opcode in (0x01, 0x11, 0x21, 0x31):
                        self._set_pair(
                            (self.opcode >> 4) & 3,
                            (self._address_high << 8) | (self._address_low or 0),
                        )
                elif self.opcode in (0x2A, 0x3A):
                    address = (
                        self._pair_address_from_bytes() + (1 if self._direct_data_cycle else 0)
                    ) & 0xFFFF
                    event = Intel8080TimingEvent(
                        event.cycle,
                        event.state,
                        address,
                        value,
                        event.status,
                        event.sync,
                        event.dbin,
                        event.write,
                        event.wait,
                        event.ready,
                        "read",
                    )
                    if self.opcode == 0x3A:
                        self.cpu.accumulator = value & 0xFF
                    elif self.opcode == 0x2A:
                        if self._direct_data_cycle == 0:
                            self.cpu.l = value & 0xFF
                        else:
                            self.cpu.h = value & 0xFF
                    self._direct_data_cycle += 1
            if self.opcode in (0x02, 0x0A, 0x12, 0x1A):
                if self.opcode & 0x08:
                    self.cpu.accumulator = value & 0xFF
            elif (self.opcode & 0xC7) in (0x04, 0x05):
                self._effective_address = event.address
                if ((self.opcode >> 3) & 7) == 6:
                    self._apply_inr_dcr()
            elif 0x80 <= self.opcode <= 0xBF and (self.opcode & 7) == 6:
                self._apply_alu(self._pending_value)
            elif 0x40 <= self.opcode <= 0x7F and ((self.opcode >> 3) & 7) != 6:
                reg = self._REG_NAMES[(self.opcode >> 3) & 7]
                assert reg is not None
                setattr(self.cpu, reg, self._pending_value)
                self._pending_value = None
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                event.address,
                value,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                "read",
            )
        if self.opcode in (0x22, 0x32):
            address = (
                self._pair_address_from_bytes() + (1 if self._direct_data_cycle else 0)
            ) & 0xFFFF
            value = (
                self.cpu.l
                if self.opcode == 0x22 and self._direct_data_cycle == 0
                else self.cpu.h
                if self.opcode == 0x22
                else self.cpu.accumulator
            )
            self.cpu.bus.write_program(address, value)
            self._direct_data_cycle += 1
            self._pending_value = None
            return Intel8080TimingEvent(
                event.cycle,
                event.state,
                address,
                value,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                "write",
            )
        if self.opcode in (0x02, 0x12):
            value = self.cpu.accumulator
        else:
            value = self._pending_value if self._pending_value is not None else self._source_value()
        self.cpu.bus.write_program(event.address, value)
        self._pending_value = None
        return Intel8080TimingEvent(
            event.cycle,
            event.state,
            event.address,
            value,
            event.status,
            event.sync,
            event.dbin,
            event.write,
            event.wait,
            event.ready,
            "write",
        )

    def _perform_internal(self, state):
        if state in (Intel8080State.T4, Intel8080State.T5):
            if self.opcode == 0x76 and state == Intel8080State.T3:
                self.cpu.halted = True
            if (
                self.opcode in (0xC3, 0xCB)
                and state == Intel8080State.T4
                and self._address_high is not None
            ):
                self._pc_override = self._pair_address_from_bytes()
                return
            if (
                self.opcode == 0xC2
                and state == Intel8080State.T4
                and self._address_high is not None
                and self._taken
            ):
                self._pc_override = self._pair_address_from_bytes()
                return
            if (
                self.opcode in (0xCD, 0xDD, 0xED, 0xFD, 0xC4)
                and state == Intel8080State.T4
                and self._address_high is not None
                and self._taken
            ):
                self._pc_override = self._pair_address_from_bytes()
                return
            if self.opcode & 0xC7 == 0xC7 and state == Intel8080State.T4:
                self._pc_override = self.opcode & 0x38
                return
        if self.opcode == 0xE3 and state in (Intel8080State.T4, Intel8080State.T5):
            if self._stack_low is not None and self._stack_high is not None:
                self.cpu.l = self._stack_low
                self.cpu.h = self._stack_high
                self._stack_low = self._stack_high = None
            return
        if (
            self.opcode in (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F)
            and state == Intel8080State.T4
        ):
            if self.opcode == 0x07:
                value = self.cpu.accumulator
                self.cpu.carry = (value >> 7) & 1
                self.cpu.accumulator = ((value << 1) | self.cpu.carry) & 0xFF
            elif self.opcode == 0x0F:
                value = self.cpu.accumulator
                self.cpu.carry = value & 1
                self.cpu.accumulator = ((value >> 1) | (self.cpu.carry << 7)) & 0xFF
            elif self.opcode == 0x17:
                value = self.cpu.accumulator
                old_carry = self.cpu.carry
                self.cpu.carry = (value >> 7) & 1
                self.cpu.accumulator = ((value << 1) | old_carry) & 0xFF
            elif self.opcode == 0x1F:
                value = self.cpu.accumulator
                old_carry = self.cpu.carry
                self.cpu.carry = value & 1
                self.cpu.accumulator = ((value >> 1) | (old_carry << 7)) & 0xFF
            elif self.opcode == 0x27:
                self.cpu._daa()
            elif self.opcode == 0x2F:
                self.cpu.accumulator ^= 0xFF
            elif self.opcode == 0x37:
                self.cpu.carry = 1
            else:
                self.cpu.carry ^= 1
            return
        if self.opcode == 0x00:
            return
        if self.opcode in (0x01, 0x11, 0x21, 0x31) and state == Intel8080State.T4:
            return
        if self.opcode in (0x09, 0x19, 0x29, 0x39) and state == Intel8080State.T5:
            pair = (self.opcode >> 4) & 3
            hl = (self.cpu.h << 8) | self.cpu.l
            result = hl + self._pair_value(pair)
            self.cpu.carry = int(result > 0xFFFF)
            result &= 0xFFFF
            self.cpu.h = (result >> 8) & 0xFF
            self.cpu.l = result & 0xFF
            return

        if self.opcode == 0xE9 and state == Intel8080State.T4:
            self._pc_override = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
            return

        if self.opcode == 0xEB and state == Intel8080State.T4:
            self.cpu.d, self.cpu.h = self.cpu.h, self.cpu.d
            self.cpu.e, self.cpu.l = self.cpu.l, self.cpu.e
            return

        if self.opcode == 0xF3 and state == Intel8080State.T4:
            self.cpu.interrupt_enabled = False
            self.cpu.interrupt_enable_pending = False
            return

        if self.opcode == 0xFB and state == Intel8080State.T4:
            self.cpu.interrupt_enable_pending = True
            return

        if self.opcode == 0xF9 and state == Intel8080State.T4:
            self.cpu.sp = ((self.cpu.h << 8) | self.cpu.l) & 0xFFFF
            return

        if (
            self.opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B)
            and state == Intel8080State.T4
        ):
            pair = (self.opcode >> 4) & 3
            value = self._pair_value(pair)
            value = (value + (1 if (self.opcode & 0x08) == 0 else -1)) & 0xFFFF
            self._set_pair(pair, value)
            return
        if (
            self.opcode in (0x22, 0x2A, 0x32, 0x3A)
            and state == Intel8080State.T4
            and self._address_low is not None
            and self._address_high is not None
        ):
            self._effective_address = self._pair_address_from_bytes()
            self._address_low = self._address_high = None
            return
        if 0x40 <= self.opcode <= 0x7F:
            if state != Intel8080State.T4:
                return
            dst, src = (self.opcode >> 3) & 7, self.opcode & 7
            if dst != 6 and src != 6:
                dst_name = self._REG_NAMES[dst]
                src_name = self._REG_NAMES[src]
                assert dst_name is not None and src_name is not None
                setattr(self.cpu, dst_name, getattr(self.cpu, src_name))
            elif dst != 6 and self._pending_value is not None:
                dst_name = self._REG_NAMES[dst]
                assert dst_name is not None
                setattr(self.cpu, dst_name, self._pending_value)
                self._pending_value = None
            return
        if (self.opcode & 0xC7) in (0x04, 0x05):
            if state == Intel8080State.T4:
                self._apply_inr_dcr()
            return
        if 0x80 <= self.opcode <= 0xBF:
            if state == Intel8080State.T4 and (self.opcode & 7) != 6:
                self._apply_alu(self._source_value())
            return
        if (
            (self.opcode & 0xC7) == 0x06
            and ((self.opcode >> 3) & 7) != 6
            and self._pending_value is not None
        ):
            self._write_r((self.opcode >> 3) & 7, self._pending_value)
            self._pending_value = None
            return
        if (
            self.opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE)
            and self._pending_value is not None
        ):
            self._apply_alu(self._pending_value)
            self._pending_value = None

    def _apply_inr_dcr(self):
        index = (self.opcode >> 3) & 7
        old = self._pending_value if index == 6 else self._read_r(index)
        assert old is not None
        increment = (self.opcode & 1) == 0
        result = (old + (1 if increment else -1)) & 0xFF
        # DCR adds 0xFF: AC is set when there is no borrow out of bit 3.
        self.cpu.auxiliary_carry = (
            int((old & 0x0F) == 0x0F) if increment else int((old & 0x0F) != 0)
        )
        self.cpu._set_szp(result)
        if index == 6:
            self._pending_value = result
        else:
            self._write_r(index, result)

    def _apply_alu(self, value):
        operation = (self.opcode >> 3) & 7
        if operation == 0:
            self.cpu._add(value)
        elif operation == 1:
            self.cpu._add(value, self.cpu.carry)
        elif operation == 2:
            self.cpu._sub(value)
        elif operation == 3:
            self.cpu._sub(value, self.cpu.carry)
        elif operation == 4:
            self.cpu._logic(
                self.cpu.accumulator & value,
                self.cpu._and_auxiliary_carry(self.cpu.accumulator, value),
            )
        elif operation == 5:
            self.cpu._logic(self.cpu.accumulator ^ value)
        elif operation == 6:
            self.cpu._logic(self.cpu.accumulator | value)
        else:
            result = self.cpu._sub(value, store=False)
            self.cpu._set_szp(result)

    def _read_r(self, index):
        return self.cpu._read_r(index)

    def _write_r(self, index, value):
        self.cpu._write_r(index, value)

    def _source_value(self):
        src = self.opcode & 7
        return self.cpu._read_r(src) & 0xFF

    def run(self, *, ready: bool | None = None):
        events = []
        while not self.complete:
            events.append(self.step(ready=ready))
        return events


class _Intel8080TimedInstruction:
    """Stateful T-state executor for normal 8080 instructions."""

    def __init__(self, cpu: Intel8080, timing, transactions, initial_state):
        self.cpu = cpu
        self.timing = timing
        self.plan = MCS80TransactionPlan(transactions)
        self.transactions = self.plan.transactions
        self.initial_state = initial_state
        self.events = list(iter_timing_events(timing, address=initial_state["pc"]))
        self.index = 0
        self.transaction_session = self.plan.session(self.cpu.bus)
        self.result = None
        self.complete = False

    def step(self, *, ready: bool | None = None) -> Intel8080TimingEvent:
        if self.complete:
            raise RuntimeError("timed instruction already complete")
        if ready is None:
            ready = bool(getattr(self.cpu.bus, "ready", True))
        event = self.events[self.index]
        if event.state == Intel8080State.T2 and not ready:
            self.events.insert(
                self.index + 1,
                Intel8080TimingEvent(
                    event.cycle,
                    Intel8080State.WAIT,
                    event.address,
                    event.status,
                    wait=True,
                    ready=False,
                ),
            )
        elif event.state == Intel8080State.WAIT and not ready:
            self.events.insert(
                self.index + 1,
                Intel8080TimingEvent(
                    event.cycle,
                    Intel8080State.WAIT,
                    event.address,
                    event.status,
                    wait=True,
                    ready=False,
                ),
            )
        elif event.state == Intel8080State.T3:
            if self.transaction_session.remaining:
                transaction = self.transactions[self.transaction_session.index]
                self.transaction_session.commit_next()
                event = Intel8080TimingEvent(
                    event.cycle,
                    event.state,
                    event.address,
                    transaction.value,
                    event.status,
                    event.sync,
                    event.dbin,
                    event.write,
                    event.wait,
                    event.ready,
                    transaction.operation,
                )
        self.index += 1
        if self.index == len(self.events):
            replay_bus = self.plan.replay_bus()
            real_bus = self.cpu.bus
            self.cpu.bus = replay_bus
            try:
                self.result = self.cpu.step()
            finally:
                self.cpu.bus = real_bus
            self.transaction_session.assert_complete()
            self.complete = True
        return event

    def run(self, *, ready: bool | None = None) -> list[Intel8080TimingEvent]:
        emitted = []
        while not self.complete:
            emitted.append(self.step(ready=ready))
        return emitted
