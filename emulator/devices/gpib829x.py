# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class GPIBBus:
    """Logical IEEE-488 bus shared by 8291/8292 functional models."""

    def __init__(self) -> None:
        self.data = 0xFF
        self.dav = True
        self.nrfd = True
        self.ndac = True
        self.eoi = True
        self.atn = True
        self.srq = True
        self.ren = True
        self.ifc = True
        self.transfer_pending = False
        self.transfer_phase = "idle"
        self.listeners: list[Callable[["GPIBBus"], None]] = []

    def drive(
        self,
        *,
        data: int | None = None,
        dav: bool | None = None,
        nrfd: bool | None = None,
        ndac: bool | None = None,
        eoi: bool | None = None,
        atn: bool | None = None,
        srq: bool | None = None,
        ren: bool | None = None,
        ifc: bool | None = None,
    ) -> None:
        if data is not None:
            self.data = data & 0xFF
        for name, value in (
            ("dav", dav),
            ("nrfd", nrfd),
            ("ndac", ndac),
            ("eoi", eoi),
            ("atn", atn),
            ("srq", srq),
            ("ren", ren),
            ("ifc", ifc),
        ):
            if value is not None:
                setattr(self, name, bool(value))
        for callback in tuple(self.listeners):
            callback(self)

    def begin_transfer(self, value: int, *, eoi: bool = False) -> None:
        """Begin one IEEE-488 three-wire data transfer at the logical boundary.

        The talker waits for NRFD to be released, places data on DIO, and then
        asserts DAV.  The listener completes the handshake with
        :meth:`accept_transfer`.  This deliberately models the digital
        handshake rather than analog propagation or multi-device wired-OR
        contention.
        """
        if self.transfer_pending:
            raise RuntimeError("GPIB data transfer already pending")
        if not self.nrfd:
            raise RuntimeError("GPIB listener is not ready")
        self.transfer_phase = "source_wait"
        self.drive(data=value & 0xFF, eoi=not eoi, dav=False)
        self.transfer_phase = "source_valid"
        self.transfer_pending = True

    def accept_transfer(self) -> int:
        """Accept the pending byte and complete the IEEE-488 handshake."""
        if not self.transfer_pending or self.dav:
            raise RuntimeError("no active GPIB data transfer")
        value = self.data
        self.transfer_phase = "accept"
        self.drive(ndac=False)
        self.drive(dav=True)
        self.drive(ndac=True, nrfd=True)
        self.transfer_pending = False
        self.transfer_phase = "complete"
        return value

    def reset(self) -> None:
        self.data = 0xFF
        self.dav = True
        self.nrfd = True
        self.ndac = True
        self.eoi = True
        self.atn = True
        self.srq = True
        self.ren = True
        self.ifc = True
        self.transfer_pending = False
        self.transfer_phase = "idle"

    def save_state(self) -> dict[str, Any]:
        return {
            k: getattr(self, k)
            for k in (
                "data",
                "dav",
                "nrfd",
                "ndac",
                "eoi",
                "atn",
                "srq",
                "ren",
                "ifc",
                "transfer_pending",
                "transfer_phase",
            )
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for key in ("data", "dav", "nrfd", "ndac", "eoi", "atn", "srq", "ren", "ifc"):
            if key in state:
                setattr(self, key, int(state[key]) & 0xFF if key == "data" else bool(state[key]))
        self.transfer_pending = bool(state.get("transfer_pending", False))
        self.transfer_phase = str(state.get("transfer_phase", "idle"))


class Intel8291(Device):
    """Functional Intel 8291/8291A GPIB talker/listener model."""

    name = "intel-8291"

    def __init__(self, *, bus: GPIBBus | None = None) -> None:
        self.bus = bus or GPIBBus()
        self.registers = [0] * 8
        self.read_registers = [0] * 8
        self.primary_address = 0
        self.secondary_address = 0
        self.addressed_talker = False
        self.addressed_listener = False
        self.eos = 0
        self.interrupt_enable = 0
        self.interrupt = False
        self.dma_request = False
        self.trigger = False
        self.tx = []
        self.rx = []
        self.mode = 0
        self.interrupt_status1 = 0
        self.interrupt_status2 = 0
        self.interrupt_enable1 = 0
        self.interrupt_enable2 = 0
        self.serial_poll_status = 0
        self.serial_poll_mode = 0
        self.address_mode = 0
        self.address_status = 0
        self.address0 = 0
        self.address1 = 0
        self.command_pass_through = 0
        self.parallel_poll_flag = False
        self.parallel_poll_enable = False
        self.parallel_poll_line = 0
        self.parallel_poll_sense = True
        self.remote = False
        self.local_lockout = False
        self.serial_poll_active = False
        self.auxiliary_a = 0
        self.auxiliary_b = 0
        self.internal_counter = 0
        self.secondary_pending = False
        self.secondary_role = None
        self.rfd_holdoff = False
        self.bo_pending = False
        self.bi_pending = False
        self.listener_state = "LIDS"
        self.talker_state = "TIDS"
        self.source_handshake_state = "SIDS"
        self.acceptor_handshake_state = "AIDS"
        self.data_transceiver = None
        self.control_transceiver = None

    def attach_8293(self, data_transceiver: "Intel8293", control_transceiver: "Intel8293") -> None:
        """Attach the documented two-8293 external-transceiver arrangement.

        The Intel 8291 documentation assigns TR1 to DIO1-DIO8, NRFD, NDAC
        and DAV, and TR2 to EOI. IFC, ATN and REN are inputs while SRQ is an
        output.  The two 8293s therefore share the GPIB bus but have distinct
        local channel groups.
        """
        if data_transceiver.bus is not self.bus or control_transceiver.bus is not self.bus:
            raise ValueError("8291 and 8293 transceivers must share the same GPIB bus")
        if data_transceiver.mode != 1:
            raise ValueError("8291 data transceiver must use 8293 mode 1")
        if control_transceiver.mode != 0:
            raise ValueError("8291 control transceiver must use 8293 mode 0")
        self.data_transceiver = data_transceiver
        self.control_transceiver = control_transceiver
        self.sync_8293_transceivers()

    def sync_8293_transceivers(self) -> None:
        """Propagate the documented 8291 TR1/TR2 boundaries to attached 8293s."""
        if self.data_transceiver is None or self.control_transceiver is None:
            return
        tr1 = self.talker_state in ("TACS", "SPAS", "PPAS") or self.listener_state in (
            "LACS",
            "LPAS",
        )
        tr2 = self.talker_state in ("TACS", "SPAS")
        self.data_transceiver.set_direction(tr1=tr1, tr2=tr1)
        self.control_transceiver.set_direction(tr1=tr1, tr2=tr2)
        self.data_transceiver.sample_bus()
        self.control_transceiver.sample_bus()

    def write_register(self, index: int, value: int) -> None:
        """Write one of the documented eight 8291 write registers."""
        index &= 7
        value &= 0xFF
        self.registers[index] = value
        if index == 0:  # DATA OUT
            self.tx.append(value)
            self.bo_pending = False
            self.interrupt_status1 &= ~0x02
            self._update_interrupt()
        elif index == 1:  # INTERRUPT MASK 1
            self.interrupt_enable1 = value
            self._update_interrupt()
        elif index == 2:  # INTERRUPT MASK 2
            self.interrupt_enable2 = value
            self._update_interrupt()
        elif index == 3:  # SERIAL POLL MODE
            self.serial_poll_mode = value & 0xFF
            self.serial_poll_status = value & 0xFF
            if value & 0x40:
                self.bus.drive(srq=False)
            else:
                self.bus.drive(srq=True)
        elif index == 4:  # ADDRESS MODE
            self.address_mode = value & 0x03
        elif index == 5:  # AUXILIARY MODE
            self.write_auxiliary(value)
        elif index == 6:  # ADDRESS 0/1
            self._write_address01(value)
        elif index == 7:  # EOS
            self.eos = value & 0xFF

    def _write_address01(self, value: int) -> None:
        ars = bool(value & 0x80)
        disable_talker = bool(value & 0x40)
        disable_listener = bool(value & 0x20)
        address = value & 0x1F
        if ars:
            self.address1 = address
            self.secondary_address = address
            self.addressed_talker &= not disable_talker
            self.addressed_listener &= not disable_listener
        else:
            self.address0 = address
            self.primary_address = address
            self.addressed_talker &= not disable_talker
            self.addressed_listener &= not disable_listener

    def write_auxiliary(self, value: int) -> None:
        """Execute the documented 8291A Auxiliary Mode Register encoding."""
        value &= 0xFF
        control = (value >> 5) & 0x07
        command = value & 0x0F
        if control == 0:
            self._execute_auxiliary_command(command)
        elif control == 1:
            self.internal_counter = value & 0x1F
        elif control == 4:
            self.auxiliary_a = value & 0x1F
        elif control == 5:
            self.auxiliary_b = value & 0x1F
        elif control == 3:
            self.parallel_poll_enable = not bool(value & 0x10)
            self.parallel_poll_line = (value >> 1) & 0x07

    def _execute_auxiliary_command(self, command: int) -> None:
        if command == 0x00:  # immediate execute pon
            self._initialize_state()
        elif command == 0x01:  # clear ist
            self.parallel_poll_flag = False
        elif command == 0x02:  # chip reset / initialize
            self.reset()
        elif command == 0x03:  # finish handshake
            self.rfd_holdoff = False
        elif command == 0x04:  # trigger
            self.trigger = True
            self.interrupt_status1 |= 0x20
        elif command == 0x05:  # rtl
            if not self.local_lockout:
                self.remote = False
        elif command == 0x06:  # send EOI
            self._send_eoi = True
        elif command == 0x07:  # invalid secondary/command
            self._finish_secondary(False)
        elif command == 0x09:  # set ist
            self.parallel_poll_flag = True
        elif command == 0x0D:  # reserved/local message boundary
            self.remote = False
        elif command == 0x0F:  # valid secondary/command
            self._finish_secondary(True)
        self._update_interrupt()

    def _initialize_state(self) -> None:
        """Apply the documented immediate-pon interface state without losing configuration."""
        self.addressed_talker = self.addressed_listener = False
        self.interrupt_status1 = self.interrupt_status2 = 0
        self.bo_pending = self.bi_pending = False
        self.trigger = False
        self.parallel_poll_flag = False
        self.serial_poll_active = False
        self.remote = False
        self.local_lockout = False
        self.address_status = 0
        self.listener_state = "LIDS"
        self.talker_state = "TIDS"
        self.source_handshake_state = "SIDS"
        self.acceptor_handshake_state = "AIDS"
        self.rfd_holdoff = False
        self._send_eoi = False
        self._update_interrupt()

    def _finish_secondary(self, valid: bool) -> None:
        if not self.secondary_pending:
            return
        if valid:
            self.secondary_address = self.command_pass_through & 0x1F
            if self.secondary_role == "listener":
                self.addressed_listener = True
            elif self.secondary_role == "talker":
                self.addressed_talker = True
        else:
            self.addressed_listener = self.addressed_talker = False
        self.secondary_pending = False
        self.secondary_role = None
        self.rfd_holdoff = False

    def read_register(self, index: int) -> int:
        index &= 7
        if index == 0:
            if self.rx:
                value = self.rx.pop(0)
                self.bi_pending = False
                self.interrupt_status1 &= ~0x01  # BI: data-in byte available
                self._update_interrupt()
                return value
            return 0
        if index == 1:
            value = self.interrupt_status1 & 0xFF
            self.interrupt_status1 = 0
            self._update_dma_request()
            self._update_interrupt()
            return value
        if index == 2:
            value = self.interrupt_status2 & 0xFF
            self.interrupt_status2 = 0
            self._update_interrupt()
            return value
        if index == 3:
            return self.serial_poll_status & 0xFF
        if index == 4:
            return self.address_status & 0xFF
        if index == 5:
            return self.command_pass_through & 0xFF
        if index == 6:
            return self.address0 & 0x1F
        if index == 7:
            return self.address1 & 0x1F
        return self.read_registers[index]

    @property
    def status(self) -> int:
        value = 0
        if self.rx:
            value |= 0x01
        if self.tx:
            value |= 0x02
        if self.addressed_listener:
            value |= 0x04
        if self.addressed_talker:
            value |= 0x08
        if self.bus.srq is False:
            value |= 0x10
        if self.remote:
            value |= 0x20
        if self.local_lockout:
            value |= 0x40
        if self.interrupt:
            value |= 0x80
        return value

    def _update_dma_request(self) -> None:
        # REQ is asserted by BO/BI flip-flops when their corresponding DMA
        # mask bits are enabled.  Reading INT1 clears the interrupt bits but
        # does not clear the underlying DMA request until the DMA handshake.
        dma_in = bool(self.bi_pending and (self.interrupt_enable2 & 0x10))
        dma_out = bool(self.bo_pending and (self.interrupt_enable2 & 0x20))
        self.dma_request = dma_in or dma_out

    def _update_interrupt(self) -> None:
        self.interrupt = bool(
            (self.interrupt_status1 & self.interrupt_enable1)
            or (self.interrupt_status2 & self.interrupt_enable2)
        )
        self._update_dma_request()

    def process_command(self, value: int) -> None:
        """Process one IEEE-488 command byte while ATN is asserted."""
        value &= 0xFF
        self.command_pass_through = value
        if self.secondary_pending and self.address_mode == 2 and 0x20 <= value <= 0x5E:
            expected = self.address1 & 0x1F
            received = value & 0x1F
            matches_role = (self.secondary_role == "listener" and 0x20 <= value <= 0x3E) or (
                self.secondary_role == "talker" and 0x40 <= value <= 0x5E
            )
            if matches_role and received == expected:
                if self.secondary_role == "listener":
                    self.addressed_listener = True
                    self.address_status = 1
                else:
                    self.addressed_talker = True
                    self.address_status = 2
            self.secondary_pending = False
            self.secondary_role = None
            self.interrupt_status2 |= 0x01
            self._update_interrupt()
            return
        if self.secondary_pending and self.address_mode == 3 and 0x20 <= value <= 0x5E:
            self.command_pass_through = value
            self.interrupt_status1 |= 0x20  # APT: secondary address awaits CPU validation.
            self.rfd_holdoff = True
            self._update_interrupt()
            return
        if value == 0x3F:  # UNL
            self.addressed_listener = False
            self.interrupt_status2 |= 0x01
        elif value == 0x5F:  # UNT
            self.addressed_talker = False
            self.interrupt_status2 |= 0x01
        elif 0x20 <= value <= 0x3E:  # MLA
            self.addressed_listener = False
            if self.address_mode == 2:
                self.secondary_pending = True
                self.secondary_role = "listener"
            elif self.address_mode == 3:
                self.secondary_pending = True
                self.secondary_role = "listener"
            else:
                self.addressed_listener = (value & 0x1F) in (
                    self.primary_address,
                    self.address0,
                    self.address1,
                )
            if self.addressed_listener:
                self.address_status = 1
            self.interrupt_status2 |= 0x01
        elif 0x40 <= value <= 0x5E:  # MTA
            self.addressed_talker = False
            if self.address_mode == 2:
                self.secondary_pending = True
                self.secondary_role = "talker"
            elif self.address_mode == 3:
                self.secondary_pending = True
                self.secondary_role = "talker"
            else:
                self.addressed_talker = (value & 0x1F) in (
                    self.primary_address,
                    self.address0,
                    self.address1,
                )
            if self.addressed_talker:
                self.address_status = 2
            self.interrupt_status2 |= 0x01
        elif value == 0x18:
            self.interrupt_status1 |= 0x08  # DCL
        elif value == 0x04 and self.addressed_listener:
            self.trigger = True
            self.interrupt_status1 |= 0x04
        elif value == 0x08:
            self.remote = False  # GTL
        elif value == 0x01:
            self.local_lockout = True  # LLO
        elif value == 0x09:
            self.remote = True  # REN
        elif value == 0x19:
            self.serial_poll_active = True  # SPE
        elif value == 0x0F:
            self.serial_poll_active = False  # SPD
        else:
            self.command_pass_through = value
            self.interrupt_status1 |= 0x80
        self._update_interrupt()

    def parallel_poll_response(self) -> int:
        """Return this device's assigned IEEE-488 parallel-poll bit."""
        if not self.parallel_poll_enable:
            return 0
        asserted = self.parallel_poll_flag == self.parallel_poll_sense
        return (
            (1 << self.parallel_poll_line) if asserted and 0 <= self.parallel_poll_line < 8 else 0
        )

    def talk(self, value: int, *, eoi: bool = False) -> bool:
        if not self.addressed_talker or self.bus.transfer_pending or not self.bus.nrfd:
            return False
        self.source_handshake_state = "SDYS"
        self.talker_state = "TACS"
        self.sync_8293_transceivers()
        self.bus.begin_transfer(value, eoi=eoi)
        self.source_handshake_state = "STRS"
        self.sync_8293_transceivers()
        self.bo_pending = True
        self.interrupt_status1 |= 0x02  # BO: output register available again
        self._update_interrupt()
        return True

    def receive(self, value: int | None = None, *, eoi: bool = False) -> None:
        if value is None and self.bus.transfer_pending:
            self.acceptor_handshake_state = "ACRS"
            self.sync_8293_transceivers()
            value = self.bus.accept_transfer()
            self.acceptor_handshake_state = "ACDS"
            self.sync_8293_transceivers()
            self.listener_state = "LACS"
            eoi = not self.bus.eoi
        elif value is None:
            value = self.bus.data
        value &= 0xFF
        self.rx.append(value)
        self.bi_pending = True
        self.interrupt_status1 |= 0x01  # BI
        if eoi or value == self.eos:
            self.interrupt_status1 |= 0x10  # END
        self._update_interrupt()

    def tick(self, cycles: int = 1) -> None:
        self._update_dma_request()

    def reset(self) -> None:
        self.registers[:] = [0] * 8
        self.read_registers[:] = [0] * 8
        self.primary_address = self.secondary_address = 0
        self.addressed_talker = self.addressed_listener = False
        self.eos = self.interrupt_enable = 0
        self.interrupt = self.dma_request = self.trigger = False
        self.tx.clear()
        self.rx.clear()
        self.mode = 0
        self.bo_pending = self.bi_pending = False
        self.interrupt_status1 = self.interrupt_status2 = 0
        self.interrupt_enable1 = self.interrupt_enable2 = 0
        self.serial_poll_status = self.serial_poll_mode = 0
        self.address_mode = self.address_status = 0
        self.address0 = self.address1 = 0
        self.command_pass_through = 0
        self.parallel_poll_flag = self.parallel_poll_enable = False
        self.parallel_poll_line = 0
        self.parallel_poll_sense = True
        self.remote = self.local_lockout = self.serial_poll_active = False
        self.auxiliary_a = self.auxiliary_b = self.internal_counter = 0
        self.secondary_pending = False
        self.secondary_role = None
        self.rfd_holdoff = False
        self.bo_pending = self.bi_pending = False
        self.listener_state = "LIDS"
        self.talker_state = "TIDS"
        self.source_handshake_state = "SIDS"
        self.acceptor_handshake_state = "AIDS"
        self._send_eoi = False

    def peek(self, port: int = 0) -> int:
        return self.status if (port & 7) == 1 else (self.rx[0] if self.rx else 0)

    def save_state(self) -> dict[str, Any]:
        return {
            "registers": self.registers,
            "read_registers": self.read_registers,
            "primary_address": self.primary_address,
            "secondary_address": self.secondary_address,
            "addressed_talker": self.addressed_talker,
            "addressed_listener": self.addressed_listener,
            "eos": self.eos,
            "interrupt_enable": self.interrupt_enable,
            "interrupt": self.interrupt,
            "dma_request": self.dma_request,
            "trigger": self.trigger,
            "tx": self.tx,
            "rx": self.rx,
            "mode": self.mode,
            "interrupt_status1": self.interrupt_status1,
            "interrupt_status2": self.interrupt_status2,
            "interrupt_enable1": self.interrupt_enable1,
            "interrupt_enable2": self.interrupt_enable2,
            "serial_poll_status": self.serial_poll_status,
            "serial_poll_mode": self.serial_poll_mode,
            "address_mode": self.address_mode,
            "address_status": self.address_status,
            "address0": self.address0,
            "address1": self.address1,
            "command_pass_through": self.command_pass_through,
            "parallel_poll_flag": self.parallel_poll_flag,
            "parallel_poll_enable": self.parallel_poll_enable,
            "parallel_poll_line": self.parallel_poll_line,
            "parallel_poll_sense": self.parallel_poll_sense,
            "remote": self.remote,
            "local_lockout": self.local_lockout,
            "serial_poll_active": self.serial_poll_active,
            "auxiliary_a": self.auxiliary_a,
            "auxiliary_b": self.auxiliary_b,
            "internal_counter": self.internal_counter,
            "secondary_pending": self.secondary_pending,
            "secondary_role": self.secondary_role,
            "rfd_holdoff": self.rfd_holdoff,
            "bo_pending": self.bo_pending,
            "bi_pending": self.bi_pending,
            "listener_state": self.listener_state,
            "talker_state": self.talker_state,
            "source_handshake_state": self.source_handshake_state,
            "acceptor_handshake_state": self.acceptor_handshake_state,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for k in ("registers", "read_registers", "tx", "rx"):
            setattr(self, k, list(state.get(k, getattr(self, k))))
        for k in (
            "primary_address",
            "secondary_address",
            "eos",
            "interrupt_enable",
            "mode",
            "interrupt_status1",
            "interrupt_status2",
            "interrupt_enable1",
            "interrupt_enable2",
            "serial_poll_status",
            "serial_poll_mode",
            "address_mode",
            "address_status",
            "address0",
            "address1",
            "command_pass_through",
            "parallel_poll_line",
            "auxiliary_a",
            "auxiliary_b",
            "internal_counter",
        ):
            setattr(self, k, int(state.get(k, getattr(self, k))))
        for k in (
            "addressed_talker",
            "addressed_listener",
            "interrupt",
            "dma_request",
            "trigger",
            "parallel_poll_flag",
            "parallel_poll_enable",
            "parallel_poll_sense",
            "remote",
            "local_lockout",
            "serial_poll_active",
            "secondary_pending",
            "rfd_holdoff",
            "bo_pending",
            "bi_pending",
        ):
            setattr(self, k, bool(state.get(k, getattr(self, k))))
        for k in (
            "listener_state",
            "talker_state",
            "source_handshake_state",
            "acceptor_handshake_state",
        ):
            setattr(self, k, str(state.get(k, getattr(self, k))))


class Intel8292(Device):
    """Functional Intel 8292 GPIB controller boundary."""

    name = "intel-8292"

    def __init__(self, *, bus: GPIBBus | None = None) -> None:
        self.bus = bus or GPIBBus()
        self.command = 0
        self.status = 0
        self.interrupt = False
        self.task_complete = False
        self.special_event = False
        self.cic = False
        self.ren = False
        self.ifc = False
        self.atn = False
        self.serial_poll = False
        self.control_pending = False
        self.controller_state = "CIDS"

    def write_command(self, value: int) -> None:
        self.command = value & 0xFF
        if value & 0x01:
            self.request_control()
        if value & 0x02:
            self.send_ifc()
        if value & 0x04:
            self.ren = True
            self.bus.drive(ren=False)
        if value & 0x08:
            self.ren = False
            self.bus.drive(ren=True)
        if value & 0x10:
            self.atn = True
            self.bus.drive(atn=False)
        if value & 0x20:
            self.atn = False
            self.bus.drive(atn=True)

    def request_control(self, *, synchronous: bool = True) -> None:
        if synchronous and not self.bus.atn:
            self.control_pending = True
            self.controller_state = "CSWS"
            return
        self.control_pending = False
        self.cic = True
        self.controller_state = "CACS"
        self.bus.drive(atn=False)
        self.task_complete = True
        self.interrupt = True

    def take_control_synchronously(self) -> bool:
        self.request_control(synchronous=True)
        return self.cic

    def tick(self, cycles: int = 1) -> None:
        if self.control_pending and self.bus.atn:
            self.request_control(synchronous=False)

    def send_ifc(self) -> None:
        self.ifc = True
        self.bus.drive(ifc=False)
        self.bus.drive(ifc=True)
        self.special_event = True
        self.interrupt = True

    def release_control(self) -> None:
        self.cic = False
        self.control_pending = False
        self.controller_state = "CIDS"
        self.bus.drive(atn=True)
        self.task_complete = True
        self.interrupt = True

    def poll_service_request(self) -> bool:
        if not self.bus.srq:
            self.special_event = True
            self.interrupt = True
            return True
        return False

    def read_status(self) -> int:
        value = self.status
        if self.cic:
            value |= 0x01
        if self.task_complete:
            value |= 0x02
        if self.special_event:
            value |= 0x04
        if not self.bus.srq:
            value |= 0x08
        if self.interrupt:
            value |= 0x80
        return value

    def acknowledge(self) -> int:
        value = self.read_status()
        self.task_complete = self.special_event = False
        self.interrupt = False
        return value

    def reset(self) -> None:
        self.command = self.status = 0
        self.interrupt = self.task_complete = self.special_event = False
        self.cic = self.ren = self.ifc = self.atn = self.serial_poll = False
        self.control_pending = False
        self.controller_state = "CIDS"

    def peek(self, port: int = 0) -> int:
        return self.read_status()

    def save_state(self) -> dict[str, Any]:
        return {
            k: getattr(self, k)
            for k in (
                "command",
                "status",
                "interrupt",
                "task_complete",
                "special_event",
                "cic",
                "ren",
                "ifc",
                "atn",
                "serial_poll",
                "control_pending",
                "controller_state",
            )
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for k in ("command", "status"):
            setattr(self, k, int(state.get(k, getattr(self, k))) & 0xFF)
        for k in (
            "interrupt",
            "task_complete",
            "special_event",
            "cic",
            "ren",
            "ifc",
            "atn",
            "serial_poll",
            "control_pending",
        ):
            setattr(self, k, bool(state.get(k, getattr(self, k))))
        self.controller_state = str(state.get("controller_state", self.controller_state))


class Intel8293(Device):
    """Logical Intel 8293 GPIB transceiver.

    The 8293 provides nine non-inverting bus driver/receiver channels.
    Modes 0 and 1 are the standard two-transceiver 8291/8293 configuration:
    mode 1 carries DIO1-DIO8 and DAV, while mode 0 carries EOI, ATN, NDAC,
    NRFD, SRQ, REN and IFC.  Modes 2 and 3 provide the documented
    Talker/Listener/Controller variants.

    The logical model also exposes the documented electrical boundary: GPIB
    outputs may be open-collector (48 mA sink capability) or three-state, and
    mode 1/mode 3 use EOI+ATN to select open-collector operation for parallel
    poll.  Analog thresholds, termination impedance, and power-up transients
    remain outside this logical model.
    """

    name = "intel-8293"
    BUS_LINES = ("DIO1", "DIO2", "DIO3", "DIO4", "DIO5", "DIO6", "DIO7", "DIO8", "DAV")
    CONTROL_LINES = ("EOI", "ATN", "NDAC", "NRFD", "SRQ", "REN", "IFC")
    BUS_VIL_MAX_V = 0.8
    BUS_VIH_MIN_V = 2.0
    BUS_HYSTERESIS_MIN_V = 0.4
    BUS_HYSTERESIS_MAX_V = 0.6
    BUS_THRESHOLD_FALL_TYP_V = 1.0
    BUS_THRESHOLD_RISE_TYP_V = 1.6
    BUS_LOW_OUTPUT_MAX_V = 0.5
    BUS_HIGH_OUTPUT_MIN_V = 2.4
    BUS_SINK_CURRENT_MA = 48
    BUS_POWER_DOWN_LEAKAGE_MAX_UA = 10
    BUS_INPUT_CAP_TYP_PF = 5
    BUS_INPUT_CAP_MAX_PF = 10
    BUS_OUTPUT_CAP_TYP_PF = 10
    BUS_OUTPUT_CAP_MAX_PF = 20
    IEEE488_TERMINATION_EXTERNAL = True

    def __init__(self, *, bus: GPIBBus | None = None, mode: int = 1) -> None:
        self.bus = bus or GPIBBus()
        self.mode = mode & 3
        self.t_r1 = False
        self.t_r2 = False
        self.local = {name: True for name in self.BUS_LINES + self.CONTROL_LINES}
        self.output_enable = True
        self.powered = True
        self._receiver_state = {name: True for name in self.BUS_LINES + self.CONTROL_LINES}
        self.reset()

    @property
    def opta(self) -> int:
        return (self.mode >> 1) & 1

    @property
    def optb(self) -> int:
        return self.mode & 1

    @property
    def bus_lines(self) -> dict[str, bool]:
        return {name: self._read_bus(name) for name in self._active_bus_lines()}

    def _active_bus_lines(self) -> tuple[str, ...]:
        if self.mode in (1, 3):
            return self.BUS_LINES
        return ("EOI", "ATN", "NDAC", "NRFD", "SRQ", "REN", "IFC")

    def _read_bus(self, name: str) -> bool:
        if name.startswith("DIO"):
            bit = int(name[3:]) - 1
            return bool(self.bus.data & (1 << bit))
        return bool(getattr(self.bus, name.lower()))

    @property
    def output_mode(self) -> str:
        """Return the documented logical GPIB output mode."""
        if self.mode in (1, 3):
            return (
                "open-collector" if not (self.local["EOI"] or self.local["ATN"]) else "three-state"
            )
        return "open-collector"

    @property
    def sink_current_ma(self) -> int:
        return self.BUS_SINK_CURRENT_MA

    @property
    def electrical_limits(self) -> dict[str, float | int | bool]:
        return {
            "vil_max_v": self.BUS_VIL_MAX_V,
            "vih_min_v": self.BUS_VIH_MIN_V,
            "hysteresis_min_v": self.BUS_HYSTERESIS_MIN_V,
            "hysteresis_max_v": self.BUS_HYSTERESIS_MAX_V,
            "threshold_fall_typ_v": self.BUS_THRESHOLD_FALL_TYP_V,
            "threshold_rise_typ_v": self.BUS_THRESHOLD_RISE_TYP_V,
            "vol_max_v": self.BUS_LOW_OUTPUT_MAX_V,
            "voh_min_v": self.BUS_HIGH_OUTPUT_MIN_V,
            "sink_current_ma": self.BUS_SINK_CURRENT_MA,
            "power_down_leakage_max_ua": self.BUS_POWER_DOWN_LEAKAGE_MAX_UA,
            "input_cap_typ_pf": self.BUS_INPUT_CAP_TYP_PF,
            "input_cap_max_pf": self.BUS_INPUT_CAP_MAX_PF,
            "output_cap_typ_pf": self.BUS_OUTPUT_CAP_TYP_PF,
            "output_cap_max_pf": self.BUS_OUTPUT_CAP_MAX_PF,
            "external_ieee488_termination": self.IEEE488_TERMINATION_EXTERNAL,
        }

    def receiver_level(self, voltage_v: float, *, name: str = "DIO1") -> bool:
        """Apply the documented Schmitt-trigger input boundary.

        The nominal transition thresholds are 1.0 V falling and 1.6 V rising;
        voltages inside that hysteresis band retain the previous receiver state.
        """
        name = name.upper()
        if name not in self._receiver_state:
            raise ValueError(f"unknown 8293 receiver: {name}")
        if voltage_v <= self.BUS_THRESHOLD_FALL_TYP_V:
            state = False
        elif voltage_v >= self.BUS_THRESHOLD_RISE_TYP_V:
            state = True
        else:
            state = self._receiver_state[name]
        self._receiver_state[name] = state
        return state

    def set_powered(self, powered: bool) -> None:
        self.powered = bool(powered)
        if not self.powered:
            self.output_enable = False
            for name in self._active_bus_lines():
                self._write_bus(name, True)

    def power_down_leakage_max_ua(self) -> int:
        return self.BUS_POWER_DOWN_LEAKAGE_MAX_UA

    def _write_bus(self, name: str, value: bool) -> None:
        if self.output_mode == "open-collector" and value:
            # A high level is a released open-collector output; the external
            # pull-up supplies the bus high level.  The logical bus model has
            # no analog pull-up, so release is represented as a high level.
            value = True
        if name.startswith("DIO"):
            bit = int(name[3:]) - 1
            data = self.bus.data | (1 << bit) if value else self.bus.data & ~(1 << bit)
            self.bus.drive(data=data)
        else:
            self.bus.drive(**{name.lower(): bool(value)})

    def set_mode(self, mode: int) -> None:
        self.mode = mode & 3

    def set_direction(self, *, tr1: bool | None = None, tr2: bool | None = None) -> None:
        if tr1 is not None:
            self.t_r1 = bool(tr1)
        if tr2 is not None:
            self.t_r2 = bool(tr2)

    def set_output_enable(self, enabled: bool) -> None:
        """Model the three-state release boundary for the active channels."""
        self.output_enable = bool(enabled)
        if not self.output_enable or not self.powered:
            for name in self._active_bus_lines():
                self._write_bus(name, True)

    def drive_local(self, name: str, value: bool) -> None:
        """Drive a local-side signal into the transceiver.

        For a bus output the logical level is passed unchanged.  When the
        corresponding direction control is inactive, the local value is still
        retained but the bus remains released.
        """
        name = name.upper()
        if name not in self.local:
            raise ValueError(f"unknown 8293 local signal: {name}")
        self.local[name] = bool(value)
        if (
            name in self._active_bus_lines()
            and self._direction_for(name)
            and self.output_enable
            and self.powered
        ):
            self._write_bus(name, value)

    def read_local(self, name: str) -> bool:
        name = name.upper()
        if name not in self.local:
            raise ValueError(f"unknown 8293 local signal: {name}")
        if name in self._active_bus_lines() and not self._direction_for(name):
            return self._read_bus(name)
        return self.local[name]

    def _direction_for(self, name: str) -> bool:
        if self.mode == 0:
            return self.t_r1 if name in ("NDAC", "NRFD", "DAV") else self.t_r2
        if self.mode == 1:
            return self.t_r1 if name in self.BUS_LINES else self.t_r2
        return self.t_r1 if name in self.BUS_LINES else self.t_r2

    def sample_bus(self) -> dict[str, bool]:
        values = self.bus_lines
        for name, value in values.items():
            if not self._direction_for(name):
                self.local[name] = value
        return values

    def reset(self) -> None:
        self.mode &= 3
        self.t_r1 = self.t_r2 = False
        self.output_enable = True
        self.powered = True
        for name in self.local:
            self.local[name] = True
        for name in self._receiver_state:
            self._receiver_state[name] = True

    def peek(self, port: int = 0) -> int:
        port &= 3
        if port == 0:
            return self.mode | (0x04 if self.t_r1 else 0) | (0x08 if self.t_r2 else 0)
        if port == 1:
            return (
                sum(
                    (1 << i)
                    for i, name in enumerate(self._active_bus_lines())
                    if self._read_bus(name)
                )
                & 0xFF
            )
        return 0

    def save_state(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "t_r1": self.t_r1,
            "t_r2": self.t_r2,
            "output_enable": self.output_enable,
            "powered": self.powered,
            "local": dict(self.local),
            "receiver_state": dict(self._receiver_state),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.mode = int(state.get("mode", self.mode)) & 3
        self.t_r1 = bool(state.get("t_r1", self.t_r1))
        self.t_r2 = bool(state.get("t_r2", self.t_r2))
        self.output_enable = bool(state.get("output_enable", self.output_enable))
        self.powered = bool(state.get("powered", self.powered))
        for name, value in dict(state.get("local", {})).items():
            if name in self.local:
                self.local[name] = bool(value)
        for name, value in dict(state.get("receiver_state", {})).items():
            if name in self._receiver_state:
                self._receiver_state[name] = bool(value)


class Intel8291IOAdapter:
    def __init__(self, device: Intel8291, base_port: int = 0):
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read_register(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write_register(port - self.base_port, value)

    def peek(self, port: int) -> int:
        return self.device.peek(port - self.base_port)


class Intel8292IOAdapter:
    def __init__(self, device: Intel8292, base_port: int = 0):
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read_status()

    def write(self, port: int, value: int) -> None:
        self.device.write_command(value)

    def peek(self, port: int) -> int:
        return self.device.peek()
