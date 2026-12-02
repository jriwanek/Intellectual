# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from emulator.assembler import Assembler, AssemblyResult
from emulator.core.events import Event
from emulator.core.replay import ReplayPlayer, ReplayRecorder
from emulator.cpu.intel4004.instructions import INSTRUCTIONS as MCS4_INSTRUCTIONS
from emulator.debug.breakpoints import BreakpointManager
from emulator.debug.disassembler import Intel8008Disassembler
from emulator.debug.mcs4_disassembler import Intel4004Disassembler, Intel4040Disassembler
from emulator.debug.mcs80_disassembler import Intel8080Disassembler, Intel8085Disassembler
from emulator.debug.z80_disassembler import Z80Disassembler
from emulator.devices.cassette import CassetteDrive, CassetteImage
from emulator.devices.paper_tape import PaperTapeImage
from emulator.devices.ram import RAM
from emulator.devices.serial import (
    ASR33SerialConsole,
    MCS4SerialAdapter,
)
from emulator.devices.tape import PaperTapeReaderPunch
from emulator.machines import (
    Intel4004Machine,
    Intel4040Machine,
    Intel8008Machine,
    Intel8080Machine,
    Intel8085Machine,
    Z80CPMMachine,
)

from .session import ProjectFile, ProjectInfo


@dataclass(frozen=True, slots=True)
class NavigationTarget:
    """Resolved debugger navigation target."""

    address: int
    source_line: int | None = None
    symbol: str | None = None


_MCS80_CALLS = {"CALL", "CNZ", "CZ", "CNC", "CC", "CPO", "CPE", "CP", "CM", "RST"}
_MCS80_RETURNS = {"RET", "RNZ", "RZ", "RNC", "RC", "RPO", "RPE", "RP", "RM"}


class _SerialPortAdapter:
    """The teletype console as a device on the I/O bus of the 8080, 8085 and Z80.

    The console's own state is saved as the machine device ``serial``, so this
    adapter carries none.
    """

    def __init__(self, console: ASR33SerialConsole) -> None:
        self.console = console

    def read(self, port: int) -> int:
        return self.console.read_port(port)

    def peek(self, port: int) -> int:
        return self.console.peek_port(port)

    def write(self, port: int, value: int) -> None:
        self.console.write_port(port, value)

    def reset(self) -> None:
        pass

    def save_state(self) -> dict[str, Any]:
        return {}

    def load_state(self, state: dict[str, Any]) -> None:
        pass


class EmulatorController:
    """GUI-facing adapter shared by the supported processors.

    The Intel 4004, 4040 and 8008 use their dedicated machines.  The 8080 and 8085
    use their 64 KiB machines.  The Zilog Z80 has no machine class yet, so it runs
    in a generic machine with 64 KiB of RAM and an I/O bus.
    """

    CPU_TYPES = (
        "Intel 4004",
        "Intel 4040",
        "Intel 8008",
        "Intel 8080",
        "Intel 8085",
        "Zilog Z80",
    )
    #: Processors with MCS-4 style RAM banks and ROM I/O chips.
    MCS4_CPUS = ("Intel 4004", "Intel 4040")
    #: Processors with a flat 64 KiB RAM and a byte-wide I/O bus.
    FLAT_CPUS = ("Intel 8080", "Intel 8085", "Zilog Z80")
    _FAMILIES = {
        "Intel 4004": "MCS-4",
        "Intel 4040": "MCS-40",
        "Intel 8008": "MCS-8",
        "Intel 8080": "MCS-80",
        "Intel 8085": "MCS-85",
        "Zilog Z80": "Z80",
    }

    def __init__(self, cpu_type: str = "Intel 8008") -> None:
        self.last_events: list[Event] = []
        self.last_bus_trace: list[dict[str, Any]] = []
        self._z80_ready = True
        self._z80_interrupt_vector = 0xFF
        self._mcs80_interrupt_opcode = 0xFF
        self.max_events = 500
        self.last_breakpoint: int | None = None
        self.cpu_type = ""
        self.machine: Any = None
        self.memory: Any = None
        self.disassembler: Any = None
        self.breakpoints = BreakpointManager(14)
        self.ram_banks = 1
        self.clock_hz = 500_000
        self.program_path: str | None = None
        self.load_address = 0
        self.program_size = 0
        self.assembly_result: AssemblyResult | None = None
        self.source_address_map: dict[int, int] = {}
        self.source_line_map: dict[int, int] = {}
        self.symbols: dict[str, int] = {}
        self.serial = ASR33SerialConsole()
        self.serial_adapter = MCS4SerialAdapter(self.serial)
        self._serial_io_adapter = _SerialPortAdapter(self.serial)
        self.replay_recorder: ReplayRecorder | None = None
        self.replay_player: ReplayPlayer | None = None
        self.execution_state = "paused"
        self._temporary_run_target: int | None = None
        self.paper_tape: Any = None
        self.cassette: Any = None
        self.select_cpu(cpu_type)

    @property
    def cpu(self):
        return self.machine.cpu

    @property
    def family(self) -> str:
        """The processor family name shown in the hardware tab."""
        return self._FAMILIES[self.cpu_type]

    @property
    def serial_endpoint_limit(self) -> int:
        """Highest port or chip number the serial console can be attached to."""
        return 15 if self.cpu_type in self.MCS4_CPUS else 31

    @property
    def address_mask(self) -> int:
        return (1 << self.cpu.capabilities.address_width) - 1

    @property
    def program_memory(self) -> bytearray:
        if self.memory is not None:
            return self.memory.data
        return (
            self.machine.mcs4_bus.program
            if self.cpu_type == "Intel 4004"
            else self.machine.mcs40_bus.program
        )

    def _event(self, event: Event) -> None:
        self.last_events.append(event)
        del self.last_events[: -self.max_events]

    def configure_machine(
        self,
        cpu_type: str | None = None,
        *,
        ram_banks: int | None = None,
        clock_hz: int | None = None,
    ) -> None:
        """Recreate the selected machine with explicit hardware configuration."""
        cpu_type = cpu_type or self.cpu_type
        if cpu_type not in self.CPU_TYPES:
            raise ValueError(f"unsupported CPU: {cpu_type}")
        if ram_banks is None:
            ram_banks = self.ram_banks if 1 <= self.ram_banks <= 8 else 1
        if cpu_type not in self.MCS4_CPUS:
            ram_banks = 0
        elif not 1 <= int(ram_banks) <= 8:
            raise ValueError("RAM banks must be 1..8 for Intel 4004/4040")
        if clock_hz is None:
            clock_hz = self.clock_hz
        if int(clock_hz) <= 0:
            raise ValueError("clock frequency must be positive")
        self.ram_banks = int(ram_banks) if ram_banks else 1
        self.clock_hz = int(clock_hz)
        self.select_cpu(cpu_type, ram_banks=self.ram_banks, clock_hz=self.clock_hz)

    def select_cpu(
        self, cpu_type: str, *, ram_banks: int | None = None, clock_hz: int | None = None
    ) -> None:
        if cpu_type not in self.CPU_TYPES:
            raise ValueError(f"unsupported CPU: {cpu_type}")
        self._unsubscribe()
        if self.machine is not None:
            self.machine.close()
        ram_banks = self.ram_banks if ram_banks is None else int(ram_banks)
        if cpu_type in self.MCS4_CPUS and not 1 <= ram_banks <= 8:
            ram_banks = 1
        clock_hz = self.clock_hz if clock_hz is None else int(clock_hz)
        if cpu_type == "Intel 4004":
            self.machine = Intel4004Machine.create(ram_banks=ram_banks, clock_hz=clock_hz)
            self.memory = None
            self.breakpoints = BreakpointManager(12)
        elif cpu_type == "Intel 4040":
            self.machine = Intel4040Machine.create(ram_banks=ram_banks, clock_hz=clock_hz)
            self.memory = None
            self.breakpoints = BreakpointManager(13)
        elif cpu_type == "Intel 8008":
            self.machine = Intel8008Machine.create(clock_hz=clock_hz)
            self.memory = RAM(0x4000)
            self.machine.memory.map(0x0000, 0x3FFF, self.memory, name="RAM")
            self.machine.add_device("ram", self.memory)
            self.breakpoints = BreakpointManager(14)
            self.disassembler = Intel8008Disassembler(self.cpu, self.memory.data)
        elif cpu_type in ("Intel 8080", "Intel 8085"):
            machine_class = Intel8080Machine if cpu_type == "Intel 8080" else Intel8085Machine
            self.machine = machine_class.create(clock_hz=clock_hz)
            self.memory = next(
                region.device
                for region in self.machine.memory.regions
                if isinstance(region.device, RAM)
            )
            self.breakpoints = BreakpointManager(16)
        else:
            self.machine, self.memory = self._create_z80_machine(clock_hz)
            self.breakpoints = BreakpointManager(16)
        self.cpu_type = cpu_type
        self._z80_ready = True
        self.last_bus_trace.clear()
        self.ram_banks = ram_banks if cpu_type in self.MCS4_CPUS else 0
        self.clock_hz = clock_hz
        self.last_events.clear()
        self.last_breakpoint = None
        self.program_path = None
        self.load_address = 0
        self.program_size = 0
        self.assembly_result = None
        self.source_address_map = {}
        self.source_line_map = {}
        self.symbols = {}
        self.serial.reset()
        self.serial_adapter.reset()
        self.paper_tape = PaperTapeReaderPunch(self.serial, clock_hz)
        self.cassette = CassetteDrive(self.serial, clock_hz)
        self.machine.add_device("paper_tape", self.paper_tape)
        self.machine.add_device("cassette", self.cassette)
        self.machine.add_device("serial", self.serial)
        self.machine.add_device("serial_adapter", self.serial_adapter)
        self.configure_serial()
        self._subscribe()

    @staticmethod
    def _create_z80_machine(clock_hz: int):
        """Create the documented Z80 CP/M 64 KiB machine for the workbench."""
        machine = Z80CPMMachine.create(clock_hz=clock_hz)
        ram = next(
            region.device
            for region in machine.memory.regions
            if isinstance(region.device, RAM)
        )
        return machine, ram

    def _subscribe(self) -> None:
        names = ["machine_reset", "machine_state_loaded", "cpu.trace"]
        if self.cpu_type == "Intel 8008":
            names += ["cpu.8008.bus", "cpu.8008.state", "cpu.8008.transaction"]
        for name in names:
            self.machine.events.subscribe(name, self._event)

    def _unsubscribe(self) -> None:
        if self.machine is not None:
            for name in (
                "machine_reset",
                "machine_state_loaded",
                "cpu.trace",
                "cpu.8008.bus",
                "cpu.8008.state",
                "cpu.8008.transaction",
            ):
                self.machine.events.unsubscribe(name, self._event)

    def reset(self) -> None:
        self.machine.reset()
        self._z80_ready = True
        self.last_bus_trace.clear()
        self.last_breakpoint = None
        self.execution_state = "paused"
        self._temporary_run_target = None

    def pause(self) -> None:
        self.execution_state = "paused"

    def continue_execution(self) -> None:
        self.execution_state = "running"

    @property
    def is_running(self) -> bool:
        return self.execution_state == "running"

    def start_replay_recording(self) -> None:
        if self.replay_recorder is not None:
            raise RuntimeError("replay recording is already active")
        self.replay_recorder = ReplayRecorder()
        self.replay_recorder.start(self.machine)

    def stop_replay_recording(self) -> ReplayRecorder:
        if self.replay_recorder is None:
            raise RuntimeError("replay recording is not active")
        recorder = self.replay_recorder
        recorder.stop()
        self.replay_recorder = None
        return recorder

    def load_replay(self, path: str | Path) -> None:
        self.replay_player = ReplayPlayer.load(str(path))
        self.replay_player.reset(self.machine)

    def replay_step(self) -> bool:
        if self.replay_player is None:
            raise RuntimeError("no replay is loaded")
        self.replay_player.apply_due(self.machine)
        self.machine.step()
        self.replay_player.verify_checkpoint(self.machine)
        return True

    def _record_replay_event(self, kind: str, payload: dict[str, Any] | None = None) -> None:
        if self.replay_recorder is not None:
            self.replay_recorder.record(kind, payload)

    def _breakpoint_context(self) -> dict[str, int]:
        return {item.name: int(item.value) for item in self.cpu.registers()}

    def step(self) -> bool:
        if self.breakpoints.check(self.cpu.pc, self._breakpoint_context()):
            self.last_breakpoint = self.cpu.pc
            self.execution_state = "paused"
            return False
        self.machine.step()
        return True

    def _instruction_mnemonic(self, address: int) -> str:
        if self.cpu_type in self.FLAT_CPUS:
            return self._disassembler().decode(address).text.split()[0]
        opcode = self.program_memory[address & self.address_mask]
        if self.cpu_type == "Intel 8008":
            return self.cpu.instruction_info(opcode).mnemonic
        if self.cpu_type == "Intel 4004":
            info = MCS4_INSTRUCTIONS.get(opcode & 0xFF)
            return info.mnemonic if info is not None else ""
        # 4040 uses the same base MCS-40 instruction encoding for call/return control.
        info = MCS4_INSTRUCTIONS.get(opcode & 0xFF)
        return info.mnemonic if info is not None else ""

    def _stack_depth(self) -> int:
        if self.cpu_type in self.FLAT_CPUS:
            return (0x10000 - self.cpu.sp) & 0xFFFF  # bytes in use; pushes deepen it
        return int(
            getattr(
                getattr(self.cpu, "state", self.cpu),
                "stack_depth",
                getattr(self.cpu, "stack_depth", 0),
            )
        )

    def _is_call_instruction(self, address: int) -> bool:
        mnemonic = self._instruction_mnemonic(address)
        if self.cpu_type == "Intel 8008":
            return mnemonic in {"CAL", "CFC", "CFZ", "CFS", "CFP", "CTC", "CTZ", "CTS", "CTP"}
        if self.cpu_type in ("Intel 8080", "Intel 8085"):
            return mnemonic in _MCS80_CALLS
        if self.cpu_type == "Zilog Z80":
            return mnemonic in ("CALL", "RST")
        return mnemonic.startswith("JMS")

    def _is_return_instruction(self, address: int) -> bool:
        mnemonic = self._instruction_mnemonic(address)
        if self.cpu_type == "Intel 8008":
            return mnemonic == "RET"
        if self.cpu_type in ("Intel 8080", "Intel 8085"):
            return mnemonic in _MCS80_RETURNS
        if self.cpu_type == "Zilog Z80":
            return mnemonic in ("RET", "RETI", "RETN")
        return mnemonic.startswith("BBL")

    def step_over(self, max_instructions: int = 1_000_000) -> int:
        if not self._is_call_instruction(self.cpu.pc):
            return 1 if self.step() else 0
        start_depth = self._stack_depth()
        start_pc = self.cpu.pc
        if self.cpu_type == "Intel 8008":
            return_pc = (
                start_pc + self.cpu.instruction_info(self.program_memory[start_pc]).length
            ) & self.address_mask
        elif self.cpu_type in self.FLAT_CPUS:
            length = self._disassembler().decode(start_pc).length
            return_pc = (start_pc + length) & self.address_mask
        else:
            return_pc = (start_pc + 2) & self.address_mask
        executed = 0
        self.machine.step()
        executed += 1
        while executed < max_instructions:
            if self._stack_depth() < start_depth or self.cpu.pc == return_pc:
                break
            if not self.step():
                break
            executed += 1
            if getattr(self.cpu, "halted", False):
                break
        return executed

    def step_out(self, max_instructions: int = 1_000_000) -> int:
        start_depth = self._stack_depth()
        if start_depth <= 0:
            return 0
        executed = 0
        while executed < max_instructions and self._stack_depth() >= start_depth:
            if not self.step():
                break
            executed += 1
            if getattr(self.cpu, "halted", False):
                break
        return executed

    def run_to_cursor(self, address: int, max_instructions: int = 1_000_000) -> int:
        """Execute until the requested address is reached or execution stops."""
        target = int(address) & self.address_mask
        self.last_breakpoint = None
        self._temporary_run_target = target
        temporary = None
        if self.cpu.pc != target:
            temporary = self.breakpoints.add(target, temporary=True)
        executed = 0
        try:
            while executed < max_instructions and self.cpu.pc != target:
                if not self.step():
                    break
                executed += 1
                if getattr(self.cpu, "halted", False):
                    break
        finally:
            if temporary is not None:
                self.breakpoints.remove(target)
            self._temporary_run_target = None
        return executed

    def set_breakpoint_condition(self, address: int, condition: str | None) -> None:
        """Attach a restricted expression evaluated against architectural registers."""
        self.breakpoints.set_condition(address, condition)

    def run_instructions(self, count: int) -> int:
        executed = 0
        for _ in range(count):
            if not self.step():
                break
            executed += 1
            if getattr(self.cpu, "halted", False):
                break
        return executed

    def assemble_source(self, source: str, address: int | None = None) -> AssemblyResult:
        """Assemble source for the selected CPU and load the result."""
        origin = self.load_address if address is None else int(address)
        result = Assembler(self.cpu_type).assemble(source, origin)
        end = origin + len(result.program)
        if end > len(self.program_memory):
            raise ValueError("assembled program does not fit in program memory")
        self.program_memory[origin:end] = result.program
        self.cpu.pc = origin & self.address_mask
        self.load_address = origin
        self.program_size = len(result.program)
        self.program_path = None
        self.assembly_result = result
        self.source_address_map = {}
        self.source_line_map = {}
        self.symbols = {
            name: address & self.address_mask for name, address in result.symbols.items()
        }
        for source_line in result.lines:
            for offset in range(len(source_line.bytes_)):
                address_key = (source_line.address + offset) & self.address_mask
                self.source_address_map[address_key] = source_line.line
            self.source_line_map[source_line.line] = source_line.address & self.address_mask
        return result

    def load_binary(self, path: str | Path, address: int = 0) -> int:
        data = Path(path).read_bytes()
        if address < 0 or address + len(data) > len(self.program_memory):
            raise ValueError(
                f"program does not fit in {len(self.program_memory)} bytes of address space"
            )
        self.program_memory[address : address + len(data)] = data
        self.cpu.pc = address & self.address_mask
        self.program_path = str(Path(path).resolve())
        self.load_address = int(address)
        self.program_size = len(data)
        self.assembly_result = None
        self.source_address_map = {}
        self.source_line_map = {}
        self.symbols = {}
        return len(data)

    def program_image(self) -> bytes:
        """Return the currently loaded binary or assembled source image."""
        if self.program_size <= 0:
            raise ValueError("no binary or assembled program is loaded")
        end = self.load_address + self.program_size
        if self.load_address < 0 or end > len(self.program_memory):
            raise ValueError("loaded program range is outside program memory")
        return bytes(self.program_memory[self.load_address:end])

    def save_binary(self, path: str | Path) -> int:
        """Save the exact loaded program image, excluding unused memory."""
        data = self.program_image()
        Path(path).write_bytes(data)
        return len(data)

    def save_project(self, path: str | Path) -> None:
        """Save configuration, machine state, and the loaded program in one project."""
        info = ProjectInfo(
            self.cpu_type, self.ram_banks, self.clock_hz, self.program_path, self.load_address
        )
        state = self.machine.save_state()
        ProjectFile.save(path, info=info, state=state, program=bytes(self.program_memory))

    def load_project(self, path: str | Path) -> None:
        """Recreate the project machine and restore its exact saved state."""
        info, state, program = ProjectFile.load(path)
        if info.cpu_type not in self.CPU_TYPES:
            raise ValueError(f"unsupported CPU: {info.cpu_type}")
        self.configure_machine(info.cpu_type, ram_banks=info.ram_banks, clock_hz=info.clock_hz)
        if program is not None:
            if len(program) != len(self.program_memory):
                raise ValueError("project program size does not match CPU address space")
            self.program_memory[:] = program
        self.machine.load_state(state)
        # Phase 5-28 and later states contain serial devices in machine state.
        # Older GUI state/project files stored them at the top level.
        if "_serial" in state:
            self.serial.load_state(state["_serial"])
            self.serial_adapter.load_state(state.get("_serial_adapter", {}))
            self.configure_serial()
        self.program_path = info.program_path
        self.load_address = info.load_address & self.address_mask
        self.last_breakpoint = None

    def set_register(self, name: str, value: int) -> None:
        """Edit a debugger-visible register using the CPU's architectural names."""
        info = next((item for item in self.cpu.registers() if item.name == name), None)
        if info is None:
            raise ValueError(f"unknown register: {name}")
        if not 0 <= int(value) < (1 << info.width):
            raise ValueError(f"{name} does not accept {value:02X} in {info.width} bits")
        value = int(value)
        cpu = self.cpu
        if self.cpu_type in self.FLAT_CPUS:
            self._set_flat_register(name, value)
        elif name == "PC":
            cpu.pc = value
        elif name == "A":
            cpu.accumulator = value
        elif name == "CY":
            cpu.carry = value
        elif name in {"Z", "S", "P"}:
            setattr(cpu, {"Z": "zero", "S": "sign", "P": "parity"}[name], value)
        elif name.startswith("R") and len(name) == 2:
            cpu.register_values[int(name[1], 16)] = value
        elif self.cpu_type == "Intel 4004" and name in {"DCL", "SRC"}:
            setattr(cpu.state, name.lower(), value)
        elif self.cpu_type == "Intel 4040" and name in {"DCL", "SRC"}:
            setattr(cpu.state, name.lower(), value)
        elif self.cpu_type == "Intel 4040" and name == "CR":
            cpu._command_register = value
        elif self.cpu_type == "Intel 4040" and name == "ROMBANK":
            cpu._rom_bank = value
        elif self.cpu_type == "Intel 4040" and name == "REGBANK":
            cpu._register_bank = value
        elif self.cpu_type == "Intel 4040" and name == "IE":
            cpu._interrupt_enabled = bool(value)
        elif self.cpu_type == "Intel 4040" and name == "HALT":
            cpu._halted = bool(value)
        else:
            raise ValueError(f"register {name} is not editable")

    _MCS80_ATTRIBUTES = {
        "S": "sign",
        "Z": "zero",
        "AC": "auxiliary_carry",
        "P": "parity",
        "CY": "carry",
        **{name: name.lower() for name in ("PC", "SP", "A", "B", "C", "D", "E", "H", "L")},
        "SID": "sid",
        "SOD": "sod",
    }
    _Z80_ATTRIBUTES = {
        **{name: name.lower() for name in ("A", "F", "B", "C", "D", "E", "H", "L")},
        **{f"{name}'": f"{name.lower()}2" for name in ("A", "F", "B", "C", "D", "E", "H", "L")},
        "IX": "ix",
        "IY": "iy",
        "SP": "sp",
        "PC": "pc",
        "I": "i",
        "R": "r",
        "IFF1": "iff1",
        "IFF2": "iff2",
        "IM": "im",
    }

    def _set_flat_register(self, name: str, value: int) -> None:
        table = self._Z80_ATTRIBUTES if self.cpu_type == "Zilog Z80" else self._MCS80_ATTRIBUTES
        attribute = table.get(name)
        if attribute is None:
            raise ValueError(f"register {name} is not editable")
        setattr(self.cpu, attribute, bool(value) if name in ("IFF1", "IFF2") else value)

    def save_state(self, path: str | Path) -> None:
        from emulator.core.serialization import dumps_state

        state = self.machine.save_state()
        Path(path).write_bytes(dumps_state(state))

    def load_state(self, path: str | Path) -> None:
        from emulator.core.serialization import loads_state

        state: dict[str, Any] = loads_state(Path(path).read_bytes())
        self.machine.load_state(state)
        if "_serial" in state:
            self.serial.load_state(state["_serial"])
            self.serial_adapter.load_state(state.get("_serial_adapter", {}))
            self.configure_serial()
        self.last_breakpoint = None

    def _disassembler(self):
        """Return a disassembler for the selected processor over its current memory."""
        if self.cpu_type == "Intel 8008":
            return self.disassembler
        classes = {
            "Intel 4004": Intel4004Disassembler,
            "Intel 4040": Intel4040Disassembler,
            "Intel 8080": Intel8080Disassembler,
            "Intel 8085": Intel8085Disassembler,
            "Zilog Z80": Z80Disassembler,
        }
        return classes[self.cpu_type](self.program_memory, self.address_mask)

    def disassembly(self, before: int = 8, after: int = 8):
        labels = {address: name for name, address in self.symbols.items()}
        return self._disassembler().window(self.cpu.pc, before, after, labels)

    def serial_receive(self, text: str) -> None:
        self.serial.receive_text(text)
        self._record_replay_event("serial_input", {"text": text})

    def serial_output(self) -> str:
        return self.serial.take_output_text()

    def serial_settings(self) -> dict[str, Any]:
        return self.serial_state()

    def configure_serial(
        self,
        *,
        model: str | None = None,
        baud_rate: int | float | None = None,
        input_port: int | None = None,
        output_port: int | None = None,
        reader_control_port: int | None = None,
        uppercase: bool | None = None,
        input_newline: str | None = None,
        output_newline: str | None = None,
        pacing: bool | None = None,
    ) -> None:
        if input_newline is not None and input_newline not in {"cr", "crlf", "raw"}:
            raise ValueError("input newline must be cr, crlf, or raw")
        if output_newline is not None and output_newline not in {"raw", "crlf", "lf"}:
            raise ValueError("output newline must be raw, crlf, or lf")
        if model is not None or baud_rate is not None:
            self.serial.configure(profile=model, baud_rate=baud_rate)

        ports = {
            "input_port": self.serial.input_port if input_port is None else int(input_port),
            "output_port": self.serial.output_port if output_port is None else int(output_port),
            "reader_control_port": self.serial.reader_control_port
            if reader_control_port is None
            else int(reader_control_port),
        }
        max_port = self.serial_endpoint_limit
        if not all(0 <= value <= max_port for value in ports.values()):
            raise ValueError(f"serial endpoints must be 0..{max_port}")
        if len(set(ports.values())) != 3:
            raise ValueError("input, output, and reader-control endpoints must differ")
        if self.cpu_type == "Intel 8008":
            bus = self.machine.mcs8_bus
            for port in {
                self.serial.input_port,
                self.serial.output_port,
                self.serial.reader_control_port,
            }:
                bus.detach_port_device(port)
        elif self.cpu_type in self.FLAT_CPUS:
            for port in {
                self.serial.input_port,
                self.serial.output_port,
                self.serial.reader_control_port,
            }:
                self.machine.io.unmap(port)
        else:
            bus = self.machine.mcs4_bus if self.cpu_type == "Intel 4004" else self.machine.mcs40_bus
            for chip in {
                self.serial.input_port,
                self.serial.output_port,
                self.serial.reader_control_port,
            }:
                bus.detach_rom_io_device(chip)
        self.serial.input_port = ports["input_port"]
        self.serial.output_port = ports["output_port"]
        self.serial.reader_control_port = ports["reader_control_port"]
        if self.cpu_type == "Intel 8008":
            bus = self.machine.mcs8_bus
            bus.attach_port_device(self.serial.input_port, read=self.serial.read_port)
            bus.attach_port_device(self.serial.output_port, write=self.serial.write_port)
            bus.attach_port_device(self.serial.reader_control_port, write=self.serial.write_port)
        elif self.cpu_type in self.FLAT_CPUS:
            for port in {
                self.serial.input_port,
                self.serial.output_port,
                self.serial.reader_control_port,
            }:
                self.machine.io.map(port, self._serial_io_adapter, name="serial")
        else:
            bus = self.machine.mcs4_bus if self.cpu_type == "Intel 4004" else self.machine.mcs40_bus
            bus.attach_rom_io_device(self.serial.input_port, read=self.serial_adapter.read_nibble)
            bus.attach_rom_io_device(
                self.serial.output_port, write=self.serial_adapter.write_nibble
            )
            bus.attach_rom_io_device(
                self.serial.reader_control_port, write=self.serial_adapter.write_reader_control
            )
        if uppercase is not None:
            self.serial.uppercase = bool(uppercase)
        if input_newline is not None:
            self.serial.input_newline = input_newline
        if output_newline is not None:
            self.serial.output_newline = output_newline
        if pacing is not None:
            self.serial.pacing = bool(pacing)

    def serial_state(self) -> dict[str, Any]:
        return {
            "model": self.serial.profile.model,
            "code": self.serial.profile.code,
            "description": self.serial.profile.description,
            "baud_rates": self.serial.profile.baud_rates,
            "columns": self.serial.profile.columns,
            "levels": self.serial.profile.levels,
            "reader": self.serial.profile.reader,
            "punch": self.serial.profile.punch,
            "enabled": self.serial.enabled,
            "rx_pending": self.serial.pending_input(),
            "tx_pending": self.serial.pending_output(),
            "baud": self.serial.BAUD_RATE,
            "input_port": self.serial.input_port,
            "output_port": self.serial.output_port,
            "reader_control_port": self.serial.reader_control_port,
            "uppercase": self.serial.uppercase,
            "input_newline": self.serial.input_newline,
            "output_newline": self.serial.output_newline,
            "reader_enabled": self.serial.reader_enabled,
            "pacing": self.serial.pacing,
            "character_ms": self.serial.timing_ms_per_character,
            "endpoint_type": self._endpoint_type(),
            "adapter": self.serial_adapter.save_state(),
        }

    def _endpoint_type(self) -> str:
        if self.cpu_type == "Intel 8008":
            return "mcs8_port"
        return "io_port" if self.cpu_type in self.FLAT_CPUS else "mcs4_rom_io_chip"

    def paper_tape_state(self) -> dict[str, Any]:
        tape = self.paper_tape
        return {
            "reader_loaded": tape.reader_loaded,
            "reader_position": tape.reader_position,
            "reader_size": len(tape.reader_tape),
            "reader_remaining": tape.reader_remaining,
            "reader_running": tape.reader_running,
            "reader_eof": tape.reader_eof,
            "punch_enabled": tape.punch_enabled,
            "punched_size": len(tape.punched_tape),
            "reader_rate": tape.READER_CHARACTERS_PER_SECOND,
        }

    def load_paper_tape(self, path: str | Path) -> int:
        image = PaperTapeImage.from_file(path)
        self.paper_tape.load_reader(image)
        self._record_replay_event(
            "paper_tape_load", {"data": base64.b64encode(bytes(image.data)).decode("ascii")}
        )
        return len(image)

    def save_punched_tape(self, path: str | Path) -> int:
        """Save physical punch output, or the current program if nothing was punched."""
        data = bytes(self.paper_tape.punched_tape)
        if not data:
            data = self.program_image()
        PaperTapeImage(data).save(path)
        return len(data)

    def start_paper_tape_reader(self) -> None:
        self.paper_tape.start_reader()
        self._record_replay_event("paper_tape_start")

    def stop_paper_tape_reader(self) -> None:
        self.paper_tape.stop_reader()
        self._record_replay_event("paper_tape_stop")

    def rewind_paper_tape_reader(self) -> None:
        self.paper_tape.rewind_reader()
        self._record_replay_event("paper_tape_rewind")

    def free_paper_tape_reader(self) -> None:
        self.paper_tape.free_reader()
        self._record_replay_event("paper_tape_free")

    def set_paper_tape_punch(self, enabled: bool) -> None:
        self.paper_tape.set_punch_enabled(enabled)
        self._record_replay_event("paper_tape_punch", {"enabled": bool(enabled)})

    def clear_punched_tape(self) -> None:
        self.paper_tape.clear_punch()
        self._record_replay_event("paper_tape_clear_punch")

    def load_cassette(self, path: str | Path) -> int:
        image = CassetteImage.load(path)
        self.cassette.load_image(image)
        self._record_replay_event(
            "cassette_load", {"data": base64.b64encode(bytes(image.data)).decode("ascii")}
        )
        return len(image.data)

    def save_cassette(self, path: str | Path) -> int:
        image = self.cassette.image()
        image.save(path)
        return len(image.data)

    def load_cassette_wav(self, path: str | Path) -> int:
        image = CassetteDrive.from_wav(self.serial, path, clock_hz=self.clock_hz)
        self.cassette.load_image(image)
        self._record_replay_event(
            "cassette_load", {"data": base64.b64encode(bytes(image.data)).decode("ascii")}
        )
        return len(image.data)

    def save_cassette_wav(self, path: str | Path) -> int:
        self.cassette.to_wav(path)
        return len(self.cassette.tape)

    def play_cassette(self) -> None:
        self.cassette.play()
        self._record_replay_event("cassette_play")

    def record_cassette(self) -> None:
        self.cassette.record()
        self._record_replay_event("cassette_record")

    def stop_cassette(self) -> None:
        self.cassette.stop()
        self._record_replay_event("cassette_stop")

    def rewind_cassette(self) -> None:
        self.cassette.rewind()
        self._record_replay_event("cassette_rewind")

    def eject_cassette(self) -> None:
        self.cassette.eject()
        self._record_replay_event("cassette_eject")

    def cassette_state(self) -> dict[str, Any]:
        tape = self.cassette
        return {
            "mode": tape.mode,
            "motor_on": tape.motor_on,
            "position": tape.position,
            "size": len(tape.tape),
            "eof": tape.eof,
            "duration_seconds": tape.duration_seconds,
            "profile": tape.profile.name,
            "baud": tape.profile.baud,
        }

    def hardware_state(self) -> dict[str, Any]:
        """Return CPU-family-specific controls/state for the GUI."""
        cpu = self.cpu
        if self.cpu_type == "Intel 8008":
            bus = self.machine.mcs8_bus
            return {
                "family": "MCS-8",
                "ready": bool(bus.ready),
                "wait_states": int(bus.wait_states),
                "interrupt_opcode": int(bus.interrupt_opcode) & 0xFF,
                "interrupt_pending": bool(getattr(cpu, "interrupt_pending", False)),
                "halted": bool(getattr(cpu, "halted", False)),
            }
        if self.cpu_type in self.FLAT_CPUS:
            if self.cpu_type == "Zilog Z80":
                ready = self._z80_ready
                wait_states = int(cpu.wait_states)
                interrupt_opcode = self._z80_interrupt_vector
                interrupt_enabled = bool(cpu.iff1)
            else:
                bus = self.machine.mcs80_bus
                ready = bool(bus.ready)
                wait_states = int(bus.wait_states)
                interrupt_opcode = self._mcs80_interrupt_opcode
                interrupt_enabled = bool(cpu.interrupt_enabled)
            return {
                "family": self.family,
                "ram_size": len(self.memory.data),
                "ready": ready,
                "wait_states": wait_states,
                "interrupt_opcode": interrupt_opcode,
                "interrupt_enabled": interrupt_enabled,
                "interrupt_pending": bool(
                    getattr(cpu, "interrupt_pending", getattr(cpu, "pending_int", False))
                    or getattr(cpu, "intr_pending", False)
                ),
                "halted": bool(getattr(cpu, "halted", False)),
            }
        bus = self.machine.mcs4_bus if self.cpu_type == "Intel 4004" else self.machine.mcs40_bus
        return {
            "family": "MCS-4" if self.cpu_type == "Intel 4004" else "MCS-40",
            "ram_banks": len(bus.ram),
            "ram_chips": len(bus.ram) * 4,
            "rom_inputs": list(bus.rom_inputs),
            "rom_outputs": list(bus.rom_outputs),
            "rom_bank": int(getattr(cpu, "rom_bank", 0)),
            "register_bank": int(getattr(cpu, "register_bank", 0)),
            "interrupt_enabled": bool(getattr(cpu, "interrupt_enabled", False)),
            "interrupt_pending": bool(getattr(cpu, "interrupt_pending", False)),
            "halted": bool(getattr(cpu, "halted", False)),
        }

    def set_ready(self, value: bool) -> None:
        value = bool(value)
        if self.cpu_type == "Intel 8008":
            self.machine.mcs8_bus.ready = value
        elif self.cpu_type in ("Intel 8080", "Intel 8085"):
            self.machine.mcs80_bus.set_ready(value)
        elif self.cpu_type == "Zilog Z80":
            self._z80_ready = value
            self._configure_z80_wait_sampler()
        else:
            raise ValueError("READY is not available on this processor")
        self._record_replay_event("ready", {"value": value})

    def _configure_z80_wait_sampler(self) -> None:
        if self._z80_ready:
            self.cpu.set_wait_sampler(None)
            return
        sampled_waits: dict[tuple[str, int], int] = {}

        def sample_wait(kind: str, cycle: int, _tstate: int) -> bool:
            key = (kind, cycle)
            count = sampled_waits.get(key, 0)
            target = int(self.cpu.wait_states) + 1
            if count >= target:
                return False
            sampled_waits[key] = count + 1
            return True

        self.cpu.set_wait_sampler(sample_wait)

    def set_wait_states(self, value: int) -> None:
        if not 0 <= int(value) <= 255:
            raise ValueError("WAIT states must be in the range 0..255")
        if self.cpu_type == "Intel 8008":
            self.machine.mcs8_bus.wait_states = int(value)
        elif self.cpu_type in ("Intel 8080", "Intel 8085"):
            self.machine.set_wait_states(int(value))
        elif self.cpu_type == "Zilog Z80":
            self.cpu.set_wait_states(int(value))
            if not self._z80_ready:
                self._configure_z80_wait_sampler()
        else:
            raise ValueError("WAIT states are not available on this processor")

    def set_interrupt_opcode(self, value: int) -> None:
        if not 0 <= value <= 0xFF:
            raise ValueError("interrupt opcode/vector must be an 8-bit value")
        if self.cpu_type == "Intel 8008":
            self.machine.mcs8_bus.interrupt_opcode = value
        elif self.cpu_type in ("Intel 8080", "Intel 8085"):
            self._mcs80_interrupt_opcode = value
            self.cpu.interrupt_opcode = value
        elif self.cpu_type == "Zilog Z80":
            self._z80_interrupt_vector = value
            self.cpu.int_vector = value
        else:
            raise ValueError("interrupt opcode is not available on this processor")

    def request_interrupt(self) -> None:
        if self.cpu_type == "Zilog Z80":
            self.cpu.request_int(vector=self._z80_interrupt_vector)
        elif self.cpu_type == "Intel 8085":
            self.cpu.request_intr(self._mcs80_interrupt_opcode)
        else:
            requester = getattr(self.cpu, "request_interrupt", None)
            if requester is None:
                raise ValueError(f"{self.cpu_type} does not expose interrupt requests")
            if self.cpu_type == "Intel 8080":
                requester(self._mcs80_interrupt_opcode)
            else:
                requester()
        self._record_replay_event("interrupt")

    def clear_interrupt(self) -> None:
        if self.cpu_type == "Zilog Z80":
            self.cpu.pending_int = False
            self.cpu.int_vector = None
            self.cpu.int_vector_bytes = []
        elif self.cpu_type == "Intel 8085":
            self.cpu.clear_interrupts()
        else:
            clearer = getattr(self.cpu, "clear_interrupt", None)
            if clearer is None:
                raise ValueError(f"{self.cpu_type} does not expose interrupt clearing")
            clearer()
        self._record_replay_event("clear_interrupt")

    def ram_chip_state(self, bank: int, chip: int) -> dict[str, Any]:
        if self.cpu_type not in ("Intel 4004", "Intel 4040"):
            raise ValueError("RAM chip inspection is only available on the 4004/4040")
        bus = self.machine.mcs4_bus if self.cpu_type == "Intel 4004" else self.machine.mcs40_bus
        if not 0 <= bank < len(bus.ram) or not 0 <= chip < 4:
            raise ValueError("RAM chip outside configured MCS-4/MCS-40 banks")
        dev = bus.ram[bank][chip]
        return {
            "bank": bank,
            "chip": chip,
            "data": [row[:] for row in dev.data],
            "status": dev.status[:],
            "output": dev.output,
        }

    def set_rom_input(self, chip: int, value: int) -> None:
        if self.cpu_type not in ("Intel 4004", "Intel 4040"):
            raise ValueError("ROM I/O latches are only available on the 4004/4040")
        if not 0 <= chip < 16 or not 0 <= value <= 0xF:
            raise ValueError("ROM I/O values must be 4-bit and chips must be 0..15")
        bus = self.machine.mcs4_bus if self.cpu_type == "Intel 4004" else self.machine.mcs40_bus
        bus.rom_inputs[chip] = value

    def source_line_for_address(self, address: int) -> int | None:
        """Return the assembled source line owning an address, if known."""
        return self.source_address_map.get(int(address) & self.address_mask)

    def source_address_for_line(self, line: int) -> int | None:
        """Return the first machine address emitted by a source line."""
        return self.source_line_map.get(int(line))

    def source_breakpoint(self, line: int) -> int:
        """Resolve a source line to an address suitable for the debugger."""
        address = self.source_address_for_line(line)
        if address is None:
            raise ValueError(f"source line {line} has no emitted bytes")
        return address

    def source_lines(self) -> tuple[tuple[int, int, str], ...]:
        """Return assembled source lines as (line, address, text) records."""
        if self.assembly_result is None:
            return ()
        return tuple((item.line, item.address, item.text) for item in self.assembly_result.lines)

    def resolve_navigation(self, text: str, kind: str = "auto") -> NavigationTarget:
        """Resolve an address, symbol, or source line for debugger navigation."""
        value = text.strip()
        if not value:
            raise ValueError("navigation target is empty")
        kind = kind.lower()
        if kind == "symbol" or (kind == "auto" and value in self.symbols):
            if value not in self.symbols:
                raise ValueError(f"unknown symbol: {value}")
            address = self.symbols[value] & self.address_mask
            return NavigationTarget(address, self.source_line_for_address(address), value)
        if kind in {"line", "source"}:
            try:
                line = int(value, 10)
            except ValueError as exc:
                raise ValueError("source line must be decimal") from exc
            address = self.source_address_for_line(line)
            if address is None:
                raise ValueError(f"source line {line} has no emitted bytes")
            return NavigationTarget(address, line)
        if kind in {"address", "auto"}:
            try:
                address = int(value, 16)
            except ValueError as exc:
                if kind == "address":
                    raise ValueError("address must be hexadecimal") from exc
                raise ValueError(f"unknown symbol or address: {value}") from exc
            if not 0 <= address <= self.address_mask:
                raise ValueError(f"address must be 0..{self.address_mask:X}")
            address &= self.address_mask
            return NavigationTarget(address, self.source_line_for_address(address))
        raise ValueError(f"unknown navigation type: {kind}")

    def navigate_to(self, target: NavigationTarget) -> NavigationTarget:
        """Move the machine PC to a resolved debugger target."""
        self.cpu.pc = target.address & self.address_mask
        self.last_breakpoint = None
        return target

    def trace_instruction(self) -> None:
        """Execute one instruction and retain its CPU-specific bus waveform."""
        start_pc = self.cpu.pc & self.address_mask
        opcode = self.program_memory[start_pc]
        self.last_bus_trace = []
        if self.cpu_type == "Intel 8008":
            self.machine.trace_instruction()
            cycles = len(self.cpu.timing_events)
        elif self.cpu_type == "Intel 8080":
            session = self.cpu.begin_timed_instruction()
            events = self._step_mcs80_trace_session(session)
            cycles = len(events)
            self.last_bus_trace = [
                {
                    "state": event.state.value,
                    "cycle": event.cycle.value,
                    "kind": event.cycle.value,
                    "address": event.address,
                    "data": event.data,
                    "signals": tuple(
                        name for name, active in (
                            ("SYNC", event.sync), ("DBIN", event.dbin), ("WR", event.write),
                            ("INTA", bool(event.status & 0x01)),
                        ) if active
                    ),
                    "ready": bool(self.machine.mcs80_bus.ready),
                    "wait": event.wait,
                    "interrupt": event.cycle.value == "INTERRUPT",
                }
                for event in events
            ]
            for device in self.machine.devices.values():
                device.tick(cycles)
            self.machine.clock.advance(cycles)
        elif self.cpu_type == "Intel 8085":
            session = self.cpu.begin_timed_instruction()
            events = self._step_mcs80_trace_session(session)
            cycles = len(events)
            self.last_bus_trace = [
                {
                    "state": event.state.value,
                    "cycle": event.cycle.value,
                    "kind": event.cycle.value,
                    "address": event.address,
                    "data": event.data,
                    "signals": tuple(
                        name for name, active in (
                            ("ALE", event.ale), ("RD", event.rd), ("WR", event.wr),
                            ("INTA", event.inta), ("IO/M", bool(event.io_m)),
                        ) if active
                    ),
                    "ready": bool(self.machine.mcs80_bus.ready),
                    "wait": event.wait,
                    "interrupt": event.inta,
                }
                for event in events
            ]
            for device in self.machine.devices.values():
                device.tick(cycles)
            self.machine.clock.advance(cycles)
        elif self.cpu_type == "Zilog Z80":
            if not self._z80_ready:
                self._configure_z80_wait_sampler()
            machine_cycles = self.cpu.step_timed()
            tstates = self.cpu.last_tstates
            cycles = sum(event.tstates for event in machine_cycles)
            by_cycle = {event.cycle: event for event in machine_cycles}
            self.last_bus_trace = [
                {
                    "state": f"T{event.tstate}",
                    "cycle": event.cycle,
                    "kind": by_cycle[event.cycle].kind,
                    "address": event.address,
                    "data": event.data,
                    "signals": event.signals,
                    "ready": not event.wait,
                    "wait": event.wait,
                    "interrupt": by_cycle[event.cycle].kind == "int_ack",
                }
                for event in tstates
            ]
            for device in self.machine.devices.values():
                device.tick(cycles)
            self.machine.clock.advance(cycles)
        else:
            cycles = self.machine.step()
        end_pc = self.cpu.pc & self.address_mask
        from emulator.core.events import Event

        self.machine.events.publish(
            Event(
                "cpu.trace",
                {
                    "cpu": self.cpu_type,
                    "address": start_pc,
                    "opcode": opcode,
                    "pc_after": end_pc,
                    "cycles": cycles,
                },
            )
        )

    def _step_mcs80_trace_session(self, session) -> list[Any]:
        """Advance an 8080/8085 timed session with bounded GUI WAIT sampling."""
        bus = self.machine.mcs80_bus
        ready = bool(bus.ready)
        configured_waits = int(bus.wait_states)
        pending_waits = 0
        events = []
        while not session.complete:
            if pending_waits:
                event = session.step(ready=pending_waits == 1)
                if getattr(event.state, "value", event.state) == "TW":
                    pending_waits -= 1
                else:
                    pending_waits = 0
            else:
                sampled_ready = ready and configured_waits == 0
                event = session.step(ready=sampled_ready)
                if getattr(event.state, "value", event.state) == "T2" and not sampled_ready:
                    pending_waits = configured_waits + (0 if ready else 1)
            events.append(event)
        return events
