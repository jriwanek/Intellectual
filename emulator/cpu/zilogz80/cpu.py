# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable, Protocol

from emulator.cpu.cpu import CPU, CPUCapabilities, RegisterInfo
from emulator.cpu.intel8 import even_parity

from .timing import (
    _Z80_FIXED_BASE_TIMING_PROFILES,
    _Z80_INDEXED_CB_TIMING_PROFILES,
    _Z80_PREFIXED_TIMING_PROFILES,
    Z80TimingEvent,
    Z80TState,
)


class Z80Bus(Protocol):
    def read_program(self, address: int) -> int: ...
    def peek_program(self, address: int) -> int: ...
    def write_program(self, address: int, value: int) -> None: ...
    def read_port(self, port: int) -> int: ...
    def peek_port(self, port: int) -> int: ...
    def write_port(self, port: int, value: int) -> None: ...


class Z80(CPU):
    """Functional Z80-family CPU core.

    This first family implementation deliberately separates instruction semantics
    from cycle-level bus timing.  The core includes the Z80 register set, base
    instruction set, CB rotate/shift/bit group, indexed IX/IY operations, and
    the commonly used ED extended instructions.  Exact per-variant timing is
    tracked separately for the subsequent CPU timing work.
    """

    name = "Zilog Z80"
    capabilities = CPUCapabilities(8, 16, True, True, True, False, True, True, True)
    VARIANTS = {
        "Z80": 2_500_000,
        "Z80A": 4_000_000,
        "Z80B": 6_000_000,
        "Z80H": 8_000_000,
        "Z84C00": 4_000_000,
        "Z84C0004": 4_000_000,
        "Z84C0006": 6_000_000,
        "Z84C0008": 8_000_000,
        "Z84C0010": 10_000_000,
        "Z84C0020": 20_000_000,
    }
    CMOS_VARIANTS = frozenset(
        {"Z84C00", "Z84C0004", "Z84C0006", "Z84C0008", "Z84C0010", "Z84C0020"}
    )

    def __init__(self, bus: Z80Bus, variant: str = "Z80") -> None:
        if variant not in self.VARIANTS:
            raise ValueError(f"unknown Z80 variant: {variant}")
        self.bus = bus
        self.variant = variant
        self.clock_hz = self.VARIANTS[variant]
        self.reset()

    @property
    def is_cmos(self) -> bool:
        """True for static Z84C00 CMOS family models."""
        return self.variant in self.CMOS_VARIANTS

    @property
    def min_clock_hz(self) -> int:
        """Static CMOS Z84C00 parts support DC (0 Hz); NMOS parts require active clocking."""
        return 0 if self.is_cmos else 500_000

    @property
    def tstate_period_ns(self) -> float:
        """Nominal duration of one T-state at this variant's rated clock."""
        return 1_000_000_000 / self.clock_hz

    def timing_duration_ns(self, tstates: int) -> float:
        """Convert a T-state count to nominal elapsed time for this variant."""
        if tstates < 0:
            raise ValueError("tstates must not be negative")
        return tstates * self.tstate_period_ns

    def reset(self) -> None:
        self.a = self.f = 0
        self.q = 0
        self.wz = 0
        self.wz_valid = False
        self._q_modified = False
        self._ld_a_ir_executed = False
        self.b = self.c = self.d = self.e = self.h = self.l = 0
        self.a2 = self.f2 = self.b2 = self.c2 = self.d2 = self.e2 = self.h2 = self.l2 = 0
        self.ix = self.iy = self.sp = self.pc = 0
        self.i = self.r = 0
        self.iff1 = self.iff2 = False
        self.im = 0
        self.halted = False
        self.ei_delay = 0
        self.int_delay = 0
        self.nmi_delay = 0
        self.pending_nmi = False
        self.pending_int = False
        self.int_vector: int | None = None
        self.int_vector_bytes: list[int] = []
        self._im0_active = False
        self._im0_operand_pc = 0
        self.busreq = False
        self.busack = False
        self.wait_states = 0
        self._wait_sampler: Callable[[str, int, int], bool] | None = None
        self._busreq_sampler: Callable[[int, int], bool] | None = None
        self._resumable_instruction: dict[str, int] | None = None
        self._busreq_sampled_during_step = False
        self.timing_tstates = 0
        self.timing_mcycles = 0
        self._timing_events: list[dict[str, Any]] = []
        self._last_timing: tuple[Z80TimingEvent, ...] = ()
        self._last_tstates: tuple[Z80TState, ...] = ()

    def registers(self) -> tuple[RegisterInfo, ...]:
        names = ("A", "F", "B", "C", "D", "E", "H", "L")
        vals = (self.a, self.f, self.b, self.c, self.d, self.e, self.h, self.l)
        alt = ("A'", "F'", "B'", "C'", "D'", "E'", "H'", "L'")
        av = (self.a2, self.f2, self.b2, self.c2, self.d2, self.e2, self.h2, self.l2)
        return tuple(
            [RegisterInfo(n, 8, v, "general") for n, v in zip(names, vals)]
            + [RegisterInfo(n, 8, v, "alternate") for n, v in zip(alt, av)]
            + [
                RegisterInfo("IX", 16, self.ix, "index"),
                RegisterInfo("IY", 16, self.iy, "index"),
                RegisterInfo("SP", 16, self.sp, "control"),
                RegisterInfo("PC", 16, self.pc, "control"),
                RegisterInfo("I", 8, self.i, "interrupt"),
                RegisterInfo("R", 8, self.r, "interrupt"),
                RegisterInfo("IFF1", 1, int(self.iff1), "interrupt"),
                RegisterInfo("IFF2", 1, int(self.iff2), "interrupt"),
                RegisterInfo("IM", 2, self.im, "interrupt"),
            ]
        )

    def save_state(self) -> dict[str, Any]:
        return {
            k: getattr(self, k)
            for k in (
                "variant",
                "clock_hz",
                "a",
                "f",
                "b",
                "c",
                "d",
                "e",
                "h",
                "l",
                "a2",
                "f2",
                "b2",
                "c2",
                "d2",
                "e2",
                "h2",
                "l2",
                "ix",
                "iy",
                "sp",
                "pc",
                "i",
                "r",
                "q",
                "wz",
                "wz_valid",
                "iff1",
                "iff2",
                "im",
                "halted",
                "ei_delay",
                "int_delay",
                "nmi_delay",
                "pending_nmi",
                "pending_int",
                "int_vector",
                "int_vector_bytes",
                "busreq",
                "busack",
                "wait_states",
                "timing_tstates",
                "timing_mcycles",
            )
        } | {"resumable_instruction": self._resumable_instruction}

    def load_state(self, state: dict[str, Any]) -> None:
        variant = str(state.get("variant", self.variant))
        if variant not in self.VARIANTS:
            raise ValueError("invalid Z80 variant")
        self.variant = variant
        saved_clock_hz = int(state.get("clock_hz", self.VARIANTS[variant]))
        rated_clock_hz = self.VARIANTS[variant]
        if saved_clock_hz != rated_clock_hz:
            raise ValueError(f"clock_hz does not match Z80 variant {variant}")
        self.clock_hz = rated_clock_hz
        for key in (
            "a",
            "f",
            "b",
            "c",
            "d",
            "e",
            "h",
            "l",
            "a2",
            "f2",
            "b2",
            "c2",
            "d2",
            "e2",
            "h2",
            "l2",
            "i",
            "r",
        ):
            setattr(self, key, int(state[key]) & 0xFF)
        for key in ("ix", "iy", "sp", "pc"):
            setattr(self, key, int(state[key]) & 0xFFFF)
        self.q = int(state.get("q", 0)) & 0xFF
        self.wz = int(state.get("wz", 0)) & 0xFFFF
        self.wz_valid = bool(state.get("wz_valid", False))
        self.iff1 = bool(state["iff1"])
        self.iff2 = bool(state["iff2"])
        self.im = int(state["im"]) & 3
        self.halted = bool(state["halted"])
        self.ei_delay = int(state.get("ei_delay", 0))
        self.int_delay = int(state.get("int_delay", 0))
        self.nmi_delay = int(state.get("nmi_delay", 0))
        self.pending_nmi = bool(state.get("pending_nmi", False))
        self.pending_int = bool(state.get("pending_int", False))
        vector = state.get("int_vector", None)
        self.int_vector = None if vector is None else int(vector) & 0xFF
        self.int_vector_bytes = [int(v) & 0xFF for v in state.get("int_vector_bytes", [])]
        self.busreq = bool(state.get("busreq", False))
        self.busack = bool(state.get("busack", False))
        self.wait_states = max(0, int(state.get("wait_states", 0)))
        self.timing_tstates = int(state.get("timing_tstates", 0))
        self.timing_mcycles = int(state.get("timing_mcycles", 0))
        resumable = state.get("resumable_instruction")
        if resumable is not None:
            if not isinstance(resumable, dict):
                raise ValueError("invalid resumable Z80 instruction state")
            restored = {str(k): int(v) for k, v in resumable.items()}
            prefix = restored.get("prefix", 0)
            opcode = restored.get("opcode")
            if prefix == 0 and (opcode in (0x02, 0x0A, 0x12, 0x1A) or (
                isinstance(opcode, int)
                and (
                    (0x70 <= opcode <= 0x77 and opcode != 0x76)
                    or opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E)
                )
            )):
                final_stage = 2
                data_stage = 1
                required = (
                    {"target"}
                    if opcode in (0x0A, 0x1A, 0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E)
                    else {"target", "data"}
                )
            elif prefix == 0 and opcode in (0xC1, 0xD1, 0xE1, 0xF1):
                final_stage = 3
                data_stage = 1
                required = {"target"}
            elif prefix in (0xDD, 0xFD) and opcode == 0xE1:
                final_stage = 4
                data_stage = 2
                required = {"target"}
            elif prefix == 0 and opcode == 0x36:
                final_stage = 3
                data_stage = 2
                required = {"target", "data"}
            elif prefix == 0 and opcode in (0x22, 0x2A, 0x32, 0x3A):
                final_stage = 4 if opcode in (0x32, 0x3A) else 5
                data_stage = 3
                if opcode == 0x32:
                    required = {"target", "data"}
                elif opcode in (0x2A, 0x3A):
                    required = {"target"}
                else:
                    required = {"target", "data_low", "data_high"}
            elif prefix in (0xDD, 0xFD) and opcode in (0x22, 0x2A):
                final_stage = 6
                data_stage = 4
                required = {"target"} if opcode == 0x2A else {"target", "data_low", "data_high"}
            elif prefix == 0xED and opcode in (
                0x43, 0x4B, 0x53, 0x5B, 0x63, 0x6B, 0x73, 0x7B
            ):
                final_stage = 6
                data_stage = 4
                required = (
                    {"target"} if opcode in (0x4B, 0x5B, 0x6B, 0x7B)
                    else {"target", "data_low", "data_high"}
                )
            else:
                raise ValueError("invalid resumable Z80 store opcode")
            if restored.get("stage") not in range(1, final_stage):
                raise ValueError("invalid resumable Z80 instruction position")
            if restored.get("cycle") != restored["stage"]:
                raise ValueError("invalid resumable Z80 instruction cycle")
            if restored["stage"] >= data_stage and not required.issubset(restored):
                raise ValueError("incomplete resumable Z80 store state")
            self._resumable_instruction = restored
        else:
            self._resumable_instruction = None
        self._timing_events = []
        self._last_timing = ()
        self._last_tstates = ()

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for _ in range(cycles):
            self.step()

    def request_nmi(self) -> None:
        self.pending_nmi = True

    def request_int(
        self, vector: int | None = None, vector_bytes: list[int] | tuple[int, ...] | None = None
    ) -> None:
        """Request a maskable interrupt, optionally supplying additional IM 0 opcode bytes.

        ``vector`` is the first byte supplied during interrupt acknowledge.
        For IM 0 prefix instructions, ``vector_bytes`` supplies subsequent
        opcode/prefix bytes that are also fetched during interrupt-acknowledge
        M-cycles.  Operands after the final opcode are fetched from memory at
        the pre-interrupt PC.
        """
        self.pending_int = True
        self.int_vector = None if vector is None else vector & 0xFF
        self.int_vector_bytes = (
            [] if vector_bytes is None else [int(v) & 0xFF for v in vector_bytes]
        )

    def request_bus(self) -> None:
        """Assert BUSREQ; BUSACK is entered at the next machine-cycle boundary."""
        self.busreq = True

    def release_bus(self) -> None:
        """Deassert BUSREQ; bus ownership returns on the next CPU clock boundary.

        BUSACK intentionally remains asserted until ``step()`` or
        ``step_timed()`` reaches that boundary.  This models the external
        bus-master interval rather than making BUSACK disappear
        asynchronously when the host releases BUSREQ.
        """
        self.busreq = False

    def set_wait_states(self, count: int) -> None:
        if count < 0:
            raise ValueError("WAIT states must not be negative")
        self.wait_states = count

    def set_busreq_sampler(self, sampler: Callable[[int, int], bool] | None) -> None:
        """Set a BUSREQ sampler.

        The callback receives ``(machine_cycle, final_tstate)``.  The resumable
        implementation samples each completed machine cycle of supported
        unprefixed indirect/absolute stores and ED absolute register-pair stores
        when installed and no callback-driven WAIT sampler is active.
        Other instructions retain
        instruction-boundary sampling until their execution paths are made
        resumable.  The callback itself is not serialized.
        """
        self._busreq_sampler = sampler

    def set_wait_sampler(self, sampler: Callable[[str, int, int], bool] | None) -> None:
        """Set an external WAIT sampler used at T2 and each Tw boundary.

        The callback receives ``(cycle_kind, machine_cycle, tstate)`` and is
        sampled at T2 and then at each inserted Tw state.  Returning ``True``
        keeps WAIT active for the following T-state; returning ``False`` ends
        the wait sequence and permits T3.  This models the Z80's clock-edge
        sampling without serializing a Python callback as CPU state.
        """
        self._wait_sampler = sampler

    def _step_resumable_store(self) -> int:
        """Advance bus cycles of supported resumable memory-store instructions."""
        state = self._resumable_instruction
        if state is None:
            first = self._peek(self.pc)
            if first in (
                0x02, 0x0A, 0x12, 0x1A, 0x22, 0x2A, 0x32, 0x36, 0x3A,
                0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E, 0xC1, 0xD1, 0xE1, 0xF1,
            ) or (0x70 <= first <= 0x77 and first != 0x76):
                prefix, opcode = 0, first
            elif first in (0xDD, 0xFD) and self._peek((self.pc + 1) & 0xFFFF) in (
                0x22, 0x2A, 0xE1
            ):
                prefix, opcode = first, self._peek((self.pc + 1) & 0xFFFF)
            elif first == 0xED and self._peek((self.pc + 1) & 0xFFFF) in (
                0x43, 0x4B, 0x53, 0x5B, 0x63, 0x6B, 0x73, 0x7B
            ):
                prefix, opcode = 0xED, self._peek((self.pc + 1) & 0xFFFF)
            else:
                raise RuntimeError("unsupported resumable Z80 store opcode")
            state = {
                "prefix": prefix,
                "opcode": opcode,
                "stage": 0,
                "cycle": 0,
                "low": 0,
                "high": 0,
            }
            self._resumable_instruction = state
            self._q_modified = False
            self._ld_a_ir_executed = False

        prefix = state.get("prefix", 0)
        opcode = state["opcode"]
        if prefix in (0xED, 0xDD, 0xFD):
            final_stage = 4 if opcode == 0xE1 else 6
        elif opcode in (
            0x02, 0x0A, 0x12, 0x1A, 0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E
        ) or (0x70 <= opcode <= 0x77 and opcode != 0x76):
            final_stage = 2
        elif opcode in (0x36, 0xC1, 0xD1, 0xE1, 0xF1):
            final_stage = 3
        else:
            final_stage = 4 if opcode in (0x32, 0x3A) else 5
        elapsed = 0
        while state["stage"] < final_stage:
            stage = state["stage"]
            if prefix in (0xED, 0xDD, 0xFD):
                if stage == 0:
                    fetched = self._fetch(opcode=True)
                    if fetched != prefix:
                        raise RuntimeError("resumable Z80 prefix stream changed")
                    base_tstates = 4
                elif stage == 1:
                    fetched = self._fetch(opcode=True)
                    if fetched != opcode:
                        raise RuntimeError("resumable Z80 instruction stream changed")
                    if opcode == 0xE1:
                        state["target"] = self.sp
                    base_tstates = 4
                elif opcode == 0xE1 and stage == 2:
                    state["data_low"] = self._read(state["target"])
                    base_tstates = 3
                elif opcode == 0xE1:
                    hi = self._read((state["target"] + 1) & 0xFFFF)
                    self.sp = (state["target"] + 2) & 0xFFFF
                    val = (hi << 8) | state["data_low"]
                    setattr(self, "ix" if prefix == 0xDD else "iy", val)
                    base_tstates = 3
                elif stage == 2:
                    state["low"] = self._fetch()
                    base_tstates = 3
                elif stage == 3:
                    state["high"] = self._fetch()
                    state["target"] = state["low"] | (state["high"] << 8)
                    if opcode in (0x22, 0x43, 0x53, 0x63, 0x73):
                        if prefix in (0xDD, 0xFD):
                            pair = self.ix if prefix == 0xDD else self.iy
                        else:
                            pair = {
                                0x43: (self.b << 8) | self.c,
                                0x53: (self.d << 8) | self.e,
                                0x63: self._hl(),
                                0x73: self.sp,
                            }[opcode]
                        state["data_low"] = pair & 0xFF
                        state["data_high"] = pair >> 8
                    base_tstates = 3
                elif stage == 4:
                    if opcode in (0x2A, 0x4B, 0x5B, 0x6B, 0x7B):
                        state["data_low"] = self._read(state["target"])
                    else:
                        self._write(state["target"], state["data_low"])
                    base_tstates = 3
                else:
                    if opcode in (0x2A, 0x4B, 0x5B, 0x6B, 0x7B):
                        hi = self._read((state["target"] + 1) & 0xFFFF)
                        val = (hi << 8) | state["data_low"]
                        if prefix == 0xDD:
                            self.ix = val
                        elif prefix == 0xFD:
                            self.iy = val
                        elif opcode == 0x4B:
                            self.b, self.c = hi, state["data_low"]
                        elif opcode == 0x5B:
                            self.d, self.e = hi, state["data_low"]
                        elif opcode == 0x6B:
                            self._set_hl(val)
                        else:
                            self.sp = val
                    else:
                        self._write((state["target"] + 1) & 0xFFFF, state["data_high"])
                    self._set_wz((state["target"] + 1) & 0xFFFF)
                    base_tstates = 3
            else:
                if stage == 0:
                    fetched = self._fetch(opcode=True)
                    if fetched != opcode:
                        raise RuntimeError("resumable Z80 instruction stream changed")
                    if opcode in (0x02, 0x0A, 0x12, 0x1A):
                        state["target"] = (self.b << 8) | self.c if opcode in (0x02, 0x0A) else (
                            (self.d << 8) | self.e
                        )
                        if opcode in (0x02, 0x12):
                            state["data"] = self.a
                    elif opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E):
                        state["target"] = self._hl()
                    elif opcode in (0xC1, 0xD1, 0xE1, 0xF1):
                        state["target"] = self.sp
                    elif 0x70 <= opcode <= 0x77:
                        state["target"] = self._hl()
                        state["data"] = self._rget(opcode & 7)
                    base_tstates = 4
                elif opcode in (0x0A, 0x1A):
                    self.a = self._read(state["target"])
                    self._set_wz((state["target"] + 1) & 0xFFFF)
                    base_tstates = 3
                elif opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E):
                    self._rset((opcode >> 3) & 7, self._read(state["target"]))
                    base_tstates = 3
                elif opcode in (0xC1, 0xD1, 0xE1, 0xF1) and stage == 1:
                    state["data_low"] = self._read(state["target"])
                    base_tstates = 3
                elif opcode in (0xC1, 0xD1, 0xE1, 0xF1):
                    hi = self._read((state["target"] + 1) & 0xFFFF)
                    self.sp = (state["target"] + 2) & 0xFFFF
                    lo = state["data_low"]
                    if opcode == 0xC1:
                        self.b, self.c = hi, lo
                    elif opcode == 0xD1:
                        self.d, self.e = hi, lo
                    elif opcode == 0xE1:
                        self._set_hl((hi << 8) | lo)
                    else:
                        self.a = hi
                        self._set_f(lo)
                    base_tstates = 3
                elif opcode in (0x02, 0x12) or (0x70 <= opcode <= 0x77):
                    self._write(state["target"], state["data"])
                    if opcode in (0x02, 0x12):
                        low_register = self.c if opcode == 0x02 else self.e
                        self._set_wz((self.a << 8) | ((low_register + 1) & 0xFF))
                    base_tstates = 3
                elif opcode == 0x36 and stage == 1:
                    state["data"] = self._fetch()
                    state["target"] = self._hl()
                    base_tstates = 3
                elif opcode == 0x36:
                    self._write(state["target"], state["data"])
                    base_tstates = 3
                elif stage == 1:
                    state["low"] = self._fetch()
                    base_tstates = 3
                elif stage == 2:
                    state["high"] = self._fetch()
                    state["target"] = state["low"] | (state["high"] << 8)
                    if opcode == 0x32:
                        state["data"] = self.a
                    elif opcode == 0x22:
                        state["data_low"] = self.l
                        state["data_high"] = self.h
                    base_tstates = 3
                elif opcode == 0x3A:
                    self.a = self._read(state["target"])
                    self._set_wz((state["target"] + 1) & 0xFFFF)
                    base_tstates = 3
                elif opcode == 0x32:
                    self._write(state["target"], state["data"])
                    self._set_wz((state["data"] << 8) | ((state["target"] + 1) & 0xFF))
                    base_tstates = 3
                elif stage == 3:
                    if opcode == 0x2A:
                        state["data_low"] = self._read(state["target"])
                    else:
                        self._write(state["target"], state["data_low"])
                    base_tstates = 3
                else:
                    if opcode == 0x2A:
                        hi = self._read((state["target"] + 1) & 0xFFFF)
                        self._set_hl((hi << 8) | state["data_low"])
                    else:
                        self._write((state["target"] + 1) & 0xFFFF, state["data_high"])
                    self._set_wz((state["target"] + 1) & 0xFFFF)
                    base_tstates = 3

            state["stage"] += 1
            state["cycle"] += 1
            if self._wait_sampler is not None:
                kind = self._timing_events[-1]["kind"]
                sampled_wait = 0
                sample_t = 2
                while self._wait_sampler(kind, state["cycle"], sample_t):
                    sampled_wait += 1
                    sample_t += 1
                self._timing_events[-1]["sampled_wait"] = sampled_wait
                cycle_tstates = base_tstates + sampled_wait
            else:
                cycle_tstates = base_tstates + self.wait_states
            elapsed += cycle_tstates
            if self._busreq_sampler is not None and self._busreq_sampler(
                state["cycle"], cycle_tstates
            ):
                if state["stage"] == final_stage:
                    self._resumable_instruction = None
                self.busreq = True
                self.busack = True
                self._timing_events.append({"kind": "busack", "address": None, "data": None})
                self._busreq_sampled_during_step = True
                return elapsed

        self._resumable_instruction = None
        self.q = self.f if self._q_modified else 0
        self.busack = False
        self._busreq_sampled_during_step = True
        return elapsed

    def step(self) -> int:
        self._timing_events = []
        self._busreq_sampled_during_step = False
        if self.busreq and not self.halted:
            self.busack = True
            self._timing_events.append({"kind": "busack", "address": None, "data": None})
            return 0
        if self._resumable_instruction is not None:
            self.busack = False
            return self._step_resumable_store()
        if (
            self._busreq_sampler is not None
            and not self.halted
            and not self.pending_nmi
            and not (self.pending_int and self.iff1 and self.ei_delay == 0 and self.int_delay == 0)
            and (
                self._peek(self.pc) in (
                    0x02, 0x0A, 0x12, 0x1A, 0x22, 0x2A, 0x32, 0x36, 0x3A,
                    0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E, 0xC1, 0xD1, 0xE1, 0xF1,
                )
                or (
                    0x70 <= self._peek(self.pc) <= 0x77
                    and self._peek(self.pc) != 0x76
                )
                or (
                    self._peek(self.pc) in (0xDD, 0xFD)
                    and self._peek((self.pc + 1) & 0xFFFF) in (0x22, 0x2A, 0xE1)
                )
                or (
                    self._peek(self.pc) == 0xED
                    and self._peek((self.pc + 1) & 0xFFFF)
                    in (0x43, 0x4B, 0x53, 0x5B, 0x63, 0x6B, 0x73, 0x7B)
                )
            )
        ):
            self.busack = False
            return self._step_resumable_store()
        self.busack = False
        if self.halted:
            self.q = 0
            self._timing_events.append(
                {
                    "kind": "halt_refresh",
                    "address": self.pc,
                    "data": None,
                    "refresh_address": ((self.i << 8) | ((self.r & 0x80) | ((self.r + 1) & 0x7F)))
                    & 0xFFFF,
                }
            )
            self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
            # Interrupt inputs are sampled at the rising edge of HALT M1 T4.
            # The acknowledge cycle begins on the following clock boundary.
            if not self.busreq and (
                self.pending_nmi
                or (self.pending_int and self.iff1 and self.ei_delay == 0 and self.int_delay == 0)
            ):
                self.halted = False
            # BUSREQ is sampled at the rising edge of the final HALT M1
            # T-state.  A direct request therefore cannot skip this refresh
            # cycle; bus ownership changes on the following clock boundary.
            if self.busreq:
                self.busack = True
                self._timing_events.append({"kind": "busack", "address": None, "data": None})
            return 4
        if self.pending_nmi and self.nmi_delay == 0:
            self.q = 0
            self.pending_nmi = False
            self.iff1 = False
            self.nmi_delay = 1
            self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
            self._timing_events.append(
                {
                    "kind": "nmi_ack",
                    "address": self.pc,
                    "data": None,
                    "refresh_address": ((self.i << 8) | self.r) & 0xFFFF,
                }
            )
            self._push(self.pc)
            self.pc = 0x0066
            self._set_wz(self.pc)
            return 11
        if self.pending_int and self.iff1 and self.ei_delay == 0 and self.int_delay == 0:
            self.q = 0
            self.pending_int = False
            self.iff1 = self.iff2 = False
            self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
            if self.im == 0:
                opcode = 0xFF if self.int_vector is None else self.int_vector
                self.int_vector = None
                self._timing_events.append(
                    {
                        "kind": "int_ack",
                        "address": self.pc,
                        "data": opcode,
                        "refresh_address": ((self.i << 8) | self.r) & 0xFFFF,
                    }
                )
                self._im0_active = True
                self._im0_operand_pc = self.pc
                try:
                    self.q = 0
                    self._q_modified = False
                    self._execute(opcode)
                    self.q = self.f if self._q_modified else 0
                finally:
                    self._im0_active = False
                    self.int_vector_bytes = []
                return self._timing_event_tstates()
            self._timing_events.append(
                {
                    "kind": "int_ack",
                    "address": self.pc,
                    "data": None,
                    "refresh_address": ((self.i << 8) | self.r) & 0xFFFF,
                }
            )
            self._push(self.pc)
            if self.im == 2:
                # In IM 2 the interrupting device supplies the low vector byte
                # on the acknowledge bus.  If no explicit byte was supplied
                # by the model, retain the conventional 0xFF default.
                vector_byte = 0xFF if self.int_vector is None else self.int_vector
                self.int_vector = None
                vector = ((self.i << 8) | vector_byte) & 0xFFFF
                lo = self._read(vector)
                hi = self._read((vector + 1) & 0xFFFF)
                self.pc = lo | (hi << 8)
            else:
                self.pc = 0x0038
                self._set_wz(self.pc)
            if self.im == 2:
                self._set_wz(self.pc)
            return 13 if self.im != 2 else 19
        # EI inhibits maskable interrupt acceptance for the instruction
        # immediately following EI.  The delay must be consumed *after* that
        # instruction executes, not before its interrupt-acceptance test.
        # Preserve a newly executed EI delay as well, so consecutive EI
        # instructions continue to protect the following instruction.
        prior_ei_delay = self.ei_delay
        prior_int_delay = self.int_delay
        prior_nmi_delay = self.nmi_delay
        op = self._fetch(opcode=True)
        self._q_modified = False
        self._ld_a_ir_executed = False
        prior_iff1 = self.iff1
        result = self._execute(op)
        # NMOS Z80 quirk: if a maskable interrupt is accepted at the end of
        # LD A,I or LD A,R, the interrupt acceptance clears IFF2 before the
        # instruction's IFF2-to-P/V transfer completes.  The resulting P/V
        # flag is therefore cleared.  Model the interrupt arriving during the
        # instruction as a pending INT observed after its execution; the actual
        # interrupt acknowledge still occurs at the next instruction boundary.
        if self._ld_a_ir_executed and (
            self.pending_int and prior_iff1 and prior_ei_delay == 0 and prior_int_delay == 0
        ):
            self.f &= ~0x04
            self._q_modified = True
        self.q = self.f if self._q_modified else 0
        if prior_ei_delay and op != 0xFB and self.ei_delay == prior_ei_delay:
            self.ei_delay -= 1
        if prior_int_delay and self.int_delay == prior_int_delay:
            self.int_delay -= 1
        if prior_nmi_delay and self.nmi_delay == prior_nmi_delay:
            self.nmi_delay -= 1
        return result

    def step_timed(self) -> tuple[Z80TimingEvent, ...]:
        """Execute or resume an instruction and expose M-cycle/T-state timing.

        WAIT is inserted on external memory/I/O cycles. BUSREQ is honored at
        completed M-cycle boundaries for the supported resumable store subset;
        other instructions retain instruction-boundary BUSACK behavior.
        """
        total = self.step()
        events: list[Z80TimingEvent] = []
        tstates: list[Z80TState] = []
        used = 0
        for cycle, item in enumerate(self._timing_events, 1):
            kind = item["kind"]
            if kind == "busack":
                events.append(Z80TimingEvent(cycle, kind, 0, None, None, ("BUSACK",)))
                tstates.append(Z80TState(cycle, 1, (), False, None, None, True))
                continue
            if kind in ("opcode_fetch", "int_ack", "nmi_ack", "halt_refresh"):
                if kind == "opcode_fetch":
                    base, signals = 4, ("M1", "MREQ", "RD", "RFSH")
                    phases = (("M1", "MREQ"), ("M1", "MREQ", "RD"), ("RFSH",), ("MREQ", "RFSH"))
                elif kind == "int_ack":
                    # The interrupt acknowledge is a special M1 cycle.  M1
                    # begins in T1; IORQ becomes active for the acknowledge
                    # interval in T2 and remains active through the two
                    # mandatory waits.  The cycle ends with the refresh part
                    # of M1, where MREQ is active and IORQ is released.
                    #
                    # The published waveform labels the two automatic waits
                    # as Tw*.  The timing-event model represents the complete
                    # seven-clock acknowledge interval while preserving those
                    # two mandatory waits and any externally requested waits.
                    base, signals = 7, ("M1", "IORQ")
                    phases = (
                        ("M1",),
                        ("M1", "IORQ"),
                        ("M1", "IORQ"),
                        ("M1", "IORQ"),
                        ("M1", "IORQ"),
                        ("M1", "IORQ"),
                        ("M1", "MREQ", "RFSH"),
                    )
                elif kind == "nmi_ack":
                    # NMI is a 5T dummy M1 cycle.  The Zilog timing diagram
                    # shows M1/MREQ during T1, RD added during T2, M1 ending
                    # at T3 while the refresh phase begins, and the refresh
                    # portion continuing through T4.  The final T state keeps
                    # the refresh address/control interval active; the data
                    # bus contents are ignored.
                    base, signals = 5, ("M1", "MREQ", "RD", "RFSH")
                    phases = (
                        ("M1", "MREQ"),
                        ("M1", "MREQ", "RD"),
                        ("MREQ", "RD", "RFSH"),
                        ("MREQ", "RFSH"),
                        ("MREQ",),
                    )
                else:
                    base, signals = 4, ("M1", "MREQ", "RD", "RFSH", "HALT")
                    phases = (
                        ("M1", "MREQ", "HALT"),
                        ("M1", "MREQ", "RD", "HALT"),
                        ("RFSH", "HALT"),
                        ("MREQ", "RFSH", "HALT"),
                    )
            elif kind == "memory_read":
                base, signals = 3, ("MREQ", "RD")
                phases = (("MREQ",), ("MREQ", "RD"), ("MREQ", "RD"))
            elif kind == "memory_write":
                base, signals = 3, ("MREQ", "WR")
                phases = (("MREQ",), ("MREQ", "WR"), ("MREQ", "WR"))
            elif kind == "io_read":
                base, signals = 4, ("IORQ", "RD")
                phases = ((), ("IORQ", "RD"), ("IORQ", "RD"), ("IORQ", "RD"))
            else:
                base, signals = 4, ("IORQ", "WR")
                phases = ((), ("IORQ", "WR"), ("IORQ", "WR"), ("IORQ", "WR"))
            external_cycle = kind in (
                "opcode_fetch",
                "memory_read",
                "memory_write",
                "io_read",
                "io_write",
                "int_ack",
                "nmi_ack",
                "halt_refresh",
            )
            if kind == "int_ack":
                # The Z80 interrupt acknowledge cycle already contains two
                # mandatory wait states.  External WAIT may extend the cycle,
                # but must never replace those mandatory waits.
                mandatory_wait = 2
                extra_wait = self.wait_states
                sampled_wait = 0
                if self._wait_sampler is not None:
                    # The acknowledge cycle has two CPU-generated Tw* states.
                    # WAIT is observable at T2 and during those automatic
                    # waits, but an asserted WAIT extends the cycle only after
                    # the automatic waits have completed.  Once an additional
                    # Tw is inserted, each subsequent Tw is sampled again.
                    self._wait_sampler(kind, cycle, 2)
                    self._wait_sampler(kind, cycle, 3)
                    last_active = self._wait_sampler(kind, cycle, 4)
                    sample_t = 5
                    while last_active:
                        sampled_wait += 1
                        last_active = self._wait_sampler(kind, cycle, sample_t)
                        sample_t += 1
                wait = extra_wait + sampled_wait
                wait_flags = [True] * wait
            elif "sampled_wait" in item:
                wait = int(item["sampled_wait"])
                wait_flags = [True] * wait
            elif external_cycle and self._wait_sampler is not None:
                wait_flags = []
                wait = 0
                # I/O cycles contain one automatic wait state.  WAIT is
                # sampled during that state as well as at the preceding T2
                # boundary; an I/O device may therefore assert WAIT after
                # IORQ has become active.
                if kind in ("io_read", "io_write"):
                    # I/O has one CPU-generated TWA state.  WAIT may be
                    # sampled at T2 and during TWA, but only an asserted WAIT
                    # during TWA causes an additional external Tw state.
                    self._wait_sampler(kind, cycle, 2)
                    active_during_auto_wait = self._wait_sampler(kind, cycle, 3)
                    if active_during_auto_wait:
                        wait_flags.append(True)
                        wait = 1
                        sample_t = 4
                        while self._wait_sampler(kind, cycle, sample_t):
                            wait_flags.append(True)
                            wait += 1
                            sample_t += 1
                else:
                    sample_t = 2
                    while self._wait_sampler(kind, cycle, sample_t):
                        wait_flags.append(True)
                        wait += 1
                        sample_t += 1
            else:
                wait = self.wait_states if external_cycle else 0
                wait_flags = [True] * wait
            if kind == "int_ack":
                # The nominal 7T acknowledge cycle includes two CPU-generated
                # Tw states.  Those are intrinsic to the acknowledge operation,
                # not externally inserted WAIT states.
                length = base + extra_wait + sampled_wait
            else:
                length = base + wait
            intrinsic_event_tstates = 2 if kind == "int_ack" else (1 if kind == "nmi_ack" else 0)
            external_wait_states = length - base if kind == "int_ack" else wait
            events.append(
                Z80TimingEvent(
                    cycle,
                    kind,
                    length,
                    item["address"],
                    item["data"],
                    signals,
                    item.get("refresh_address"),
                    external_wait_states,
                    intrinsic_event_tstates,
                )
            )
            # WAIT is sampled at the falling edge of T2 and every subsequent
            # Tw.  A sampled active WAIT inserts Tw before T3 while the bus
            # strobes remain asserted.  Interrupt acknowledge is special: its
            # two mandatory waits are part of the nominal 7T cycle, and any
            # externally requested waits are added after those mandatory waits.
            if kind in ("opcode_fetch", "halt_refresh"):
                # M1 fetches, including the repeated M1 cycles generated by
                # HALT, are stretchable by WAIT. WAIT is sampled
                # at T2 and each subsequent Tw; the refresh T3/T4 portion
                # begins only after the wait sequence has ended.
                extra_wait = length - base
                for t in range(1, length + 1):
                    halt = kind == "halt_refresh"
                    if t == 1:
                        phase_signals = ("M1", "MREQ", "HALT") if halt else ("M1", "MREQ")
                        is_wait = False
                    elif t == 2:
                        phase_signals = (
                            ("M1", "MREQ", "RD", "HALT") if halt else ("M1", "MREQ", "RD")
                        )
                        is_wait = False
                    elif t <= 2 + extra_wait:
                        phase_signals = (
                            ("M1", "MREQ", "RD", "HALT") if halt else ("M1", "MREQ", "RD")
                        )
                        is_wait = True
                    elif t == 3 + extra_wait:
                        phase_signals = ("RFSH", "HALT") if halt else ("RFSH",)
                        is_wait = False
                    else:
                        phase_signals = ("MREQ", "RFSH", "HALT") if halt else ("MREQ", "RFSH")
                        is_wait = False
                    t_address = (
                        item.get("refresh_address") if "RFSH" in phase_signals else item["address"]
                    )
                    tstates.append(
                        Z80TState(cycle, t, phase_signals, is_wait, t_address, item["data"])
                    )
            elif kind == "nmi_ack":
                # NMI acknowledge follows the memory-read WAIT model.  A
                # sampled WAIT after T2 inserts Tw states before the refresh
                # portion of the five-clock acknowledge cycle.
                extra_wait = length - base
                for t in range(1, length + 1):
                    if t == 1:
                        phase_signals, is_wait, is_internal = ("M1", "MREQ"), False, False
                    elif t == 2:
                        phase_signals, is_wait, is_internal = ("M1", "MREQ", "RD"), False, False
                    elif t <= 2 + extra_wait:
                        phase_signals, is_wait, is_internal = ("M1", "MREQ", "RD"), True, False
                    elif t == 3 + extra_wait:
                        phase_signals, is_wait, is_internal = ("MREQ", "RD", "RFSH"), False, False
                    elif t == 4 + extra_wait:
                        phase_signals, is_wait, is_internal = ("MREQ", "RFSH"), False, False
                    else:
                        # NMI acknowledgement contains one CPU-generated
                        # clock beyond the normal four-clock M1/refresh
                        # sequence.  It is not an externally inserted WAIT.
                        phase_signals, is_wait, is_internal = ("MREQ",), False, True
                    t_address = (
                        item.get("refresh_address") if "RFSH" in phase_signals else item["address"]
                    )
                    tstates.append(
                        Z80TState(
                            cycle,
                            t,
                            phase_signals,
                            is_wait,
                            t_address,
                            item["data"],
                            False,
                            is_internal,
                        )
                    )
            elif kind == "int_ack":
                extra_wait = length - base
                mandatory_wait = 2
                wait_count = extra_wait
                for t in range(1, length + 1):
                    if t == length:
                        phase_signals, is_wait, is_internal = ("M1", "MREQ", "RFSH"), False, False
                    elif t == 1:
                        phase_signals, is_wait, is_internal = ("M1",), False, False
                    elif 2 < t <= 2 + mandatory_wait:
                        phase_signals, is_wait, is_internal = ("M1", "IORQ"), False, True
                    elif 2 + mandatory_wait < t <= 2 + mandatory_wait + wait_count:
                        phase_signals, is_wait, is_internal = ("M1", "IORQ"), True, False
                    else:
                        phase_signals, is_wait, is_internal = ("M1", "IORQ"), False, False
                    t_address = (
                        item.get("refresh_address") if "RFSH" in phase_signals else item["address"]
                    )
                    tstates.append(
                        Z80TState(
                            cycle,
                            t,
                            phase_signals,
                            is_wait,
                            t_address,
                            item["data"],
                            False,
                            is_internal,
                        )
                    )
            else:
                for t in range(1, length + 1):
                    if not external_cycle:
                        phase_signals, is_wait = phases[min(t - 1, len(phases) - 1)], False
                    elif t == 1:
                        phase_signals, is_wait = phases[0], False
                    elif t == 2:
                        phase_signals, is_wait = phases[1], False
                    elif t <= 2 + wait:
                        phase_signals, is_wait = phases[1], wait_flags[t - 3]
                    else:
                        phase_signals, is_wait = phases[2], False
                    t_address = (
                        item.get("refresh_address") if "RFSH" in phase_signals else item["address"]
                    )
                    tstates.append(
                        Z80TState(cycle, t, phase_signals, is_wait, t_address, item["data"])
                    )
            used += length
        internal = total - used
        if internal < 0:
            # WAIT belongs to the bus cycle, so a nominal instruction total may
            # be exceeded here.  The functional step total remains authoritative.
            internal = 0
        if internal:
            cycle = len(events) + 1
            events.append(Z80TimingEvent(cycle, "internal", internal))
            for t in range(1, internal + 1):
                tstates.append(Z80TState(cycle, t))
        if not self._busreq_sampled_during_step:
            events, tstates = self._refine_instruction_timing(events, tstates)
        if (
            self._busreq_sampler is not None
            and not self.busreq
            and not self._busreq_sampled_during_step
        ):
            # Functional execution is atomic at instruction granularity: all
            # memory/I/O side effects have already occurred before this timing
            # trace is assembled.  Do not truncate it at an apparent internal
            # machine-cycle boundary; doing so would lose the remaining bus
            # cycles while leaving their architectural effects committed.
            # Sample once at the instruction boundary and place BUSACK after
            # the complete trace.  True mid-instruction BUSREQ requires a
            # resumable micro-operation executor and is intentionally deferred.
            bus_cycles = [event for event in events if event.kind not in ("busack", "internal")]
            if bus_cycles and self._busreq_sampler(len(bus_cycles), bus_cycles[-1].tstates):
                self.busreq = True
                self.busack = True
                cycle = len(events) + 1
                events.append(Z80TimingEvent(cycle, "busack", 0, None, None, ("BUSACK",)))
                tstates.append(Z80TState(cycle, 1, (), False, None, None, True))
        elapsed = sum(e.tstates for e in events)
        self.timing_tstates += elapsed
        self.timing_mcycles = len(events)
        self._last_timing = tuple(events)
        self._last_tstates = tuple(tstates)
        return self._last_timing

    def _refine_instruction_timing(
        self, events: list[Z80TimingEvent], tstates: list[Z80TState]
    ) -> tuple[list[Z80TimingEvent], list[Z80TState]]:
        """Apply declarative fixed profiles and explicit runtime branch profiles.

        The lookup tables own every fixed base, DD/FD, CB, ED and DDCB/FDCB
        profile.  Only conditional control flow and block-repeat outcomes are
        selected from execution state here.
        """
        fetches = [event for event in events if event.kind == "opcode_fetch"]
        if not fetches:
            return events, tstates
        opcodes = [event.data for event in fetches]
        if any(opcode is None for opcode in opcodes):
            return events, tstates
        opcodes = [int(opcode) for opcode in opcodes if opcode is not None]
        first = opcodes[0]
        profile: list[tuple[str, int]] | None = None
        ignored_index_prefixes = 0

        # DD/FD prefixes are last-prefix-wins.  Each ignored prefix still has
        # its own M1 cycle; the table profile contains the final effective one.
        index_prefix_count = 0
        while index_prefix_count < len(opcodes) and opcodes[index_prefix_count] in (0xDD, 0xFD):
            index_prefix_count += 1

        if index_prefix_count:
            ignored_index_prefixes = index_prefix_count - 1
            final_prefix = opcodes[index_prefix_count - 1]
            next_opcode = opcodes[index_prefix_count] if index_prefix_count < len(opcodes) else None

            if next_opcode == 0xCB:
                reads = [event for event in events if event.kind == "memory_read"]
                if len(reads) >= 2 and reads[1].data is not None:
                    indexed_opcode = reads[1].data & 0xFF
                    profile = list(_Z80_INDEXED_CB_TIMING_PROFILES[(final_prefix, indexed_opcode)])
            elif next_opcode == 0xED and index_prefix_count + 1 < len(opcodes):
                ed_opcode = opcodes[index_prefix_count + 1]
                profile = self._z80_ed_runtime_profile(events, ed_opcode)
                if profile is None:
                    fixed = _Z80_PREFIXED_TIMING_PROFILES.get((0xED, ed_opcode))
                    if fixed is not None:
                        profile = list(fixed)
                if profile is not None:
                    profile = [("opcode_fetch", 4)] * index_prefix_count + profile
                    ignored_index_prefixes = 0
            elif next_opcode is not None:
                fixed = _Z80_PREFIXED_TIMING_PROFILES.get((final_prefix, next_opcode))
                if fixed is not None:
                    profile = list(fixed)
                else:
                    profile = self._z80_runtime_base_profile(events, next_opcode)
                    if profile is not None:
                        profile = [("opcode_fetch", 4)] * index_prefix_count + profile
                        ignored_index_prefixes = 0

            if profile is not None and ignored_index_prefixes:
                # The selected fixed profile includes the final effective
                # index-prefix M1; earlier DD/FD prefixes each add another M1.
                profile = [("opcode_fetch", 4)] * ignored_index_prefixes + profile

        elif first == 0xED and len(opcodes) >= 2:
            ed_opcode = opcodes[1]
            profile = self._z80_ed_runtime_profile(events, ed_opcode)
            if profile is None:
                fixed = _Z80_PREFIXED_TIMING_PROFILES.get((0xED, ed_opcode))
                if fixed is not None:
                    profile = list(fixed)
        elif first == 0xCB and len(opcodes) >= 2:
            fixed = _Z80_PREFIXED_TIMING_PROFILES.get((0xCB, opcodes[1]))
            if fixed is not None:
                profile = list(fixed)
        elif len(opcodes) == 1:
            fixed = _Z80_FIXED_BASE_TIMING_PROFILES.get((None, first))
            if fixed is not None:
                profile = list(fixed)
            else:
                profile = self._z80_runtime_base_profile(events, first)

        if profile is None:
            return events, tstates
        return self._apply_timing_profile(events, profile)

    def _z80_runtime_base_profile(
        self, events: list[Z80TimingEvent], opcode: int
    ) -> list[tuple[str, int]] | None:
        """Return only profiles whose length depends on the executed outcome."""
        conditional_calls = (0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC)
        conditional_returns = (0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8)
        relative_branches = (0x18, 0x20, 0x28, 0x30, 0x38)

        if opcode in conditional_calls:
            taken = sum(event.kind == "memory_write" for event in events) == 2
            if taken:
                return [
                    ("opcode_fetch", 4),
                    ("memory_read", 3),
                    ("memory_read", 4),
                    ("memory_write", 3),
                    ("memory_write", 3),
                ]
            return [("opcode_fetch", 4), ("memory_read", 3), ("memory_read", 3)]
        if opcode in conditional_returns:
            taken = sum(event.kind == "memory_read" for event in events) == 2
            profile = [("opcode_fetch", 4), ("internal", 1)]
            if taken:
                profile.extend([("memory_read", 3), ("memory_read", 3)])
            return profile
        if opcode in relative_branches:
            profile = [("opcode_fetch", 4), ("memory_read", 3)]
            if opcode == 0x18 or self._branch_was_taken(events):
                profile.append(("internal", 5))
            return profile
        if opcode == 0x10:
            profile = [("opcode_fetch", 5), ("memory_read", 3)]
            if self.b != 0:
                profile.append(("internal", 5))
            return profile
        return None

    def _z80_ed_runtime_profile(
        self, events: list[Z80TimingEvent], opcode: int
    ) -> list[tuple[str, int]] | None:
        """Return the ED block-operation profile selected by repeat state."""
        if opcode not in (
            0xA0, 0xA1, 0xA2, 0xA3, 0xA8, 0xA9, 0xAA, 0xAB,
            0xB0, 0xB1, 0xB2, 0xB3, 0xB8, 0xB9, 0xBA, 0xBB,
        ):
            return None

        ed_fetch = next(
            (event for event in events if event.kind == "opcode_fetch" and event.data == 0xED),
            None,
        )
        repeat = opcode in (0xB0, 0xB1, 0xB2, 0xB3, 0xB8, 0xB9, 0xBA, 0xBB)
        repeat = repeat and ed_fetch is not None and self.pc == (ed_fetch.address or 0)

        if opcode in (0xA0, 0xA8, 0xB0, 0xB8):
            profile = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("memory_write", 5),
            ]
        elif opcode in (0xA1, 0xA9, 0xB1, 0xB9):
            profile = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("memory_read", 3),
                ("internal", 5),
            ]
        elif opcode in (0xA2, 0xAA, 0xB2, 0xBA):
            profile = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("internal", 1),
                ("io_read", 4),
                ("memory_write", 3),
            ]
        else:
            profile = [
                ("opcode_fetch", 4),
                ("opcode_fetch", 4),
                ("internal", 1),
                ("memory_read", 3),
                ("io_write", 4),
            ]
        if repeat:
            profile.append(("internal", 5))
        return profile

    @staticmethod
    def _apply_timing_profile(
        events: list[Z80TimingEvent], profile: list[tuple[str, int]]
    ) -> tuple[list[Z80TimingEvent], list[Z80TState]]:
        external = [event for event in events if event.kind != "internal"]
        external_index = 0
        refined: list[Z80TimingEvent] = []
        nominal = {
            "opcode_fetch": 4,
            "memory_read": 3,
            "memory_write": 3,
            "io_read": 4,
            "io_write": 4,
            "int_ack": 7,
            "nmi_ack": 5,
            "halt_refresh": 4,
        }
        for cycle, (kind, length) in enumerate(profile, 1):
            if kind == "internal":
                refined.append(
                    Z80TimingEvent(cycle, kind, length, None, None, ("INTERNAL",), None, 0, length)
                )
                continue
            if external_index >= len(external):
                raise ValueError(
                    "Z80 timing profile expects "
                    f"{kind!r} at profile cycle {cycle}, but the bus-event stream ended"
                )
            item = external[external_index]
            if item.kind != kind:
                raise ValueError(
                    "Z80 timing profile mismatch at profile cycle "
                    f"{cycle}: expected {kind!r}, got {item.kind!r} "
                    f"at external bus-event index {external_index}"
                )
            external_index += 1
            extra_wait = max(0, item.tstates - nominal.get(kind, item.tstates))
            intrinsic = max(0, length - nominal.get(kind, length))
            if kind == "int_ack":
                # Two of the nominal seven T-states are CPU-generated WAIT
                # intervals; only additional externally requested waits count
                # toward wait_states.
                intrinsic = 2
            refined.append(
                Z80TimingEvent(
                    cycle,
                    kind,
                    length + extra_wait,
                    item.address,
                    item.data,
                    item.signals,
                    item.refresh_address,
                    extra_wait,
                    intrinsic,
                )
            )
        if external_index != len(external):
            item = external[external_index]
            raise ValueError(
                "Z80 timing profile left an unconsumed bus event: "
                f"{item.kind!r} at external bus-event index {external_index}"
            )
        return refined, Z80._build_tstates(refined)

    @staticmethod
    def _build_tstates(events: list[Z80TimingEvent]) -> list[Z80TState]:
        out: list[Z80TState] = []
        for cycle, item in enumerate(events, 1):
            if item.kind == "internal":
                out.extend(
                    Z80TState(cycle, t, ("INTERNAL",), False, None, None, False, True)
                    for t in range(1, item.tstates + 1)
                )
                continue
            nominal = {
                "opcode_fetch": 4,
                "memory_read": 3,
                "memory_write": 3,
                "io_read": 4,
                "io_write": 4,
            }.get(item.kind, item.tstates)
            wait_count = item.wait_states
            intrinsic_count = item.intrinsic_tstates
            built: list[tuple[tuple[str, ...], bool, bool]] = []
            if item.kind == "opcode_fetch":
                t1 = ("M1", "MREQ")
                t2 = ("M1", "MREQ", "RD")
                built.extend(((t1, False, False), (t2, False, False)))
                built.extend((t2, True, False) for _ in range(wait_count))
                built.extend([(("RFSH",), False, False), (("MREQ", "RFSH"), False, False)])
                built.extend((("MREQ",), False, True) for _ in range(intrinsic_count))
            elif item.kind in ("memory_read", "memory_write"):
                ctrl = "RD" if item.kind == "memory_read" else "WR"
                t1 = ("MREQ",)
                active = ("MREQ", ctrl)
                built.extend(((t1, False, False), (active, False, False)))
                built.extend((active, True, False) for _ in range(wait_count))
                built.append((active, False, False))
                built.extend((active, False, True) for _ in range(intrinsic_count))
            else:
                ctrl = "RD" if item.kind == "io_read" else "WR"
                t1 = ()
                active = ("IORQ", ctrl)
                built.extend(((t1, False, False), (active, False, False)))
                # The fifth T of an I/O cycle is the CPU-generated TWA state.
                built.extend((active, False, True) for _ in range(intrinsic_count))
                built.extend((active, True, False) for _ in range(wait_count))
                built.extend((active, False, False) for _ in range(max(0, nominal - 2)))
            for t, (phase, is_wait, is_internal) in enumerate(built, 1):
                address = item.refresh_address if "RFSH" in phase else item.address
                out.append(
                    Z80TState(cycle, t, phase, is_wait, address, item.data, False, is_internal)
                )
        return out

    @staticmethod
    def _branch_was_taken(events: list[Z80TimingEvent]) -> bool:
        return (
            len([e for e in events if e.kind == "internal"]) > 0
            or len([e for e in events if e.kind == "memory_write"]) > 0
        )

    @property
    def last_tstates(self) -> tuple[Z80TState, ...]:
        return self._last_tstates

    @property
    def last_timing(self) -> tuple[Z80TimingEvent, ...]:
        return self._last_timing

    def _timing_event_tstates(self) -> int:
        total = 0
        for event in self._timing_events:
            kind = event["kind"]
            if kind in ("opcode_fetch", "memory_read", "memory_write"):
                total += 4 if kind == "opcode_fetch" else 3
            elif kind in ("io_read", "io_write"):
                total += 4
            elif kind == "int_ack":
                total += 7
            elif kind == "nmi_ack":
                total += 5
            elif kind == "halt_refresh":
                total += 4
            elif kind == "internal":
                total += int(event.get("tstates", 0))
        return total

    def _read(self, a: int, kind: str = "memory_read") -> int:
        address = a & 0xFFFF
        value = self.bus.read_program(address) & 0xFF
        self._timing_events.append({"kind": kind, "address": address, "data": value})
        return value

    def _peek(self, a: int) -> int:
        return self.bus.peek_program(a & 0xFFFF) & 0xFF

    def _write(self, a: int, v: int) -> None:
        address = a & 0xFFFF
        value = v & 0xFF
        self.bus.write_program(address, value)
        self._timing_events.append({"kind": "memory_write", "address": address, "data": value})

    def _in(self, p: int) -> int:
        address = p & 0xFFFF
        value = self.bus.read_port(address) & 0xFF
        self._timing_events.append({"kind": "io_read", "address": address, "data": value})
        return value

    def _out(self, p: int, v: int) -> None:
        address = p & 0xFFFF
        value = v & 0xFF
        self.bus.write_port(address, value)
        self._timing_events.append({"kind": "io_write", "address": address, "data": value})

    def _fetch(self, opcode: bool = False, refresh: bool = True) -> int:
        if self._im0_active and opcode:
            if self.int_vector_bytes:
                value = self.int_vector_bytes.pop(0)
            else:
                # A missing supplied prefix byte is not silently converted
                # into a normal opcode fetch: IM 0 requires the interrupting
                # device to supply each prefix through another INTA cycle.
                raise RuntimeError("IM 0 prefix requires another interrupt vector byte")
            self._timing_events.append(
                {"kind": "int_ack", "address": self._im0_operand_pc, "data": value}
            )
            if refresh:
                self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
                self._timing_events[-1]["refresh_address"] = ((self.i << 8) | self.r) & 0xFFFF
            return value
        if self._im0_active:
            address = self._im0_operand_pc & 0xFFFF
            value = self.bus.read_program(address) & 0xFF
            self._timing_events.append({"kind": "memory_read", "address": address, "data": value})
            self._im0_operand_pc = (address + 1) & 0xFFFF
            return value
        v = self._read(self.pc, "opcode_fetch" if opcode else "memory_read")
        self.pc = (self.pc + 1) & 0xFFFF
        if refresh:
            self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
            if opcode:
                self._timing_events[-1]["refresh_address"] = ((self.i << 8) | self.r) & 0xFFFF
        return v

    def _imm8(self) -> int:
        v = self._fetch(refresh=False)
        return v

    def _imm16(self) -> int:
        lo = self._fetch(refresh=False)
        return lo | (self._fetch(refresh=False) << 8)

    def _word(self, a: int) -> int:
        return self._read(a) | (self._read((a + 1) & 0xFFFF) << 8)

    def _push(self, v: int) -> None:
        self.sp = (self.sp - 1) & 0xFFFF
        self._write(self.sp, v >> 8)
        self.sp = (self.sp - 1) & 0xFFFF
        self._write(self.sp, v)

    def _pop(self) -> int:
        lo = self._read(self.sp)
        self.sp = (self.sp + 1) & 0xFFFF
        hi = self._read(self.sp)
        self.sp = (self.sp + 1) & 0xFFFF
        return lo | (hi << 8)

    def _hl(self, ix: int | None = None) -> int:
        return (self.ix if ix == 1 else self.iy if ix == 2 else self.h << 8 | self.l) & 0xFFFF

    def _set_hl(self, v: int, ix: int | None = None) -> None:
        v &= 0xFFFF
        if ix == 1:
            self.ix = v
        elif ix == 2:
            self.iy = v
        else:
            self.h, self.l = v >> 8, v & 0xFF

    def _set_wz(self, value: int) -> None:
        self.wz = value & 0xFFFF
        self.wz_valid = True

    def _rget(self, n: int, index: int | None = None, disp: int = 0) -> int:
        if n == 0:
            return self.b
        if n == 1:
            return self.c
        if n == 2:
            return self.d
        if n == 3:
            return self.e
        if n == 4:
            return (self.ix if index == 1 else self.iy) >> 8 if index else self.h
        if n == 5:
            return (self.ix if index == 1 else self.iy) & 0xFF if index else self.l
        if n == 6:
            return self._read(
                (self.ix if index == 1 else self.iy if index == 2 else self._hl()) + disp
            )
        return self.a

    def _set_f(self, value: int) -> None:
        """Update F and the undocumented Q factor for flag-modifying operations."""
        self.f = value & 0xFF
        self._q_modified = True

    def _rset(self, n: int, v: int, index: int | None = None, disp: int = 0) -> None:
        v &= 0xFF
        if n == 0:
            self.b = v
        elif n == 1:
            self.c = v
        elif n == 2:
            self.d = v
        elif n == 3:
            self.e = v
        elif n == 4:
            if index == 1:
                self.ix = (v << 8) | (self.ix & 0xFF)
            elif index == 2:
                self.iy = (v << 8) | (self.iy & 0xFF)
            else:
                self.h = v
        elif n == 5:
            if index == 1:
                self.ix = (self.ix & 0xFF00) | v
            elif index == 2:
                self.iy = (self.iy & 0xFF00) | v
            else:
                self.l = v
        elif n == 6:
            self._write(
                (self.ix if index == 1 else self.iy if index == 2 else self._hl()) + disp, v
            )
        else:
            self.a = v

    def _flag_szp(self, v: int) -> int:
        v &= 0xFF
        return (v & 0xA8) | (0x40 if v == 0 else 0) | (0x04 if even_parity(v) else 0)

    def _logic8(self, value: int, operation: str) -> int:
        value &= 0xFF
        if operation == "and":
            self.a &= value
            self._set_f(self._flag_szp(self.a) | 0x10)
        elif operation == "xor":
            self.a ^= value
            self._set_f(self._flag_szp(self.a))
        else:
            self.a |= value
            self._set_f(self._flag_szp(self.a))
        return self.a

    def _inc8(self, value: int) -> int:
        value &= 0xFF
        result = (value + 1) & 0xFF
        self._set_f((self.f & 0x01) | (result & 0xA8) | (0x40 if result == 0 else 0))
        if (value & 0x0F) == 0x0F:
            self.f |= 0x10
        if value == 0x7F:
            self.f |= 0x04
        return result

    def _dec8(self, value: int) -> int:
        value &= 0xFF
        result = (value - 1) & 0xFF
        self._set_f((self.f & 0x01) | (result & 0xA8) | 0x02 | (0x40 if result == 0 else 0))
        if (value & 0x0F) == 0x00:
            self.f |= 0x10
        if value == 0x80:
            self.f |= 0x04
        return result

    def _add16(self, x: int, y: int) -> int:
        x &= 0xFFFF
        y &= 0xFFFF
        self._set_wz((x + 1) & 0xFFFF)
        result = x + y
        self._set_f((self.f & 0xC4) | ((result >> 8) & 0x28))
        if (x ^ y ^ result) & 0x1000:
            self.f |= 0x10
        if result > 0xFFFF:
            self.f |= 0x01
        return result & 0xFFFF

    def _add8(self, x: int, y: int, carry: int = 0, sub: bool = False) -> int:
        x &= 0xFF
        y &= 0xFF
        r = x - y - carry if sub else x + y + carry
        v = r & 0xFF
        f = self._flag_szp(v) & 0xE8
        if sub:
            f |= 0x02 | (0x10 if ((x ^ y ^ v) & 0x10) else 0) | (0x01 if r < 0 else 0)
        else:
            f |= (0x10 if ((x ^ y ^ v) & 0x10) else 0) | (0x01 if r > 0xFF else 0)
        if sub:
            if ((x ^ y) & 0x80) and ((x ^ v) & 0x80):
                f |= 0x04
        elif not ((x ^ y) & 0x80) and ((x ^ v) & 0x80):
            f |= 0x04
        self._set_f(f & 0xFF)
        return v

    def _cp8(self, value: int) -> None:
        """CP flags, including NMOS Z80 undocumented X/Y operand bits."""
        a = self.a & 0xFF
        value &= 0xFF
        result = (a - value) & 0xFF
        f = 0x02 | (result & 0x80) | (value & 0x28)
        if result == 0:
            f |= 0x40
        if (a ^ value ^ result) & 0x10:
            f |= 0x10
        if a < value:
            f |= 0x01
        if ((a ^ value) & 0x80) and ((a ^ result) & 0x80):
            f |= 0x04
        self._set_f(f & 0xFF)

    def _execute(self, op: int) -> int:
        if op == 0x00:
            return 4
        if op == 0x76:
            self.halted = True
            return 4
        if op == 0xCB:
            return self._cb(self._fetch(opcode=True))
        if op == 0xED:
            return self._ed(self._fetch(opcode=True))
        if op in (0xDD, 0xFD):
            index = 1 if op == 0xDD else 2
            nxt = self._fetch(opcode=True)
            if nxt in (0xDD, 0xFD):
                # Each repeated DD/FD prefix is a complete 4T M1 cycle.
                # The recursive decoder accounts for the remaining prefix
                # chain and the final instruction; retain this prefix's own
                # four T-states in the instruction total.
                return 4 + self._execute(nxt)
            if nxt == 0xED:
                # DD/FD immediately before ED are ignored as NONI prefixes;
                # ED decoding then proceeds normally and remains HL-based.
                # The DD/FD prefix is not itself an interrupt boundary, but
                # the following ED instruction is still a complete instruction.
                # Therefore only an ED opcode that is itself NONI should leave
                # int_delay set; _ed() already applies that rule for invalid
                # ED holes.  Do not add an extra delay for valid ED opcodes.
                result = self._ed(self._fetch(opcode=True))
                return 4 + result
            # On the NMOS Z80, DD/FD immediately before SCF/CCF behave as
            # flag-neutral prefix edges for the Q-factor calculation: SCF/CCF
            # sees Q=0 rather than the flag-writing instruction before DD/FD.
            if nxt in (0x37, 0x3F):
                self.q = 0
            return self._indexed(nxt, index)
        # LD r,r and HALT
        if 0x40 <= op <= 0x7F:
            d, s = (op >> 3) & 7, op & 7
            if d == 6 and s == 6:
                self.halted = True
                return 4
            # The base (HL) form has no displacement byte; indexed forms
            # are decoded separately by _indexed().
            v = self._rget(s)
            self._rset(d, v)
            return 7 if 6 in (d, s) else 4
        if 0x80 <= op <= 0xBF:
            s = op & 7
            v = self._rget(s)
            group = (op >> 3) & 7
            if group == 0:
                self.a = self._add8(self.a, v)
            elif group == 1:
                self.a = self._add8(self.a, v, self.f & 1)
            elif group == 2:
                self.a = self._add8(self.a, v, 0, True)
            elif group == 3:
                self.a = self._add8(self.a, v, self.f & 1, True)
            elif group == 4:
                self._logic8(v, "and")
            elif group == 5:
                self._logic8(v, "xor")
            elif group == 6:
                self._logic8(v, "or")
            else:
                self._cp8(v)
            return 7 if s == 6 else 4
        # 8-bit immediate ALU
        if op in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
            v = self._imm8()
            group = {0xC6: 0, 0xCE: 1, 0xD6: 2, 0xDE: 3, 0xE6: 4, 0xEE: 5, 0xF6: 6, 0xFE: 7}[op]
            if group == 0:
                self.a = self._add8(self.a, v)
            elif group == 1:
                self.a = self._add8(self.a, v, self.f & 1)
            elif group == 2:
                self.a = self._add8(self.a, v, 0, True)
            elif group == 3:
                self.a = self._add8(self.a, v, self.f & 1, True)
            elif group == 4:
                self._logic8(v, "and")
            elif group == 5:
                self._logic8(v, "xor")
            elif group == 6:
                self._logic8(v, "or")
            else:
                self._cp8(v)
            return 7
        # INC/DEC r, LD r,n
        if (op & 0xC7) == 0x04 or (op & 0xC7) == 0x05:
            n = (op >> 3) & 7
            v = self._rget(n)
            dec = bool(op & 1)
            v2 = self._dec8(v) if dec else self._inc8(v)
            self._rset(n, v2)
            return 11 if n == 6 else 4
        if (op & 0xC7) == 0x06:
            n = (op >> 3) & 7
            v = self._imm8()
            self._rset(n, v)
            return 10 if n == 6 else 7
        # 16-bit register-pair loads, arithmetic, increment/decrement.
        if op in (0x03, 0x13, 0x23, 0x33):
            if op == 0x03:
                self.b, self.c = (
                    ((self.b << 8 | self.c) + 1) >> 8 & 0xFF,
                    ((self.b << 8 | self.c) + 1) & 0xFF,
                )
            elif op == 0x13:
                self.d, self.e = (
                    ((self.d << 8 | self.e) + 1) >> 8 & 0xFF,
                    ((self.d << 8 | self.e) + 1) & 0xFF,
                )
            elif op == 0x23:
                self._set_hl(self._hl() + 1)
            else:
                self.sp = (self.sp + 1) & 0xFFFF
            return 6
        if op in (0x0B, 0x1B, 0x2B, 0x3B):
            if op == 0x0B:
                v = ((self.b << 8 | self.c) - 1) & 0xFFFF
                self.b, self.c = v >> 8, v & 0xFF
            elif op == 0x1B:
                v = ((self.d << 8 | self.e) - 1) & 0xFFFF
                self.d, self.e = v >> 8, v & 0xFF
            elif op == 0x2B:
                self._set_hl(self._hl() - 1)
            else:
                self.sp = (self.sp - 1) & 0xFFFF
            return 6
        if op in (0x09, 0x19, 0x29, 0x39):
            y = {
                0x09: (self.b << 8) | self.c,
                0x19: (self.d << 8) | self.e,
                0x29: self._hl(),
                0x39: self.sp,
            }[op]
            self._set_hl(self._add16(self._hl(), y))
            return 11
        if op in (0x02, 0x12):
            a = (self.b << 8 | self.c) if op == 0x02 else (self.d << 8 | self.e)
            self._write(a, self.a)
            self._set_wz(((self.a << 8) | (((self.c if op == 0x02 else self.e) + 1) & 0xFF)))
            return 7
        if op in (0x0A, 0x1A):
            a = (self.b << 8 | self.c) if op == 0x0A else (self.d << 8 | self.e)
            self.a = self._read(a)
            self._set_wz((a + 1) & 0xFFFF)
            return 7
        if op in (0x07, 0x0F, 0x17, 0x1F):
            old = self.a
            c = old >> 7 if op in (0x07, 0x17) else old & 1
            if op == 0x07:
                self.a = ((old << 1) | c) & 0xFF
            elif op == 0x0F:
                self.a = (old >> 1) | (c << 7)
            elif op == 0x17:
                self.a = ((old << 1) | (self.f & 1)) & 0xFF
            else:
                self.a = (old >> 1) | ((self.f & 1) << 7)
            self._set_f((self.f & 0xC4) | (self.a & 0x28) | c)
            return 4
        if op == 0xE3:
            addr = self.sp
            lo = self._read(addr)
            hi = self._read(addr + 1)
            old = self._hl()
            self._write(addr + 1, old >> 8)
            self._write(addr, old & 0xFF)
            self._set_hl(lo | hi << 8)
            self._set_wz(lo | (hi << 8))
            return 19
        if op == 0xF9:
            self.sp = self._hl()
            return 6
        if op == 0xEB:
            self.d, self.e, self.h, self.l = self.h, self.l, self.d, self.e
            return 4
        if op == 0xE9:
            self.pc = self._hl()
            return 4
        if op in (0x20, 0x28, 0x30, 0x38):
            d = self._signed(self._imm8())
            cond = {
                0x20: not (self.f & 0x40),
                0x28: bool(self.f & 0x40),
                0x30: not (self.f & 1),
                0x38: bool(self.f & 1),
            }[op]
            if cond:
                self.pc = (self.pc + d) & 0xFFFF
                self.wz = self.pc
                self.wz_valid = True
                return 12
            return 7
        if op == 0x10:
            self.b = (self.b - 1) & 0xFF
            d = self._signed(self._imm8())
            if self.b:
                self.pc = (self.pc + d) & 0xFFFF
                self._set_wz(self.pc)
                return 13
            return 8
        if op in (0xC3, 0xE3, 0xE9, 0xF9):
            pass
        # Remaining primary register-pair/control operations.
        if op in (0x07, 0x0F, 0x17, 0x1F):
            return 4  # handled above
        if op in (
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
            return 4  # handled by the generic INC/DEC path above
        if op == 0xF9:
            self.sp = self._hl()
            return 6
        if op == 0xEB:
            self.d, self.h = self.h, self.d
            self.e, self.l = self.l, self.e
            return 4
        if op == 0xD9:
            self.a, self.a2 = self.a2, self.a
            self.f, self.f2 = self.f2, self.f
            self.b, self.b2 = self.b2, self.b
            self.c, self.c2 = self.c2, self.c
            self.d, self.d2 = self.d2, self.d
            self.e, self.e2 = self.e2, self.e
            self.h, self.h2 = self.h2, self.h
            self.l, self.l2 = self.l2, self.l
            return 4
        if op == 0x08:
            self.a, self.a2 = self.a2, self.a
            self.f, self.f2 = self.f2, self.f
            return 4
        if op == 0xE9:
            self.pc = self._hl()
            return 4
        if op == 0xF3:
            self.iff1 = self.iff2 = False
            self.ei_delay = 0
            return 4
        if op == 0xFB:
            self.iff1 = self.iff2 = True
            self.ei_delay = 1
            return 4
        if op == 0xE3:
            lo = self._read(self.sp)
            hi = self._read(self.sp + 1)
            old = self._hl()
            self._write(self.sp + 1, old >> 8)
            self._write(self.sp, old & 0xFF)
            self._set_hl(lo | (hi << 8))
            self._set_wz(lo | (hi << 8))
            return 19
        # common control/data operations
        if op == 0x01:
            v = self._imm16()
            self.b, self.c = v >> 8, v & 0xFF
            return 10
        if op == 0x11:
            v = self._imm16()
            self.d, self.e = v >> 8, v & 255
            return 10
        if op == 0x21:
            v = self._imm16()
            self.h, self.l = v >> 8, v & 255
            return 10
        if op == 0x31:
            self.sp = self._imm16()
            return 10
        if op == 0x3A:
            a = self._imm16()
            self.a = self._read(a)
            self._set_wz((a + 1) & 0xFFFF)
            return 13
        if op == 0x32:
            a = self._imm16()
            self._write(a, self.a)
            self._set_wz((self.a << 8) | ((a + 1) & 0xFF))
            return 13
        if op == 0x2A:
            a = self._imm16()
            self.l = self._read(a)
            self.h = self._read(a + 1)
            self._set_wz((a + 1) & 0xFFFF)
            return 16
        if op == 0x22:
            a = self._imm16()
            self._write(a, self.l)
            self._write(a + 1, self.h)
            self._set_wz((a + 1) & 0xFFFF)
            return 16
        if op == 0x3E:
            self.a = self._imm8()
            return 7
        if op == 0xAF:
            self.a = 0
            self._set_f(0x44)
            return 4
        if op == 0x27:
            self._daa()
            return 4
        if op == 0x2F:
            self.a ^= 0xFF
            self._set_f((self.f & 0xC5) | 0x12 | (self.a & 0x28))
            return 4
        if op == 0x37:
            xy = self.a & 0x28 if self.q else (self.a | self.f) & 0x28
            self._set_f((self.f & 0xC4) | 1 | xy)
            return 4
        if op == 0x3F:
            old_c = self.f & 1
            xy = self.a & 0x28 if self.q else (self.a | self.f) & 0x28
            self._set_f((self.f & 0xC4) | (old_c << 4) | (old_c ^ 1) | xy)
            return 4
        if op == 0xEB:
            self.d, self.h = self.h, self.d
            self.e, self.l = self.l, self.e
            return 4
        if op == 0x08:
            self.a, self.a2 = self.a2, self.a
            self.f, self.f2 = self.f2, self.f
            return 4
        if op == 0xD9:
            self.a, self.a2 = self.a2, self.a
            self.f, self.f2 = self.f2, self.f
            self.b, self.b2 = self.b2, self.b
            self.c, self.c2 = self.c2, self.c
            self.d, self.d2 = self.d2, self.d
            self.e, self.e2 = self.e2, self.e
            self.h, self.h2 = self.h2, self.h
            self.l, self.l2 = self.l2, self.l
            return 4
        if op in (0xF3, 0xFB):
            self.iff1 = self.iff2 = op == 0xFB
            self.ei_delay = 1 if op == 0xFB else 0
            return 4
        if op == 0xF9:
            self.sp = self._hl()
            return 6
        if op == 0xE3:
            lo = self._read(self.sp)
            hi = self._read(self.sp + 1)
            old = self._hl()
            self._write(self.sp + 1, old >> 8)
            self._write(self.sp, old & 0xFF)
            self._set_hl(lo | (hi << 8))
            self._set_wz(self._hl())
            return 19
        if op == 0xE9:
            self.pc = self._hl()
            return 4
        if op == 0xDB:
            port = self._imm8()
            old_a = self.a
            self.a = self._in(port | (old_a << 8))
            self._set_wz(((old_a << 8) | port) + 1)
            return 11
        if op == 0xD3:
            port = self._imm8()
            old_a = self.a
            self._out(port | (old_a << 8), old_a)
            self._set_wz(((old_a << 8) | port) + 1)
            return 11
        if op == 0xC3:
            self.pc = self._imm16()
            self._set_wz(self.pc)
            return 10
        if op == 0x18:
            d = self._signed(self._imm8())
            self.pc = (self.pc + d) & 0xFFFF
            self.wz = self.pc
            self.wz_valid = True
            return 12
        if op in (0x10,):
            self.b = (self.b - 1) & 255
            d = self._signed(self._imm8())
            if self.b:
                self.pc = (self.pc + d) & 65535
                self.wz = self.pc
                self.wz_valid = True
                return 13
            return 8
        if op == 0xCD:
            a = self._imm16()
            self._push(self.pc)
            self.pc = a
            self._set_wz(a)
            return 17
        if op == 0xC9:
            self.pc = self._pop()
            self._set_wz(self.pc)
            return 10
        if op in (0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF):
            old_pc = self.pc
            self._push(old_pc)
            self.pc = op & 0x38
            self._set_wz(old_pc)
            return 11
        if op in (0xC5, 0xD5, 0xE5, 0xF5):
            self._push(
                {
                    0xC5: (self.b << 8) | self.c,
                    0xD5: (self.d << 8) | self.e,
                    0xE5: self._hl(),
                    0xF5: (self.a << 8) | self.f,
                }[op]
            )
            return 11
        if op in (0xC1, 0xD1, 0xE1, 0xF1):
            v = self._pop()
        if op in (0xC1, 0xD1, 0xE1, 0xF1):
            if op == 0xC1:
                self.b, self.c = v >> 8, v & 255
            elif op == 0xD1:
                self.d, self.e = v >> 8, v & 255
            elif op == 0xE1:
                self._set_hl(v)
            else:
                self.a = v >> 8
                self.f = v & 255
            return 10
        return self._execute_misc(op)

    @staticmethod
    def _signed(v: int) -> int:
        return v - 256 if v & 0x80 else v

    def _execute_misc(self, op: int) -> int:
        if op == 0x76:
            self.halted = True
            return 4
        if op in (0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8):
            cond = (op >> 3) & 7
            if self._cond(cond):
                self.pc = self._pop()
                self._set_wz(self.pc)
                return 11
            return 5
        if op in (0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA):
            a = self._imm16()
            self._set_wz(a)
            if self._cond((op >> 3) & 7):
                self.pc = a
            return 10
        if op in (0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC):
            a = self._imm16()
            self._set_wz(a)
            if self._cond((op >> 3) & 7):
                self._push(self.pc)
                self.pc = a
                return 17
            return 10
        if op in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
            return 7
        if op == 0xC9:
            self.pc = self._pop()
            self._set_wz(self.pc)
            return 10
        return 4

    def _cond(self, n: int) -> bool:
        z = bool(self.f & 0x40)
        c = bool(self.f & 1)
        p = bool(self.f & 4)
        s = bool(self.f & 0x80)
        return (not z, z, not c, c, not p, p, not s, s)[n]

    def _cb(self, op: int) -> int:
        n = op & 7
        group = op >> 6
        bit = (op >> 3) & 7
        value = self._rget(n)
        carry = self.f & 1
        if group == 1:
            mask = 1 << bit
            tested = value & mask
            self._set_f(
                (self.f & 1) | 0x10 | (0x40 if not tested else 0) | (0x04 if not tested else 0)
            )
            if n == 6:
                # On NMOS Z80s, BIT n,(HL) sources undocumented X/Y
                # flags from the high byte of WZ/MEMPTR, not the byte read.
                self.f |= ((self.wz if self.wz_valid else self._hl()) >> 8) & 0x28
            else:
                self.f |= value & 0x28
            if bit == 7 and tested:
                self.f |= 0x80
            return 12 if n == 6 else 8
        if group == 2:
            value &= ~(1 << bit)
            self._rset(n, value)
            return 15 if n == 6 else 8
        if group == 3:
            value |= 1 << bit
            self._rset(n, value)
            return 15 if n == 6 else 8

        operation = bit
        if operation == 0:
            old = value
            value = ((old << 1) & 0xFF) | (old >> 7)
            carry = old >> 7
        elif operation == 1:
            old = value
            carry = old & 1
            value = (old >> 1) | ((old & 1) << 7)
        elif operation == 2:
            old = value
            value = ((old << 1) & 0xFF) | carry
            carry = old >> 7
        elif operation == 3:
            old = value
            value = (old >> 1) | (carry << 7)
            carry = old & 1
        elif operation == 4:
            carry = value >> 7
            value = (value << 1) & 0xFF
        elif operation == 5:
            carry = value & 1
            value = (value >> 1) | (value & 0x80)
        elif operation == 6:
            carry = value >> 7
            value = ((value << 1) & 0xFF) | 1
        else:
            carry = value & 1
            value >>= 1
        self._rset(n, value)
        self._set_f(self._flag_szp(value) | carry)
        return 15 if n == 6 else 8

    def _indexed(self, op: int, index: int) -> int:
        # Core indexed load/store, arithmetic, BIT/RES/SET support.
        idx = self._hl(index)
        if op in (0x09, 0x19, 0x29, 0x39):
            y = {
                0x09: (self.b << 8) | self.c,
                0x19: (self.d << 8) | self.e,
                0x29: idx,
                0x39: self.sp,
            }[op]
            self._set_hl(self._add16(idx, y), index)
            return 15
        if op in (0x34, 0x35):
            d = self._signed(self._imm8())
            addr = (idx + d) & 0xFFFF
            self._set_wz(addr)
            value = self._read(addr)
            value = self._dec8(value) if op == 0x35 else self._inc8(value)
            self._write(addr, value)
            return 23
        if op in (0x24, 0x25, 0x2C, 0x2D):
            high = op in (0x24, 0x25)
            old = (idx >> 8) if high else idx & 0xFF
            value = self._dec8(old) if op in (0x25, 0x2D) else self._inc8(old)
            if high:
                self._set_hl((value << 8) | (idx & 0xFF), index)
            else:
                self._set_hl((idx & 0xFF00) | value, index)
            return 8
        if op in (0xE1, 0xE5):
            if op == 0xE1:
                self._set_hl(self._pop(), index)
                return 14
            self._push(idx)
            return 15
        if op == 0xE3:
            lo = self._read(self.sp)
            hi = self._read(self.sp + 1)
            self._write(self.sp + 1, idx >> 8)
            self._write(self.sp, idx & 0xFF)
            self._set_hl(lo | hi << 8, index)
            self._set_wz(lo | (hi << 8))
            return 23
        if op == 0x21:
            self._set_hl(self._imm16(), index)
            return 14
        if op in (0x26, 0x2E):
            value = self._imm8()
            self._rset(4 if op == 0x26 else 5, value, index)
            return 11
        if op == 0x22:
            a = self._imm16()
            v = self._hl(index)
            self._write(a, v & 255)
            self._write(a + 1, v >> 8)
            self._set_wz((a + 1) & 0xFFFF)
            return 20
        if op == 0x2A:
            a = self._imm16()
            self._set_hl(self._word(a), index)
            self._set_wz((a + 1) & 0xFFFF)
            return 20
        if op == 0x23:
            self._set_hl(self._hl(index) + 1, index)
            return 10
        if op == 0x2B:
            self._set_hl(self._hl(index) - 1, index)
            return 10
        if op == 0xE9:
            self.pc = self._hl(index)
            return 8
        if op == 0xF9:
            self.sp = self._hl(index)
            return 10
        if op in (0x36,):
            d = self._signed(self._imm8())
            addr = (self._hl(index) + d) & 0xFFFF
            self._set_wz(addr)
            self._write(addr, self._imm8())
            return 19
        if 0x40 <= op <= 0x7F and op != 0x76:
            d, s = (op >> 3) & 7, op & 7
            memory_operand = 6 in (d, s)
            disp = self._signed(self._imm8()) if memory_operand else 0
            if memory_operand:
                self.wz = (self._hl(index) + disp) & 0xFFFF
                self.wz_valid = True
            # When (IX+d)/(IY+d) is paired with H or L, the non-memory
            # operand remains the ordinary H/L register.  IXH/IXL and
            # IYH/IYL substitution applies to H/L only when the instruction
            # does not also contain an indexed memory operand.
            source_index = index if s == 6 else (None if memory_operand else index)
            dest_index = index if d == 6 else (None if memory_operand else index)
            v = self._rget(s, source_index, disp)
            self._rset(d, v, dest_index, disp)
            return 19 if memory_operand else 8
        if 0x80 <= op <= 0xBF:
            s = op & 7
            d = self._signed(self._imm8()) if s == 6 else 0
            if s == 6:
                self._set_wz((self._hl(index) + d) & 0xFFFF)
            v = self._rget(s, index, d)
            g = (op >> 3) & 7
            if g == 0:
                self.a = self._add8(self.a, v)
            elif g == 1:
                self.a = self._add8(self.a, v, self.f & 1)
            elif g == 2:
                self.a = self._add8(self.a, v, 0, True)
            elif g == 3:
                self.a = self._add8(self.a, v, self.f & 1, True)
            elif g == 4:
                self._logic8(v, "and")
            elif g == 5:
                self._logic8(v, "xor")
            elif g == 6:
                self._logic8(v, "or")
            else:
                self._cp8(v)
            return 19 if s == 6 else 8
        if op in (0xCB,):
            d = self._signed(self._fetch(refresh=False))
            return self._cb_indexed(self._fetch(refresh=False), index, d)
        # The prefix does not apply to this opcode: it is ignored but still
        # costs its own 4T M1 cycle before the normal instruction.
        return 4 + self._execute(op)

    def _cb_indexed(self, op: int, index: int, disp: int) -> int:
        addr = (self._hl(index) + disp) & 0xFFFF
        self._set_wz(addr)
        value = self._read(addr)
        bit = (op >> 3) & 7
        group = op >> 6
        target = op & 7
        if group == 1:
            mask = 1 << bit
            tested = value & mask
            self._set_f(
                (self.f & 1) | 0x10 | (0x40 if not tested else 0) | (0x04 if not tested else 0)
            )
            if bit == 7 and tested:
                self.f |= 0x80
            # For indexed BIT, undocumented X/Y flags come from the high
            # byte of the effective address on NMOS Z80 implementations.
            self.f |= (addr >> 8) & 0x28
            return 20

        carry = self.f & 1
        if group == 0:
            operation = bit
            if operation == 0:
                old = value
                value = ((old << 1) & 0xFF) | (old >> 7)
                carry = old >> 7
            elif operation == 1:
                old = value
                carry = old & 1
                value = (old >> 1) | ((old & 1) << 7)
            elif operation == 2:
                old = value
                value = ((old << 1) & 0xFF) | carry
                carry = old >> 7
            elif operation == 3:
                old = value
                value = (old >> 1) | (carry << 7)
                carry = old & 1
            elif operation == 4:
                carry = value >> 7
                value = (value << 1) & 0xFF
            elif operation == 5:
                carry = value & 1
                value = (value >> 1) | (value & 0x80)
            elif operation == 6:
                carry = value >> 7
                value = ((value << 1) & 0xFF) | 1
            else:
                carry = value & 1
                value >>= 1
            self._set_f(self._flag_szp(value) | carry)
        elif group == 2:
            value &= ~(1 << bit)
        else:
            value |= 1 << bit

        self._write(addr, value)
        # DDCB/FDCB rotate/RES/SET with target=6 operate only on memory.
        # Other target encodings copy the result into the selected register.
        if target != 6:
            self._rset(target, value)
        return 23

    def _ed(self, op: int) -> int:
        # Undocumented ED holes behave as NONI followed by NOP on NMOS Z80:
        # the two opcode fetches still consume 8T, but maskable interrupt
        # acceptance is inhibited at the immediately following boundary.
        # Valid ED space is all x=1 opcodes, plus the four block families
        # (x=2, z<=3, y>=4).  The remaining x=0/x=3 and x=2 holes are NONI.
        x = (op >> 6) & 3
        z = op & 7
        y = (op >> 3) & 7
        if x in (0, 3) or (x == 2 and not (z <= 3 and y >= 4)):
            self.int_delay = 1
            return 8
        # Interrupt-mode and interrupt-return aliases.
        if op in (0x46, 0x4E, 0x66, 0x6E):
            self.im = 0
            return 8
        if op in (0x56, 0x76):
            self.im = 1
            return 8
        if op in (0x5E, 0x7E):
            self.im = 2
            return 8
        if op in (0x45, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D):
            prior_iff1, prior_iff2 = self.iff1, self.iff2
            self.pc = self._pop()
            self._set_wz(self.pc)
            self.iff1 = self.iff2
            if prior_iff1 != prior_iff2:
                # Following NMI, RETN restores IFF1 but a pending INT is not
                # accepted at the RETN boundary; one instruction must finish.
                self.int_delay = 1
            return 14
        if op == 0x4D:
            # RETI signals completion to daisy-chain peripherals, but unlike
            # RETN it does not restore IFF1 from IFF2 or enable interrupts.
            self.pc = self._pop()
            self._set_wz(self.pc)
            return 14
        # Rotate decimal instructions.
        if op in (0x67, 0x6F):
            addr = self._hl()
            self._set_wz((addr + 1) & 0xFFFF)
            mem = self._read(addr)
            if op == 0x67:
                new_mem = ((self.a & 0x0F) << 4) | (mem >> 4)
                self.a = (self.a & 0xF0) | (mem & 0x0F)
            else:
                new_mem = ((mem & 0x0F) << 4) | (self.a & 0x0F)
                self.a = (self.a & 0xF0) | (mem >> 4)
            self._write(addr, new_mem)
            self._set_f((self.f & 1) | self._flag_szp(self.a))
            return 18
        # Block I/O.
        if op in (0xA2, 0xAA, 0xB2, 0xBA, 0xA3, 0xAB, 0xB3, 0xBB):
            decrement = op in (0xAA, 0xBA, 0xAB, 0xBB)
            repeat = op in (0xB2, 0xBA, 0xB3, 0xBB)
            output = op in (0xA3, 0xAB, 0xB3, 0xBB)
            addr = self._hl()
            old_bc = (self.b << 8) | self.c
            if output:
                value = self._read(addr)
                self._out((self.b << 8) | self.c, value)
            else:
                # NMOS Z80 block input uses BC after B is decremented for
                # the I/O address; retain the input byte for flag generation.
                value = self._in(((self.b - 1) & 0xFF) << 8 | self.c)
                self._write(addr, value)
            self.b = (self.b - 1) & 0xFF
            self._set_hl(addr - 1 if decrement else addr + 1)
            # Undocumented NMOS Z80 block-I/O flags. S/Z/X/Y follow DEC B;
            # N copies bit 7 of the transferred byte. H/C and P/V use the
            # post-operation L (OUT*) or adjusted C (IN*) value.
            b = self.b
            f = b & 0xA8
            if b == 0:
                f |= 0x40
            if value & 0x80:
                f |= 0x02
            if output:
                aux = value + (self._hl() & 0xFF)
            else:
                adjusted_c = (self.c + (-1 if decrement else 1)) & 0xFF
                aux = value + adjusted_c
            if aux > 0xFF:
                f |= 0x11
            if even_parity(((aux & 0x07) ^ b) & 0xFF):
                f |= 0x04
            self._set_f(f)
            if repeat and b:
                # The extra repeat M-cycle rewinds PC by two.  On NMOS Z80
                # silicon that cycle also folds PC.13/PC.11 into Y/X and, for
                # block I/O, performs the additional H/P adjustment described
                # by the reverse-engineered repeat-cycle behavior.
                self.pc = (self.pc - 2) & 0xFFFF
                self._set_wz(self.pc + 1)
                self.f = (self.f & ~0x28) | ((self.pc >> 8) & 0x28)
                if self.f & 0x01:
                    if value & 0x80:
                        self.f = (
                            (self.f & ~0x14)
                            | (0x10 if (b & 0x0F) == 0 else 0)
                            | ((self.f & 0x04) ^ (0x04 if even_parity((b - 1) & 0x07) else 0))
                        )
                    else:
                        self.f = (
                            (self.f & ~0x14)
                            | (0x10 if (b & 0x0F) == 0x0F else 0)
                            | ((self.f & 0x04) ^ (0x04 if even_parity((b + 1) & 0x07) else 0))
                        )
                else:
                    self.f = (self.f & ~0x04) | (
                        (self.f & 0x04) ^ (0x04 if even_parity(b & 0x07) else 0)
                    )
                self._q_modified = True
                return 21
            if output:
                # OUTI/OUTD derive MEMPTR from BC after B is decremented.
                # INI/IND instead use the original BC value.
                self._set_wz(((self.b << 8) | self.c) + (-1 if decrement else 1))
            else:
                self._set_wz(old_bc + (-1 if decrement else 1))
            return 16
        # NEG has four opcode aliases on the NMOS Z80.
        if op in (0x44, 0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C):
            self.a = self._add8(0, self.a, 0, True)
            return 8
        if op in (0x42, 0x52, 0x62, 0x72, 0x4A, 0x5A, 0x6A, 0x7A):
            y = {
                0x42: (self.b << 8) | self.c,
                0x52: (self.d << 8) | self.e,
                0x62: self._hl(),
                0x72: self.sp,
                0x4A: (self.b << 8) | self.c,
                0x5A: (self.d << 8) | self.e,
                0x6A: self._hl(),
                0x7A: self.sp,
            }[op]
            x = self._hl()
            carry = self.f & 1
            self._set_wz((x + 1) & 0xFFFF)
            if op in (0x42, 0x52, 0x62, 0x72):
                result = x - y - carry
                sub = True
            else:
                result = x + y + carry
                sub = False
            r = result & 0xFFFF
            f = (r >> 8) & 0xA8 | (0x40 if r == 0 else 0)
            if sub:
                f |= 0x02
                if (x ^ y ^ r) & 0x1000:
                    f |= 0x10
                if result < 0:
                    f |= 1
                if ((x ^ y) & 0x8000) and ((x ^ r) & 0x8000):
                    f |= 4
            else:
                if (x ^ y ^ r) & 0x1000:
                    f |= 0x10
                if result > 0xFFFF:
                    f |= 1
                if not ((x ^ y) & 0x8000) and ((x ^ r) & 0x8000):
                    f |= 4
            self._set_f(f)
            self._set_hl(r)
            return 15
        if op in (0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70, 0x78):
            reg = (op >> 3) & 7
            value = self._in((self.b << 8) | self.c)
            self._set_wz((((self.b << 8) | self.c) + 1) & 0xFFFF)
            if reg == 0:
                self.b = value
            elif reg == 1:
                self.c = value
            elif reg == 2:
                self.d = value
            elif reg == 3:
                self.e = value
            elif reg == 4:
                self.h = value
            elif reg == 5:
                self.l = value
            elif reg == 7:
                self.a = value
            self._set_f((self.f & 1) | self._flag_szp(value))
            return 12
        # Undocumented ED70 is IN (C) / IN F,(C): the input is discarded,
        # but the normal IN flags are still updated.  ED71 is OUT (C),0.
        # Both retain the normal ED I/O MEMPTR behavior.
        if op == 0x70:
            value = self._in((self.b << 8) | self.c)
            self._set_wz((((self.b << 8) | self.c) + 1) & 0xFFFF)
            self._set_f((self.f & 1) | self._flag_szp(value))
            return 12
        if op == 0x71:
            self._out((self.b << 8) | self.c, 0xFF if self.is_cmos else 0)
            self._set_wz((((self.b << 8) | self.c) + 1) & 0xFFFF)
            return 12
        if op in (0x41, 0x49, 0x51, 0x59, 0x61, 0x69, 0x79):
            reg = (op >> 3) & 7
            value = [self.b, self.c, self.d, self.e, self.h, self.l, 0, self.a][reg]
            self._out((self.b << 8) | self.c, value)
            self._set_wz((((self.b << 8) | self.c) + 1) & 0xFFFF)
            return 12
        if op in (0x47,):
            self.i = self.a
            return 9
        if op in (0x4F,):
            self.r = self.a
            return 9
        if op in (0x57,):
            self._ld_a_ir_executed = True
            self.a = self.i
            self._set_f((self.f & 1) | self._flag_szp(self.a) | (0x04 if self.iff2 else 0))
            return 9
        if op in (0x5F,):
            self._ld_a_ir_executed = True
            self.a = self.r
            self._set_f((self.f & 1) | self._flag_szp(self.a) | (0x04 if self.iff2 else 0))
            return 9
        if op in (0xA0, 0xB0, 0xA8, 0xB8, 0xA1, 0xB1, 0xA9, 0xB9):
            block_compare = op in (0xA1, 0xB1, 0xA9, 0xB9)
            repeat = op in (0xB0, 0xB1, 0xB8, 0xB9)
            decrement = op in (0xA8, 0xB8, 0xA9, 0xB9)
            value = self._read(self._hl())
            if block_compare:
                old_c = self.f & 1
                result = (self.a - value) & 0xFF
                half = 1 if (self.a & 0x0F) < (value & 0x0F) else 0
                self._set_f(
                    old_c | 0x02 | (0x80 if result & 0x80 else 0) | (0x40 if result == 0 else 0)
                )
                if half:
                    self.f |= 0x10
                bc_after = (((self.b << 8) | self.c) - 1) & 0xFFFF
                self.b, self.c = bc_after >> 8, bc_after & 0xFF
                if bc_after:
                    self.f |= 0x04
                xy = (result - half) & 0xFF
                self.f |= (xy & 0x08) | ((xy & 0x02) << 4)
            else:
                self._write((self.d << 8 | self.e), value)
                transfer_sum = (self.a + value) & 0xFF
                self._set_f((self.f & 0xC1) | (transfer_sum & 0x08) | ((transfer_sum & 0x02) << 4))
                de = ((self.d << 8) | self.e) + (-1 if decrement else 1)
                self.d, self.e = (de & 0xFFFF) >> 8, de & 0xFF
            hl = self._hl() - 1 if decrement else self._hl() + 1
            self._set_hl(hl)
            if not block_compare:
                bc_after = (((self.b << 8) | self.c) - 1) & 0xFFFF
                self.b, self.c = bc_after >> 8, bc_after & 0xFF
                if bc_after:
                    self.f |= 0x04
            bc_after = (self.b << 8) | self.c
            if (
                repeat
                and bc_after
                and (not block_compare or not (self.f & 0x40))
            ):
                # LDIR/LDDR repeat while BC is nonzero; CPIR/CPDR additionally
                # stop when the comparison sets Z.  During the extra repeat
                # M-cycle, NMOS Z80 silicon rewinds
                # PC by two, exposes PC+1 through WZ/MEMPTR, and folds PC.13
                # and PC.11 into Y/X.  The latter is observable before the
                # next iteration and is distinct from the ordinary LDI/CPI
                # flag result.
                self.pc = (self.pc - 2) & 0xFFFF
                self._set_wz(self.pc + 1)
                self.f = (self.f & ~0x28) | ((self.pc >> 8) & 0x28)
                self._q_modified = True
                return 21
            if block_compare:
                # CPI/CPD always advance/retreat MEMPTR.  A terminating
                # CPIR/CPDR iteration follows the same rule; only a repeated
                # iteration switches WZ to the second opcode byte.
                self._set_wz(self.wz + (-1 if decrement else 1))
            return 16
        if op in (0x4B, 0x5B, 0x6B, 0x7B):
            a = self._imm16()
            v = self._word(a)
            self._set_wz((a + 1) & 0xFFFF)
            name = {0x4B: "bc", 0x5B: "de", 0x6B: "hl", 0x7B: "sp"}[op]
            if name == "bc":
                self.b, self.c = v >> 8, v & 255
            elif name == "de":
                self.d, self.e = v >> 8, v & 255
            elif name == "hl":
                self._set_hl(v)
            else:
                self.sp = v
            return 20
        if op in (0x43, 0x53, 0x63, 0x73):
            a = self._imm16()
            vv = {
                0x43: (self.b << 8) | self.c,
                0x53: (self.d << 8) | self.e,
                0x63: self._hl(),
                0x73: self.sp,
            }[op]
            self._write(a, vv & 255)
            self._write(a + 1, vv >> 8)
            self._set_wz((a + 1) & 0xFFFF)
            return 20
        return 8

    def _daa(self) -> None:
        old_a = self.a & 0xFF
        old_f = self.f & 0xFF
        subtract = bool(old_f & 0x02)
        half_carry = bool(old_f & 0x10)
        carry = bool(old_f & 0x01)

        # The correction is chosen the same way whether the previous operation was an addition
        # or a subtraction (for invalid BCD too); N only decides whether it is added or taken
        # away, and how H is formed.
        correction = 0
        if half_carry or (old_a & 0x0F) > 9:
            correction |= 0x06
        new_carry = carry
        if carry or old_a > 0x99:
            correction |= 0x60
            new_carry = True
        if subtract:
            result = (old_a - correction) & 0xFF
            new_half_carry = half_carry and (old_a & 0x0F) < 6
        else:
            result = (old_a + correction) & 0xFF
            new_half_carry = (old_a & 0x0F) > 9

        self.a = result
        self._set_f(
            self._flag_szp(result)
            | (0x10 if new_half_carry else 0)
            | (0x02 if subtract else 0)
            | (0x01 if new_carry else 0)
        )


class Z80A(Z80):
    name = "Zilog Z80A"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z80A")


class Z80B(Z80):
    name = "Zilog Z80B"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z80B")


class Z80H(Z80):
    name = "Zilog Z80H"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z80H")


class Z84C00(Z80):
    name = "Zilog Z84C00"

    def __init__(self, bus: Z80Bus, variant: str = "Z84C00"):
        if variant not in self.CMOS_VARIANTS:
            raise ValueError(f"unknown Z84C00 CMOS variant: {variant}")
        super().__init__(bus, variant)


class Z84C0006(Z84C00):
    name = "Zilog Z84C0006"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z84C0006")


class Z84C0008(Z84C00):
    name = "Zilog Z84C0008"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z84C0008")


class Z84C0010(Z84C00):
    name = "Zilog Z84C0010"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z84C0010")


class Z84C0020(Z84C00):
    name = "Zilog Z84C0020"

    def __init__(self, bus: Z80Bus):
        super().__init__(bus, "Z84C0020")
