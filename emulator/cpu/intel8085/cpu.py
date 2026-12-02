# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from emulator.bus.mcs80_cycle import MCS80TimingTrace
from emulator.cpu.cpu import CPUCapabilities, RegisterInfo
from emulator.cpu.intel8080.cpu import Intel8080, _Intel8080NativeTimedInstruction
from emulator.cpu.intel8080.timing import (
    Intel8080InstructionTiming,
    Intel8080MachineCycle,
    Intel8080State,
    Intel8080TimingEvent,
)
from emulator.cpu.intel8080.timing import (
    instruction_timing as intel8080_instruction_timing,
)

from .timing import (
    Intel8085MachineCycle,
    Intel8085State,
    Intel8085TimingEvent,
    to_mcs80_timing_event,
    translate_event,
)


class Intel8085(Intel8080):
    """Functional Intel 8085 CPU core.

    The 8085 retains the 8080 programmer-visible register set and instruction
    semantics, adding SIM/RIM, serial I/O, and the five-input interrupt system.
    Cycle-accurate 8085 bus timing is intentionally kept separate for the next
    Phase 10 work.
    """

    name = "Intel 8085"
    capabilities = CPUCapabilities(
        word_size=8,
        address_width=16,
        has_memory_bus=True,
        has_io_ports=True,
        has_interrupts=True,
        cycle_accurate=True,
        supports_call_stack=True,
        supports_step_over=True,
        supports_step_out=True,
    )

    @staticmethod
    def instruction_timing(
        opcode: int, *, taken: bool | None = None
    ) -> Intel8080InstructionTiming:
        """Return 8085 timing metadata, retaining NOP timing for its undocumented bytes."""
        opcode &= 0xFF
        if opcode in (0xCB, 0xD9, 0xDD, 0xED, 0xFD):
            return replace(intel8080_instruction_timing(0x00), opcode=opcode)
        timing = intel8080_instruction_timing(opcode, taken=taken)
        fetch = Intel8080MachineCycle.FETCH
        memory_read = Intel8080MachineCycle.MEMORY_READ
        take = taken is None or taken

        if (opcode & 0xC7) == 0xC2:  # Jcc: the 8085 skips the high address byte if false
            if take:
                return timing
            return replace(timing, cycles=2, states=7, machine_cycles=(fetch, memory_read))
        if (opcode & 0xC7) == 0xC4:  # Ccc: 18 states taken, 9 when the call is skipped
            if take:
                return replace(timing, states=18)
            return replace(timing, cycles=2, states=9, machine_cycles=(fetch, memory_read))
        if (opcode & 0xC7) == 0xC0:  # Rcc: 12 states taken, 6 when the return is skipped
            return replace(timing, states=12 if take else 6)

        # Fixed-length instructions whose 8085 state count differs from the 8080.
        if opcode == 0x76:  # HLT
            states = 5
        elif (opcode & 0xCF) in (0x03, 0x0B) or opcode in (0xE9, 0xF9):  # INX/DCX, PCHL, SPHL
            states = 6
        elif (opcode & 0xC7) in (0x04, 0x05) and opcode not in (0x34, 0x35):  # INR/DCR r
            states = 4
        elif (
            0x40 <= opcode <= 0x7F
            and opcode != 0x76
            and (opcode & 0x07) != 6
            and ((opcode >> 3) & 0x07) != 6
        ):  # MOV r,r
            states = 4
        elif opcode == 0xE3:  # XTHL
            states = 16
        elif opcode in (0xC5, 0xD5, 0xE5, 0xF5, 0xCD) or (opcode & 0xC7) == 0xC7:
            states = timing.states + 1  # PUSH 12, RST 12, CALL 18
        else:
            return timing
        return replace(timing, states=states)

    def _and_auxiliary_carry(self, accumulator: int, value: int) -> int:
        """The 8085 always sets AC for ANA/ANI, unlike the 8080."""
        return 1

    def _execute(self, opcode: int) -> int:
        # These undocumented bytes remain one-byte NOPs on the 8085; do not
        # inherit the 8080's JMP/RET/CALL aliases.
        if opcode in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xCB, 0xD9, 0xDD, 0xED, 0xFD):
            return 1
        return super()._execute(opcode)

    def reset(self) -> None:
        super().reset()
        self.rst55_masked = True
        self.rst65_masked = True
        self.rst75_masked = True
        self.rst75_pending = False
        self.rst55_level = False
        self.rst65_level = False
        self.trap_level = False
        self._trap_acknowledged = False
        self.intr_pending = False
        self.sid = 0
        self.sod = 0
        self.sod_enabled = False
        self._rst75_level = False
        self.interrupt_call_address = None

    def registers(self) -> tuple[RegisterInfo, ...]:
        return super().registers() + (
            RegisterInfo("RST5.5", 1, int(self.rst55_masked), "interrupts"),
            RegisterInfo("RST6.5", 1, int(self.rst65_masked), "interrupts"),
            RegisterInfo("RST7.5", 1, int(self.rst75_masked), "interrupts"),
            RegisterInfo("RST7.5P", 1, int(self.rst75_pending), "interrupts"),
            RegisterInfo("SID", 1, self.sid, "serial"),
            RegisterInfo("SOD", 1, self.sod, "serial"),
        )

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state.update(
            {
                "rst55_masked": self.rst55_masked,
                "rst65_masked": self.rst65_masked,
                "rst75_masked": self.rst75_masked,
                "rst75_pending": self.rst75_pending,
                "rst55_level": self.rst55_level,
                "rst65_level": self.rst65_level,
                "trap_level": self.trap_level,
                "trap_acknowledged": self._trap_acknowledged,
                "intr_pending": self.intr_pending,
                "sid": self.sid,
                "sod": self.sod,
                "sod_enabled": self.sod_enabled,
                "interrupt_call_address": self.interrupt_call_address,
            }
        )
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self.rst55_masked = bool(state.get("rst55_masked", False))
        self.rst65_masked = bool(state.get("rst65_masked", False))
        self.rst75_masked = bool(state.get("rst75_masked", False))
        self.rst75_pending = bool(state.get("rst75_pending", False))
        self.rst55_level = bool(state.get("rst55_level", False))
        self.rst65_level = bool(state.get("rst65_level", False))
        self.trap_level = bool(state.get("trap_level", False))
        self._trap_acknowledged = bool(state.get("trap_acknowledged", False))
        self.intr_pending = bool(state.get("intr_pending", False))
        self.sid = int(state.get("sid", 0)) & 1
        self.sod = int(state.get("sod", 0)) & 1
        self.sod_enabled = bool(state.get("sod_enabled", False))
        call_address = state.get("interrupt_call_address")
        self.interrupt_call_address = None if call_address is None else int(call_address) & 0xFFFF

    def assert_rst55(self, active: bool = True) -> None:
        self.rst55_level = bool(active)

    def assert_rst65(self, active: bool = True) -> None:
        self.rst65_level = bool(active)

    def assert_trap(self, active: bool = True) -> None:
        """Drive TRAP, which is edge-and-level sensitive.

        A rising edge arms a TRAP request.  Once accepted, the internal TRAP
        request is cleared; the input must return low before another rising
        edge can generate a new request.
        """
        active = bool(active)
        if not active:
            self._trap_acknowledged = False
        elif not self.trap_level:
            self._trap_acknowledged = False
        self.trap_level = active

    def pulse_rst75(self) -> None:
        self.rst75_pending = True

    def assert_rst75(self, active: bool = True) -> None:
        """Model the edge-sensitive RST 7.5 input with rising-edge latching."""
        active = bool(active)
        if active and not getattr(self, "_rst75_level", False):
            self.rst75_pending = True
        self._rst75_level = active

    def request_intr(self, opcode: int = 0xFF) -> None:
        self.interrupt_opcode = opcode & 0xFF
        self.intr_pending = True

    def clear_interrupts(self) -> None:
        self.intr_pending = False
        self.rst75_pending = False

    def _external_reset(self) -> None:
        super()._external_reset()
        self.rst55_masked = True
        self.rst65_masked = True
        self.rst75_masked = True
        self.rst75_pending = False
        self.rst55_level = False
        self.rst65_level = False
        self.trap_level = False
        self._trap_acknowledged = False
        self.intr_pending = False
        self.sid = 0
        self.sod = 0
        self.sod_enabled = False
        self._rst75_level = False
        self.interrupt_call_address = None

    def _pending_interrupt(self) -> tuple[str, int] | None:
        if self.trap_level and not self._trap_acknowledged:
            return ("TRAP", 0x24)
        if self.rst75_pending and not self.rst75_masked:
            return ("RST7.5", 0x3C)
        if self.rst65_level and not self.rst65_masked:
            return ("RST6.5", 0x34)
        if self.rst55_level and not self.rst55_masked:
            return ("RST5.5", 0x2C)
        if self.intr_pending or self.interrupt_pending:
            opcode = self.interrupt_opcode if self.interrupt_opcode is not None else 0xFF
            return ("INTR", opcode)
        return None

    def step(self) -> int:
        if self._reset_requested():
            self._external_reset()
            return 1
        if self.hlda:
            return 1

        interrupt = (
            self._pending_interrupt() if (self.interrupt_enabled or self.trap_level) else None
        )
        if interrupt is not None:
            source, opcode = interrupt
            if source == "TRAP":
                self._trap_acknowledged = True
            elif source == "RST7.5":
                self.rst75_pending = False
            elif source == "INTR":
                self.intr_pending = False
                self.interrupt_pending = False
                self.interrupt_opcode = None
            self.interrupt_enabled = False
            self.interrupt_enable_pending = False
            self.halted = False
            if source == "INTR":
                self._execute(opcode)
            else:
                return_address = self.pc
                self._push_word(return_address)
                self.pc = opcode
            return 1

        if self.halted:
            return 1

        enable_after_instruction = self.interrupt_enable_pending
        self.interrupt_enable_pending = False
        opcode = self._fetch8()
        if opcode == 0x20:
            self._rim()
            result = 1
        elif opcode == 0x30:
            self._sim()
            result = 1
        else:
            result = self._execute(opcode)
        if enable_after_instruction and opcode != 0xF3:
            self.interrupt_enabled = True
        return result

    def _push_word(self, value: int) -> None:
        value &= 0xFFFF
        self.sp = (self.sp - 1) & 0xFFFF
        self.bus.write_program(self.sp, (value >> 8) & 0xFF)
        self.sp = (self.sp - 1) & 0xFFFF
        self.bus.write_program(self.sp, value & 0xFF)

    def _rim(self) -> None:
        value = (
            self.sid << 7
            | int(self.rst75_masked) << 2
            | int(self.rst65_masked) << 1
            | int(self.rst55_masked)
            | int(self.interrupt_enabled) << 3
            | int(self.rst75_pending) << 4
            | int(self.rst65_level) << 5
            | int(self.rst55_level) << 6
        )
        self.accumulator = value

    def _sim(self) -> None:
        value = self.accumulator
        if value & 0x08:
            self.rst55_masked = bool(value & 0x01)
            self.rst65_masked = bool(value & 0x02)
            self.rst75_masked = bool(value & 0x04)
        if value & 0x10:
            self.rst75_pending = False
        if value & 0x40:
            self.sod = (value >> 7) & 1
            self.sod_enabled = True

    def begin_timed_instruction(self, *, trace: MCS80TimingTrace | None = None):
        """Begin a native 8085 cycle-accurate T-state timing session.

        The architectural data path remains shared with the 8080, while every
        externally visible state is translated into the 8085 IO/M, S1/S0, ALE,
        RD, WR, INTA, READY, multiplexed AD-bus, and HLDA representation.
        """
        if self._reset_requested():
            return _Intel8085ResetSession(self, trace=trace)
        if self.hlda:
            raise RuntimeError("8085 timed execution is suspended in HOLD; release HOLD first")
        interrupt = (
            self._pending_interrupt() if (self.interrupt_enabled or self.trap_level) else None
        )
        if interrupt is not None:
            source, opcode = interrupt
            if source == "INTR" and opcode not in (0xCD,) and (opcode & 0xC7) != 0xC7:
                raise RuntimeError(
                    "stateful timed INTR execution supports supplied RST/CALL opcodes"
                )
            return _Intel8085InterruptSession(self, source, opcode, trace=trace)
        if self.halted:
            raise RuntimeError("stateful timed execution requires an interrupt to leave HALT")
        opcode = (
            self.bus.peek_program(self.pc)
            if hasattr(self.bus, "peek_program")
            else self.bus.read_program(self.pc)
        )
        return _Intel8085TimedInstruction(self, opcode, trace=trace)


class _Intel8085InterruptSession:
    """Native 8085 interrupt acknowledge and vector-entry timing session."""

    _RST_VECTORS = {
        0xC7: 0x0000,
        0xCF: 0x0008,
        0xD7: 0x0010,
        0xDF: 0x0018,
        0xE7: 0x0020,
        0xEF: 0x0028,
        0xF7: 0x0030,
        0xFF: 0x0038,
    }

    def __init__(
        self, cpu: Intel8085, source: str, opcode: int, *, trace: MCS80TimingTrace | None = None
    ):
        self.cpu = cpu
        self.trace = trace
        self.source = source
        self.opcode = opcode & 0xFF
        self.interrupted_pc = cpu.pc & 0xFFFF
        self.index = 0
        self.complete = False
        self.events: list[Intel8085TimingEvent] = []
        self._stack_high_address = (cpu.sp - 1) & 0xFFFF
        self._stack_low_address = (cpu.sp - 2) & 0xFFFF
        self._build()

        # Acceptance immediately disables further maskable interrupt acceptance;
        # the architectural PC/SP change is deferred until the final stack write.
        if source == "TRAP":
            cpu._trap_acknowledged = True
        elif source == "RST7.5":
            cpu.rst75_pending = False
        elif source == "INTR":
            cpu.intr_pending = False
            cpu.interrupt_pending = False
            cpu.interrupt_opcode = None
        cpu.interrupt_enabled = False
        cpu.interrupt_enable_pending = False
        cpu.halted = False

    def _inta_cycle(self, t_count: int, address: int, data: int | None, operation: str) -> None:
        for state in (
            Intel8085State.T1,
            Intel8085State.T2,
            Intel8085State.T3,
            Intel8085State.T4,
            Intel8085State.T5,
            Intel8085State.T6,
        )[:t_count]:
            self.events.append(
                Intel8085TimingEvent(
                    Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE,
                    state,
                    address=address,
                    data=data if state == Intel8085State.T3 else None,
                    io_m=1,
                    s1=1,
                    s0=1,
                    ale=state == Intel8085State.T1,
                    inta=state in (Intel8085State.T2, Intel8085State.T3),
                    operation=operation,
                    address_bus=address,
                    ad_bus=(address & 0xFF)
                    if state == Intel8085State.T1
                    else (data if state == Intel8085State.T3 else None),
                    ad_is_address=state == Intel8085State.T1,
                    ad_is_data=state == Intel8085State.T3 and data is not None,
                )
            )

    def _stack_write(self, address: int, data: int, operation: str) -> None:
        for state in (Intel8085State.T1, Intel8085State.T2, Intel8085State.T3):
            self.events.append(
                Intel8085TimingEvent(
                    Intel8085MachineCycle.STACK_WRITE,
                    state,
                    address=address,
                    data=data,
                    io_m=0,
                    s1=0,
                    s0=1,
                    ale=state == Intel8085State.T1,
                    wr=state in (Intel8085State.T2, Intel8085State.T3),
                    operation=operation,
                    address_bus=address,
                    ad_bus=(address & 0xFF) if state == Intel8085State.T1 else data,
                    ad_is_address=state == Intel8085State.T1,
                    ad_is_data=state in (Intel8085State.T2, Intel8085State.T3),
                )
            )

    def _build(self) -> None:
        if self.source != "INTR" and self.source in ("TRAP", "RST7.5", "RST6.5", "RST5.5"):
            opcode = {"TRAP": 0xEF, "RST7.5": 0xFF, "RST6.5": 0xF7, "RST5.5": 0xEF}[self.source]
            # Correct vectors are generated directly; the opcode is supplied only
            # as the conceptual restart operation on the internal data path.
            if self.source == "RST5.5":
                opcode = 0xEF
            self._inta_cycle(6, self.interrupted_pc, opcode, "interrupt_acknowledge_rst")
            target = {"TRAP": 0x0024, "RST7.5": 0x003C, "RST6.5": 0x0034, "RST5.5": 0x002C}[
                self.source
            ]
        elif self.opcode in self._RST_VECTORS:
            self._inta_cycle(6, self.interrupted_pc, self.opcode, "interrupt_acknowledge_rst")
            target = self._RST_VECTORS[self.opcode]
        else:
            self._inta_cycle(6, self.interrupted_pc, 0xCD, "interrupt_acknowledge_call")
            call_address = getattr(self.cpu, "interrupt_call_address", None)
            if call_address is None:
                low = self.cpu.bus.read_program(self.interrupted_pc)
                high = self.cpu.bus.read_program((self.interrupted_pc + 1) & 0xFFFF)
                call_address = low | (high << 8)
            call_address &= 0xFFFF
            self._inta_cycle(3, self.interrupted_pc, call_address & 0xFF, "interrupt_call_low")
            self._inta_cycle(
                3, self.interrupted_pc, (call_address >> 8) & 0xFF, "interrupt_call_high"
            )
            target = call_address
        self._stack_write(
            self._stack_high_address, self.interrupted_pc >> 8, "interrupt_stack_high"
        )
        self._stack_write(
            self._stack_low_address, self.interrupted_pc & 0xFF, "interrupt_stack_low"
        )
        self.target = target

    def _record_trace(self, event: Intel8085TimingEvent) -> None:
        if self.trace is not None:
            self.trace.append(to_mcs80_timing_event(event))

    def step(self, *, ready: bool | None = None) -> Intel8085TimingEvent:
        if self.complete:
            raise RuntimeError("timed interrupt already complete")
        event = self.events[self.index]
        self.index += 1
        if event.cycle == Intel8085MachineCycle.STACK_WRITE and event.state == Intel8085State.T2:
            assert event.address is not None and event.data is not None
            self.cpu.bus.write_program(event.address, event.data)
        if self.index == len(self.events):
            self.cpu.sp = self._stack_low_address
            self.cpu.pc = self.target
            self.complete = True
        self._record_trace(event)
        return event


class _Intel8085ResetSession:
    def __init__(self, cpu: Intel8085, *, trace: MCS80TimingTrace | None = None):
        self.cpu = cpu
        self.trace = trace
        self.index = 0
        self.complete = False
        self.cpu._external_reset()

    def _record_trace(self, event: Intel8085TimingEvent) -> None:
        if self.trace is not None:
            self.trace.append(to_mcs80_timing_event(event))

    def step(self, *, ready: bool | None = None) -> Intel8085TimingEvent:
        if self.complete:
            raise RuntimeError("timed reset already complete")
        state = (Intel8085State.T1, Intel8085State.T2, Intel8085State.T3)[self.index]
        self.index += 1
        if self.index == 3:
            self.complete = True
        event = Intel8085TimingEvent(
            Intel8085MachineCycle.RESET, state, operation="reset", bus_floating=True
        )
        self._record_trace(event)
        return event


class _Intel8085TimedInstruction:
    def __init__(
        self,
        cpu: Intel8085,
        opcode: int,
        interrupt: bool = False,
        *,
        trace: MCS80TimingTrace | None = None,
    ):
        self.cpu = cpu
        self.trace = trace
        self.opcode = opcode & 0xFF
        self.interrupt = interrupt
        if self.opcode in (0x20, 0x30, 0xCB, 0xD9, 0xDD, 0xED, 0xFD):
            self.inner: Any = None
            self.index = 0
            self.complete = False
            cycle = (
                Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE
                if interrupt
                else Intel8085MachineCycle.FETCH
            )
            self.events = [
                Intel8085TimingEvent(
                    cycle,
                    Intel8085State.T1,
                    cpu.pc,
                    ale=True,
                    inta=interrupt,
                    io_m=1 if interrupt else 0,
                    s1=1,
                    s0=1,
                    address_bus=cpu.pc,
                    ad_bus=cpu.pc & 0xFF,
                    ad_is_address=True,
                ),
                Intel8085TimingEvent(
                    cycle,
                    Intel8085State.T2,
                    cpu.pc,
                    inta=interrupt,
                    rd=False if interrupt else True,
                    io_m=1 if interrupt else 0,
                    s1=1,
                    s0=1,
                ),
                Intel8085TimingEvent(
                    cycle,
                    Intel8085State.T3,
                    cpu.pc,
                    inta=interrupt,
                    rd=False if interrupt else True,
                    io_m=1 if interrupt else 0,
                    s1=1,
                    s0=1,
                ),
                Intel8085TimingEvent(Intel8085MachineCycle.INTERNAL, Intel8085State.T4, cpu.pc),
            ]
        else:
            self.inner: Any = _Intel8080NativeTimedInstruction(cpu, opcode, interrupt=interrupt)
            if not interrupt:
                self._adapt_8085_instruction_timing()
            self.index = 0
            self.complete = False
            self.events = None

    def _adapt_8085_instruction_timing(self) -> None:
        """Apply 8085-specific state counts to the shared 8080 bus sequence."""
        events = list(self.inner._events)
        opcode = self.opcode
        fetch = Intel8080MachineCycle.FETCH

        def internal_states(count: int) -> list[Intel8080TimingEvent]:
            states = (Intel8080State.T5, Intel8085State.T6)
            return [
                Intel8080TimingEvent(fetch, cast(Intel8080State, state), self.cpu.pc, status=0xA2)
                for state in states[:count]
            ]

        def add_fetch_tail(count: int) -> None:
            nonlocal events
            last = max((i for i, e in enumerate(events) if e.cycle == fetch), default=-1)
            if last >= 0:
                events[last + 1 : last + 1] = internal_states(count)

        # 8085 opcode-fetch/internal-state differences documented by Intel.
        if opcode in (0x01, 0x11, 0x21, 0x31):
            pass  # LXI remains 10T.
        elif opcode in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B):
            add_fetch_tail(1)
        elif opcode in (
            0x40,
            0x41,
            0x42,
            0x43,
            0x44,
            0x45,
            0x47,
            0x48,
            0x49,
            0x4A,
            0x4B,
            0x4C,
            0x4D,
            0x4F,
            0x50,
            0x51,
            0x52,
            0x53,
            0x54,
            0x55,
            0x57,
            0x58,
            0x59,
            0x5A,
            0x5B,
            0x5C,
            0x5D,
            0x5F,
            0x60,
            0x61,
            0x62,
            0x63,
            0x64,
            0x65,
            0x67,
            0x68,
            0x69,
            0x6A,
            0x6B,
            0x6C,
            0x6D,
            0x6F,
            0x70,
            0x71,
            0x72,
            0x73,
            0x74,
            0x75,
            0x77,
            0x78,
            0x79,
            0x7A,
            0x7B,
            0x7C,
            0x7D,
            0x7F,
            0x80,
            0x81,
            0x82,
            0x83,
            0x84,
            0x85,
            0x87,
            0x88,
            0x89,
            0x8A,
            0x8B,
            0x8C,
            0x8D,
            0x8F,
            0x90,
            0x91,
            0x92,
            0x93,
            0x94,
            0x95,
            0x97,
            0x98,
            0x99,
            0x9A,
            0x9B,
            0x9C,
            0x9D,
            0x9F,
            0xA0,
            0xA1,
            0xA2,
            0xA3,
            0xA4,
            0xA5,
            0xA7,
            0xA8,
            0xA9,
            0xAA,
            0xAB,
            0xAC,
            0xAD,
            0xAF,
            0xB0,
            0xB1,
            0xB2,
            0xB3,
            0xB4,
            0xB5,
            0xB7,
            0xB8,
            0xB9,
            0xBA,
            0xBB,
            0xBC,
            0xBD,
            0xBF,
        ):
            if events and events[-1].state == Intel8080State.T5 and events[-1].cycle == fetch:
                events.pop()
        elif opcode in (
            0x04,
            0x05,
            0x0C,
            0x0D,
            0x14,
            0x15,
            0x1C,
            0x1D,
            0x24,
            0x25,
            0x2C,
            0x2D,
            0x34,
            0x35,
            0x3C,
            0x3D,
        ):
            if events and events[-1].state == Intel8080State.T5 and events[-1].cycle == fetch:
                events.pop()
        elif opcode == 0x76:
            events = events[:5]
        elif opcode in (0xC5, 0xD5, 0xE5, 0xF5, 0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF):
            # 8085 uses a six-state opcode fetch, but the two stack writes remain 3T.
            add_fetch_tail(2)
            if (
                events
                and events[-1].state == Intel8085State.T4
                and events[-1].cycle == Intel8080MachineCycle.STACK_WRITE
            ):
                events.pop()
        elif opcode == 0xCD or (opcode & 0xC7) == 0xC4:
            add_fetch_tail(2)
            # The second stack write is 3T on 8085, not 4T as on 8080.
            for i in range(len(events) - 1, -1, -1):
                if (
                    events[i].cycle == Intel8080MachineCycle.STACK_WRITE
                    and events[i].state == Intel8085State.T4
                ):
                    events.pop(i)
                    break
            if (opcode & 0xC7) == 0xC4 and not self.inner._taken:
                # 8085 fetches only the low address byte when the condition fails.
                starts = [
                    i
                    for i, e in enumerate(events)
                    if e.cycle == Intel8080MachineCycle.MEMORY_READ and e.state == Intel8085State.T1
                ]
                if len(starts) > 1:
                    start = starts[-1]
                    del events[start : start + 4]
        elif opcode == 0xC3 or (opcode & 0xC7) == 0xC2:
            if (opcode & 0xC7) == 0xC2 and not self.inner._taken:
                starts = [
                    i
                    for i, e in enumerate(events)
                    if e.cycle == Intel8080MachineCycle.MEMORY_READ and e.state == Intel8085State.T1
                ]
                if len(starts) > 1:
                    start = starts[-1]
                    del events[start : start + 3]
        elif opcode == 0xC9 or (opcode & 0xC7) == 0xC0:
            if (opcode & 0xC7) == 0xC0:
                add_fetch_tail(1)
        elif opcode in (0xE9, 0xF9):
            add_fetch_tail(1)
        elif opcode == 0xE3:
            events.pop()
            events.pop()

        self.inner._events = events

    def _record_trace(self, event: Intel8085TimingEvent) -> None:
        if self.trace is not None:
            self.trace.append(to_mcs80_timing_event(event))

    def step(self, *, ready: bool | None = None) -> Intel8085TimingEvent:
        if self.complete:
            raise RuntimeError("timed instruction already complete")
        if self.inner is not None:
            event = self._step_inner(ready)
            self._record_trace(event)
            return event
        assert self.events is not None
        event = self.events[self.index]
        self.index += 1
        if event.state == Intel8080State.T3 and not self.interrupt:
            if self.opcode == 0x20:
                self.cpu._rim()
            elif self.opcode == 0x30:
                self.cpu._sim()
            self.cpu.pc = (self.cpu.pc + 1) & 0xFFFF
        if self.index == len(self.events):
            self.complete = True
        self._record_trace(event)
        return event

    def _step_inner(self, ready):
        event = self.inner.step(ready=ready)
        if (
            event.cycle in (Intel8080MachineCycle.INPUT, Intel8080MachineCycle.OUTPUT)
            and event.address is None
        ):
            event = Intel8080TimingEvent(
                event.cycle,
                event.state,
                self.inner._pending_value,
                event.data,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                event.operation,
                event.hlda,
                event.bus_floating,
            )
        if (
            event.cycle == Intel8080MachineCycle.MEMORY_WRITE
            and event.address == 0
            and self.inner._address_low is not None
            and self.inner._address_high is not None
        ):
            address = self.inner._pair_address_from_bytes()
            event = Intel8080TimingEvent(
                event.cycle,
                event.state,
                address,
                event.data,
                event.status,
                event.sync,
                event.dbin,
                event.write,
                event.wait,
                event.ready,
                event.operation,
                event.hlda,
                event.bus_floating,
            )
        translated = translate_event(event)
        if translated.state == Intel8085State.T2 and translated.wr and translated.data is None:
            data = None
            if translated.cycle == Intel8085MachineCycle.OUTPUT:
                data = self.cpu.accumulator & 0xFF
            elif translated.cycle == Intel8085MachineCycle.MEMORY_WRITE:
                if self.opcode == 0x32:
                    data = self.cpu.accumulator & 0xFF
                elif self.opcode == 0x22:
                    writes_before = sum(
                        1
                        for pending in self.inner._events[: self.inner.index]
                        if pending.cycle == Intel8080MachineCycle.MEMORY_WRITE
                        and pending.state == Intel8085State.T1
                    )
                    data = self.cpu.l if writes_before == 1 else self.cpu.h
                elif 0x40 <= self.opcode <= 0x7F and (self.opcode >> 3) & 7 == 6:
                    data = getattr(self.cpu, self.inner._REG_NAMES[self.opcode & 7])
                elif (self.opcode & 0xC7) == 0x06 and ((self.opcode >> 3) & 7) == 6:
                    data = self.inner._pending_value
                elif (self.opcode & 0xC7) in (0x04, 0x05):
                    data = self.inner._pending_value
                else:
                    for pending in self.inner._events[self.inner.index :]:
                        if pending.cycle == event.cycle and pending.state == Intel8080State.T3:
                            data = pending.data
                            break
            else:
                for pending in self.inner._events[self.inner.index :]:
                    if pending.cycle == event.cycle and pending.state == Intel8080State.T3:
                        data = pending.data
                        break
            if data is not None:
                translated = Intel8085TimingEvent(
                    translated.cycle,
                    translated.state,
                    translated.address,
                    data,
                    translated.io_m,
                    translated.s1,
                    translated.s0,
                    translated.ale,
                    translated.rd,
                    translated.wr,
                    translated.inta,
                    translated.wait,
                    translated.ready,
                    translated.hlda,
                    translated.bus_floating,
                    translated.operation,
                    translated.address_bus,
                    data,
                    translated.ad_is_address,
                    True,
                )
        if translated.cycle == Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE:
            translated = Intel8085TimingEvent(
                cycle=translated.cycle,
                state=translated.state,
                address=translated.address,
                data=translated.data,
                io_m=translated.io_m,
                s1=translated.s1,
                s0=translated.s0,
                ale=translated.ale,
                rd=False,
                wr=translated.wr,
                inta=True,
                wait=translated.wait,
                ready=translated.ready,
                hlda=translated.hlda,
                bus_floating=translated.bus_floating,
                operation=translated.operation,
                address_bus=translated.address_bus,
                ad_bus=translated.ad_bus,
                ad_is_address=translated.ad_is_address,
                ad_is_data=translated.ad_is_data,
            )
        self.complete = self.inner.complete
        return translated
