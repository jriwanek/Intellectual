# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8250(Device):
    """Intel 8250-compatible asynchronous UART core.

    This is intentionally a standalone processor-facing UART model. It is not
    attached to the 8008 machine: the 8250 is a later peripheral and its
    machine-level integration is deferred until the 8080/8085 work provides a
    historically appropriate system bus and configurations.
    """

    REVISION = "8250"
    HAS_SCRATCH = False
    HAS_FIFO = False
    FIFO_SIZE = 1
    FIFO_RELIABLE = False
    IIR_FIFO_BITS = 0x00
    INTR_LEVEL_SENSITIVE = False
    TEMT_REQUIRES_HOLDING_EMPTY = False
    RESET_REQUIRES_DIVISOR_REWRITE = False
    BUS_TIMING_GRADE = "8250"
    HAS_AUTO_FLOW = False

    RBR = 0
    THR = 0
    DLL = 0
    IER = 1
    DLM = 1
    IIR = 2
    FCR = 2
    LCR = 3
    MCR = 4
    LSR = 5
    MSR = 6
    SCR = 7

    # IER bits.
    IER_RDA = 0x01
    IER_THRE = 0x02
    IER_RLS = 0x04
    IER_MS = 0x08

    # IIR values (interrupt identification in bits 3:1).
    IIR_NO_INTERRUPT = 0x01
    IIR_MODEM_STATUS = 0x00
    IIR_THRE = 0x02
    IIR_RECEIVED_DATA = 0x04
    IIR_RECEIVER_LINE_STATUS = 0x06

    # LCR bits.
    LCR_WORD_LENGTH_MASK = 0x03
    LCR_STOP = 0x04
    LCR_PARITY = 0x08
    LCR_EVEN_PARITY = 0x10
    LCR_STICK_PARITY = 0x20
    LCR_SET_BREAK = 0x40
    LCR_DLAB = 0x80

    # MCR bits.
    MCR_DTR = 0x01
    MCR_RTS = 0x02
    MCR_OUT1 = 0x04
    MCR_OUT2 = 0x08
    MCR_LOOP = 0x10
    MCR_AUTO_FLOW = 0x20

    # LSR bits.
    LSR_DR = 0x01
    LSR_OE = 0x02
    LSR_PE = 0x04
    LSR_FE = 0x08
    LSR_BI = 0x10
    LSR_THRE = 0x20
    LSR_TEMT = 0x40
    LSR_FIFO_ERROR = 0x80

    # MSR bits.
    MSR_DCTS = 0x01
    MSR_DDSR = 0x02
    MSR_TERI = 0x04
    MSR_DDCD = 0x08
    MSR_CTS = 0x10
    MSR_DSR = 0x20
    MSR_RI = 0x40
    MSR_DCD = 0x80

    def __init__(self, *, clock_hz: int = 1_843_200) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = int(clock_hz)
        self.rx = deque()
        self._tx_fifo = deque()
        self._tx_holding: int | None = None
        self._tx_shift: int | None = None
        self._tx_cycles = 0
        self._rx_error = 0
        self.ier = 0
        self.iir_latched = self.IIR_NO_INTERRUPT
        self.fcr = 0
        self.lcr = 0
        self.mcr = 0
        self.msr = self.MSR_CTS
        self.scr = 0
        self.divisor = 1
        self._baud_generator_enabled = not self.RESET_REQUIRES_DIVISOR_REWRITE
        self._output_observers: list[Callable[[int], None]] = []
        self._input_observers: list[Callable[[int], None]] = []
        self._endpoint = None
        self._thre_interrupt_pending = True

    @property
    def baud_rate(self) -> float:
        return (
            self.clock_hz / (16 * self.divisor)
            if self.divisor and self._baud_generator_enabled
            else 0.0
        )

    @property
    def character_bits(self) -> int:
        return 5 + (self.lcr & self.LCR_WORD_LENGTH_MASK)

    @property
    def parity_enabled(self) -> bool:
        return bool(self.lcr & self.LCR_PARITY)

    @property
    def stop_bits(self) -> float:
        if not (self.lcr & self.LCR_STOP):
            return 1.0
        return 1.5 if self.character_bits == 5 else 2.0

    @property
    def character_time_cycles(self) -> int:
        bits = 1 + self.character_bits + (1 if self.parity_enabled else 0) + self.stop_bits
        return max(1, round(self.clock_hz * bits / self.baud_rate)) if self.baud_rate else 0

    def add_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._output_observers:
            self._output_observers.append(observer)

    def remove_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._output_observers:
            self._output_observers.remove(observer)

    def add_input_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._input_observers:
            self._input_observers.append(observer)

    def remove_input_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._input_observers:
            self._input_observers.remove(observer)

    def attach_endpoint(self, endpoint) -> None:
        if self._endpoint is endpoint:
            return
        self.detach_endpoint()
        self._endpoint = endpoint
        endpoint.add_receive_observer(self.receive_byte)
        self.add_output_observer(endpoint.send)

    def detach_endpoint(self) -> None:
        if self._endpoint is None:
            return
        self._endpoint.remove_receive_observer(self.receive_byte)
        self.remove_output_observer(self._endpoint.send)
        self._endpoint = None

    def reset(self) -> None:
        self.rx.clear()
        self._tx_fifo.clear()
        self._tx_holding = None
        self._tx_shift = None
        self._tx_cycles = 0
        self._rx_error = 0
        self.ier = 0
        self.iir_latched = self.IIR_NO_INTERRUPT
        self.fcr = 0
        self.lcr = 0
        self.mcr = 0
        self.msr = self.MSR_CTS
        self.scr = 0
        self.divisor = 1
        self._baud_generator_enabled = not self.RESET_REQUIRES_DIVISOR_REWRITE
        self._thre_interrupt_pending = True

    def _dlab(self) -> bool:
        return bool(self.lcr & self.LCR_DLAB)

    def _lsr(self) -> int:
        status = self._rx_error
        if self.rx:
            status |= self.LSR_DR
        if self._tx_holding is None:
            status |= self.LSR_THRE
        if self._tx_shift is None and (
            not self.TEMT_REQUIRES_HOLDING_EMPTY or self._tx_holding is None
        ):
            status |= self.LSR_TEMT
        return status & 0xFF

    def _interrupt_id(self) -> int:
        lsr = self._lsr()
        if (self.ier & self.IER_RLS) and (
            lsr & (self.LSR_OE | self.LSR_PE | self.LSR_FE | self.LSR_BI)
        ):
            return self.IIR_RECEIVER_LINE_STATUS
        if (self.ier & self.IER_RDA) and (lsr & self.LSR_DR):
            return self.IIR_RECEIVED_DATA
        if (self.ier & self.IER_THRE) and (lsr & self.LSR_THRE) and self._thre_interrupt_pending:
            return self.IIR_THRE
        if (self.ier & self.IER_MS) and (self.msr & 0x0F):
            return self.IIR_MODEM_STATUS
        return self.IIR_NO_INTERRUPT

    @property
    def interrupt_asserted(self) -> bool:
        """Return the processor-visible active-high UART interrupt state.

        The historical 8250/8250-B interrupt output could pulse between
        pending interrupt sources; later revisions keep it asserted while
        an enabled source remains pending.  The property exposes the logical
        state without attempting to model board-level edge shaping.
        """
        return self._interrupt_id() != self.IIR_NO_INTERRUPT

    def _iir(self) -> int:
        value = self._interrupt_id()
        if self.HAS_FIFO and (self.fcr & 0x01):
            value |= self.IIR_FIFO_BITS
        return value

    def read(self, register: int) -> int:
        register &= 7
        if register == self.RBR:
            if self._dlab():
                return self.divisor & 0xFF
            if not self.rx:
                return 0
            value = self.rx.popleft()
            self._update_auto_rts()
            if not self.rx:
                self._rx_error = 0
            return value
        if register == self.IER:
            return (self.divisor >> 8) & 0xFF if self._dlab() else self.ier
        if register == self.IIR:
            return self._iir()
        if register == self.LCR:
            return self.lcr
        if register == self.MCR:
            return self.mcr
        if register == self.LSR:
            return self._lsr()
        if register == self.MSR:
            value = self.msr
            self.msr &= 0xF0
            return value
        return self.scr if self.HAS_SCRATCH else 0

    def peek(self, register: int) -> int:
        register &= 7
        if register == self.RBR:
            return (self.divisor & 0xFF) if self._dlab() else (self.rx[0] if self.rx else 0)
        if register == self.IER:
            return (self.divisor >> 8) & 0xFF if self._dlab() else self.ier
        if register == self.IIR:
            return self._iir()
        if register == self.LCR:
            return self.lcr
        if register == self.MCR:
            return self.mcr
        if register == self.LSR:
            return self._lsr()
        if register == self.MSR:
            return self.msr
        return self.scr if self.HAS_SCRATCH else 0

    def write(self, register: int, value: int) -> None:
        register &= 7
        value &= 0xFF
        if register == self.THR:
            if self._dlab():
                self.divisor = (self.divisor & 0xFF00) | value
                self._baud_generator_enabled = True
                return
            value &= (1 << self.character_bits) - 1
            if self.HAS_FIFO and (self.fcr & 0x01):
                if len(self._tx_fifo) >= self.FIFO_SIZE:
                    return
                self._tx_fifo.append(value)
            else:
                self._tx_holding = value
            self._thre_interrupt_pending = False
            self._start_transmit_if_possible()
            return
        if register == self.IER:
            if self._dlab():
                self.divisor = (self.divisor & 0x00FF) | (value << 8)
                self._baud_generator_enabled = True
            else:
                self.ier = value & 0x0F
            return
        if register == self.IIR:
            self.fcr = value if self.HAS_FIFO else 0
            if value & 0x02:
                self.rx.clear()
            if value & 0x04:
                self._tx_holding = None
            return
        if register == self.LCR:
            self.lcr = value
            return
        if register == self.MCR:
            self.mcr = value & (0x3F if self.HAS_AUTO_FLOW else 0x1F)
            return
        if register == self.LSR or register == self.MSR:
            return
        if register == self.IIR:
            return
        if self.HAS_SCRATCH:
            self.scr = value

    def _auto_flow_enabled(self) -> bool:
        return bool(self.HAS_AUTO_FLOW and (self.mcr & self.MCR_AUTO_FLOW))

    def _rx_trigger_level(self) -> int:
        return (1, 4, 8, 14)[(self.fcr >> 6) & 0x03] if self.HAS_FIFO else 1

    def _update_auto_rts(self) -> None:
        if not self.HAS_AUTO_FLOW:
            return
        if self._auto_flow_enabled():
            if len(self.rx) >= self._rx_trigger_level():
                self.mcr &= ~self.MCR_RTS
            elif len(self.rx) <= max(0, self._rx_trigger_level() - 1):
                self.mcr |= self.MCR_RTS

    def _start_transmit_if_possible(self) -> None:
        if self.HAS_AUTO_FLOW and self._auto_flow_enabled() and not (self.msr & self.MSR_CTS):
            return
        if self._tx_shift is not None:
            return
        if self._tx_holding is None and self._tx_fifo:
            self._tx_holding = self._tx_fifo.popleft()
        if self._tx_holding is None:
            return
        self._tx_shift = self._tx_holding
        self._tx_holding = None
        self._tx_cycles = self.character_time_cycles
        self._thre_interrupt_pending = True

    def receive_byte(
        self,
        value: int,
        *,
        parity_error: bool = False,
        framing_error: bool = False,
        break_interrupt: bool = False,
    ) -> None:
        if len(self.rx) >= self.FIFO_SIZE:
            self._rx_error |= self.LSR_OE
            return
        mask = (1 << self.character_bits) - 1
        self.rx.append(value & mask)
        if parity_error:
            self._rx_error |= self.LSR_PE
        if framing_error:
            self._rx_error |= self.LSR_FE
        if break_interrupt:
            self._rx_error |= self.LSR_BI
        self._update_auto_rts()
        for observer in tuple(self._input_observers):
            observer(value & mask)

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        self._start_transmit_if_possible()
        if self._tx_shift is None:
            return
        self._tx_cycles -= cycles
        if self._tx_cycles > 0:
            return
        value = self._tx_shift
        self._tx_shift = None
        self._tx_cycles = 0
        if self.lcr & self.LCR_SET_BREAK:
            self._start_transmit_if_possible()
            return
        if self.mcr & self.MCR_LOOP:
            self.receive_byte(value)
        else:
            for observer in tuple(self._output_observers):
                observer(value)
        self._start_transmit_if_possible()

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "rx": bytes(self.rx),
            "tx_fifo": bytes(self._tx_fifo),
            "tx_holding": self._tx_holding,
            "tx_shift": self._tx_shift,
            "tx_cycles": self._tx_cycles,
            "rx_error": self._rx_error,
            "ier": self.ier,
            "fcr": self.fcr,
            "lcr": self.lcr,
            "mcr": self.mcr,
            "msr": self.msr,
            "scr": self.scr,
            "divisor": self.divisor,
            "baud_generator_enabled": self._baud_generator_enabled,
            "thre_interrupt_pending": self._thre_interrupt_pending,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        if self.clock_hz <= 0:
            raise ValueError("invalid 8250 clock frequency")
        self.rx.clear()
        self.rx.extend(bytes(state.get("rx", b""))[: self.FIFO_SIZE])
        self._tx_fifo.clear()
        self._tx_fifo.extend(bytes(state.get("tx_fifo", b""))[: self.FIFO_SIZE])
        self._tx_holding = state.get("tx_holding")
        self._tx_shift = state.get("tx_shift")
        self._tx_cycles = max(0, int(state.get("tx_cycles", 0)))
        self._rx_error = int(state.get("rx_error", 0)) & 0x1E
        self.ier = int(state.get("ier", 0)) & 0x0F
        self.fcr = int(state.get("fcr", 0)) & 0xFF
        self.lcr = int(state.get("lcr", 0)) & 0xFF
        self.mcr = int(state.get("mcr", 0)) & 0x1F
        self.msr = int(state.get("msr", self.MSR_CTS)) & 0xFF
        self.scr = int(state.get("scr", 0)) & 0xFF
        self.divisor = max(1, int(state.get("divisor", 1)) & 0xFFFF)
        self._baud_generator_enabled = bool(
            state.get("baud_generator_enabled", not self.RESET_REQUIRES_DIVISOR_REWRITE)
        )
        self._thre_interrupt_pending = bool(state.get("thre_interrupt_pending", True))


class Intel8250A(Intel8250):
    """INS8250A-compatible revision boundary.

    The A revision adds the scratch register and uses level-sensitive
    interrupts; it remains a one-byte-buffer UART rather than a FIFO UART.
    """

    REVISION = "8250A"
    HAS_SCRATCH = True
    INTR_LEVEL_SENSITIVE = True
    TEMT_REQUIRES_HOLDING_EMPTY = True
    BUS_TIMING_GRADE = "8250A"


class Intel8250B(Intel8250):
    """INS8250-B revision boundary.

    National identifies the INS8250-B as the slower CPU-bus-timing version
    of the original INS8250; it is not the later 8250A scratch-register
    revision.
    """

    REVISION = "8250B"
    BUS_TIMING_GRADE = "8250B"


class Intel16450(Intel8250A):
    """NS16450-compatible one-byte-buffer UART."""

    REVISION = "16450"
    INTR_LEVEL_SENSITIVE = True
    TEMT_REQUIRES_HOLDING_EMPTY = True
    BUS_TIMING_GRADE = "16450"


class Intel82C50A(Intel8250A):
    """INS82C50A CMOS counterpart to the INS8250A.

    National documents the functional model as the same as INS8250A, with
    CMOS-specific AC characteristics and the requirement that the divisor
    latches be rewritten after reset before the baud generator starts.
    """

    REVISION = "82C50A"
    RESET_REQUIRES_DIVISOR_REWRITE = True
    BUS_TIMING_GRADE = "82C50A"


class IntelNS16C450(Intel16450):
    """NS16C450 CMOS counterpart to the NS16450."""

    REVISION = "16C450"
    RESET_REQUIRES_DIVISOR_REWRITE = True
    BUS_TIMING_GRADE = "16C450"


class Intel16550(Intel16450):
    """Original 16550 with the documented unreliable FIFO mode.

    The original National NS16550 FIFO could transfer extra characters when
    the CPU read the receive FIFO.  FIFO mode is therefore represented as
    present but explicitly unreliable rather than silently treating it as a
    corrected 16550A.
    """

    REVISION = "16550"
    HAS_FIFO = True
    FIFO_SIZE = 16
    FIFO_RELIABLE = False
    IIR_FIFO_BITS = 0x80
    INTR_LEVEL_SENSITIVE = True
    TEMT_REQUIRES_HOLDING_EMPTY = True
    BUS_TIMING_GRADE = "16550"


class Intel16550A(Intel16450):
    """Corrected 16550A with a functional 16-byte FIFO."""

    REVISION = "16550A"
    HAS_FIFO = True
    FIFO_SIZE = 16
    FIFO_RELIABLE = True
    IIR_FIFO_BITS = 0xC0
    INTR_LEVEL_SENSITIVE = True
    TEMT_REQUIRES_HOLDING_EMPTY = True
    BUS_TIMING_GRADE = "16550A"


class TexasInstrumentsTL16C550B(Intel16550A):
    """TI TL16C550B-compatible 16550-family UART.

    TI documents this device as a functional upgrade of the TL16C450.
    The TL16C550B adds the 16-byte FIFOs but retains the conventional
    modem-control interface.
    """

    REVISION = "TL16C550B"
    HAS_AUTO_FLOW = False
    BUS_TIMING_GRADE = "TL16C550B"


class TexasInstrumentsTL16C550C(TexasInstrumentsTL16C550B):
    """TI TL16C550C with programmable automatic RTS/CTS flow control."""

    REVISION = "TL16C550C"
    HAS_AUTO_FLOW = True
    BUS_TIMING_GRADE = "TL16C550C"


class Intel16550D(Intel16550A):
    """16550D-compatible identity; common 16550A FIFO behavior."""

    REVISION = "16550D"
    BUS_TIMING_GRADE = "16550D"
