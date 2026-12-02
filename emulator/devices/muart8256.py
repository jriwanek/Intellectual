# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from .device import Device


class Intel8256(Device):
    """Functional Intel 8256AH MUART model.

    The model covers the processor-visible register set, asynchronous UART,
    two parallel ports, five programmable timer/counters, and the eight-level
    interrupt controller.  Pin-level ALE/address/data timing and electrical
    propagation are intentionally outside this functional model.
    """

    name = "intel-8256"

    CR1 = 0x00
    CR2 = 0x01
    CR3 = 0x02
    MODE = 0x03
    PORT1_CONTROL = 0x04
    INTERRUPT_ENABLE = 0x05
    INTERRUPT_ADDRESS = 0x06
    RX_TX_BUFFER = 0x07
    PORT1 = 0x08
    PORT2 = 0x09
    TIMER1 = 0x0A
    TIMER2 = 0x0B
    TIMER3 = 0x0C
    TIMER4 = 0x0D
    TIMER5 = 0x0E
    STATUS = 0x0F

    STATUS_FE = 0x01
    STATUS_OE = 0x02
    STATUS_PE = 0x04
    STATUS_BD = 0x08
    STATUS_TBE = 0x10
    STATUS_TRE = 0x20
    STATUS_RBF = 0x40
    STATUS_INT = 0x80

    # Command register 1.
    CR1_FRQ = 0x01
    CR1_8086 = 0x02
    CR1_BIT1 = 0x04
    CR1_BRKI = 0x08
    CR1_S0 = 0x10
    CR1_S1 = 0x20
    CR1_L0 = 0x40
    CR1_L1 = 0x80

    # Command register 2.
    CR2_BAUD_MASK = 0x0F
    CR2_C0 = 0x10
    CR2_C1 = 0x20
    CR2_EP = 0x40
    CR2_PEN = 0x80

    # Command register 3.
    CR3_RST = 0x01
    CR3_TBRK = 0x02
    CR3_SBRK = 0x04
    CR3_ENO = 0x08
    CR3_NIE = 0x10
    CR3_IAE = 0x20
    CR3_RXE = 0x40
    CR3_SET = 0x80

    # Mode register.
    MODE_P2C_MASK = 0x07
    MODE_CT2 = 0x08
    MODE_CT3 = 0x10
    MODE_TSC = 0x20
    MODE_T24 = 0x40
    MODE_T35 = 0x80

    # Port 2 modes.
    P2_INPUT_INPUT = 0
    P2_INPUT_OUTPUT = 1
    P2_OUTPUT_INPUT = 2
    P2_OUTPUT_OUTPUT = 3
    P2_HANDSHAKE_INPUT = 4
    P2_HANDSHAKE_OUTPUT = 5
    P2_TEST = 7

    # Interrupt levels and their documented sources.
    LEVEL_TIMER1 = 0
    LEVEL_TIMER2 = 1
    LEVEL_EXTERNAL = 2
    LEVEL_TIMER3 = 3
    LEVEL_RECEIVE = 4
    LEVEL_TRANSMIT = 5
    LEVEL_TIMER4 = 6
    LEVEL_TIMER5 = 7

    BAUD_RATES = {
        0x3: 32000,
        0x4: 19200,
        0x5: 9600,
        0x6: 4800,
        0x7: 2400,
        0x8: 1200,
        0x9: 600,
        0xA: 300,
        0xB: 200,
        0xC: 150,
        0xD: 134,
        0xE: 110,
        0xF: 75,
    }

    def __init__(self, *, clock_hz: int = 5_120_000) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = int(clock_hz)
        self._output_observers: list[Callable[[int], None]] = []
        self._interrupt_observers: list[Callable[[bool], None]] = []
        self.rx = deque()
        self.reset()

    @property
    def data_bits(self) -> int:
        return 8 - ((self.cr1 >> 6) & 0x03)

    @property
    def stop_bits(self) -> float:
        return (1.0, 1.5, 2.0, 0.75)[(self.cr1 >> 4) & 0x03]

    @property
    def baud_rate(self) -> float:
        code = self.cr2 & self.CR2_BAUD_MASK
        return float(self.BAUD_RATES.get(code, 0))

    @property
    def timer_frequency(self) -> int:
        return 1000 if self.cr1 & self.CR1_FRQ else 16000

    @property
    def interrupt_pending(self) -> bool:
        return bool(self._pending_interrupts)

    @property
    def interrupt_level(self) -> int | None:
        pending = self._pending_interrupts
        for level in range(8):
            if pending & (1 << level):
                return level
        return None

    @property
    def interrupt_address(self) -> int:
        level = self.interrupt_level
        return 0x08 if level is None else (level * 4) & 0xFF

    def add_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._output_observers:
            self._output_observers.append(observer)

    def add_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _set_pending(self, level: int) -> None:
        if not (self.interrupt_enable & (1 << level)):
            return
        self._pending_interrupts |= 1 << level
        self._notify_interrupt()

    def _notify_interrupt(self) -> None:
        state = self.interrupt_pending
        for observer in tuple(self._interrupt_observers):
            observer(state)

    def _status(self) -> int:
        value = self._status_errors & 0x0F
        if self._tx_buffer is None:
            value |= self.STATUS_TBE
        if self._tx_shift is None:
            value |= self.STATUS_TRE
        if self.rx:
            value |= self.STATUS_RBF
        if self.interrupt_pending:
            value |= self.STATUS_INT
        return value

    def apply_ale(self, address: int, cs: bool) -> None:
        """Latch the processor address and chip-select at the falling ALE edge.

        The 8256 multiplexes its five address inputs with the processor
        address/data bus.  ALE latches AD0-AD4 and CS; subsequent RD/WR
        activity uses those latched values until the next ALE boundary.
        """
        self._bus_address = int(address) & 0x1F
        self._bus_cs = bool(cs)

    @property
    def bus_address(self) -> int:
        return self._bus_address

    @property
    def bus_selected(self) -> bool:
        return self._bus_cs

    def bus_read(self) -> int:
        """Perform a read using the address/CS values latched by ALE."""
        if not self._bus_cs:
            return 0xFF
        return self.read(self._bus_address)

    def bus_write(self, value: int) -> None:
        """Perform a write using the address/CS values latched by ALE."""
        if self._bus_cs:
            self.write(self._bus_address, value)

    def read(self, register: int) -> int:
        register &= 0x0F
        if register == self.CR1:
            return self.cr1
        if register == self.CR2:
            return self.cr2 & 0xFC
        if register == self.CR3:
            return self.cr3 & 0x7E
        if register == self.MODE:
            return self.mode
        if register == self.PORT1_CONTROL:
            return self.port1_control
        if register == self.INTERRUPT_ENABLE:
            return self.interrupt_enable
        if register == self.INTERRUPT_ADDRESS:
            value = self.interrupt_address
            self._acknowledge_interrupt()
            return value
        if register == self.RX_TX_BUFFER:
            if not self.rx:
                return 0
            value = self.rx.popleft()
            if not self.rx:
                self._status_errors &= ~self.STATUS_OE
            return value
        if register == self.PORT1:
            return self._read_port1()
        if register == self.PORT2:
            return self._read_port2()
        if self.TIMER1 <= register <= self.TIMER5:
            return self._timer_read(register - self.TIMER1)
        if register == self.STATUS:
            value = self._status()
            self._status_errors &= ~(self.STATUS_FE | self.STATUS_OE | self.STATUS_PE)
            return value
        return 0

    def peek(self, register: int = 0) -> int:
        register &= 0x0F
        if register == self.STATUS:
            return self._status()
        if register == self.INTERRUPT_ADDRESS:
            return self.interrupt_address
        if register == self.RX_TX_BUFFER:
            return self.rx[0] if self.rx else (self._tx_buffer or 0)
        if register == self.PORT1:
            return self._read_port1()
        if register == self.PORT2:
            return self._read_port2()
        if self.TIMER1 <= register <= self.TIMER5:
            return self._timer_read(register - self.TIMER1)
        return self.read(register)

    def write(self, register: int, value: int) -> None:
        register &= 0x0F
        value &= 0xFF
        if register == self.CR1:
            self.cr1 = value
            return
        if register == self.CR2:
            self.cr2 = value
            return
        if register == self.CR3:
            self._write_cr3(value)
            return
        if register == self.MODE:
            old = self.mode
            self.mode = value
            if (old ^ value) & (self.MODE_T24 | self.MODE_T35):
                self._timer_latch = [None] * 5
            return
        if register == self.PORT1_CONTROL:
            self.port1_control = value
            return
        if register == self.INTERRUPT_ENABLE:
            self.interrupt_enable |= value
            self._notify_interrupt()
            return
        if register == self.INTERRUPT_ADDRESS:
            self.interrupt_enable &= ~value
            self._notify_interrupt()
            return
        if register == self.RX_TX_BUFFER:
            self._write_tx(value)
            return
        if register == self.PORT1:
            self.port1_latch = value
            return
        if register == self.PORT2:
            self._write_port2(value)
            return
        if self.TIMER1 <= register <= self.TIMER5:
            self._timer_write(register - self.TIMER1, value)

    def _write_cr3(self, value: int) -> None:
        mask = value & 0x7F
        old = self.cr3
        if value & self.CR3_SET:
            self.cr3 |= mask
        else:
            self.cr3 &= ~mask
        self.cr3 &= 0x7E
        if (
            (old & self.CR3_TBRK)
            and not (self.cr3 & self.CR3_TBRK)
            and self._break_mode == "continuous"
        ):
            self._break_high_cycles = self._bit_cycles()
        elif not (old & self.CR3_TBRK) and (self.cr3 & self.CR3_TBRK) and self._tx_shift is None:
            self._start_break("continuous")
        if value & self.CR3_RST:
            self._software_reset()

    def _software_reset(self) -> None:
        self._pending_interrupts = 0
        self._in_service = 0
        self._status_errors &= ~(self.STATUS_FE | self.STATUS_OE | self.STATUS_PE | self.STATUS_BD)
        self._tx_shift = None
        self._tx_cycles = 0
        self._tx_buffer = None
        self._break_cycles = 0
        self._break_high_cycles = 0
        self._break_mode = None
        self.cr3 &= ~self.CR3_RST
        self._notify_interrupt()

    def _write_tx(self, value: int) -> None:
        mask = (1 << self.data_bits) - 1
        self._tx_buffer = value & mask
        if (
            self._tx_shift is None
            and self._break_cycles == 0
            and self._break_high_cycles == 0
            and not (self.cr3 & self.CR3_TBRK)
        ):
            self._start_tx()

    def _external_clock_divider(self) -> int:
        code = self.cr2 & self.CR2_BAUD_MASK
        if code == 0x01:
            return 32
        if code == 0x02:
            return 64
        return 1

    def _external_clock_mode(self) -> bool:
        return (self.cr2 & self.CR2_BAUD_MASK) in (0x00, 0x01, 0x02)

    def _start_tx(self) -> None:
        if self._tx_shift is not None or self._tx_buffer is None:
            return
        if self._break_cycles or self._break_high_cycles or (self.cr3 & self.CR3_TBRK):
            return
        if not self._cts and self.stop_bits != 0.75:
            return
        self._tx_shift = self._tx_buffer
        self._tx_buffer = None
        self._tx_cycles = self._character_cycles()

    def _bit_cycles(self) -> int:
        return max(1, round(self.clock_hz / self.baud_rate)) if self.baud_rate else 1

    def _start_break(self, mode: str) -> None:
        self._break_mode = mode
        self._break_cycles = self._character_cycles() if mode == "single" else 0
        self._break_high_cycles = 0

    def _finish_break(self) -> None:
        self._break_high_cycles = self._bit_cycles() * (2 if self._break_mode == "single" else 1)
        self._break_cycles = 0

    def _character_cycles(self) -> int:
        if not self.baud_rate:
            return 1
        bits = 1 + self.data_bits + (1 if self.cr2 & self.CR2_PEN else 0) + self.stop_bits
        return max(1, round(self.clock_hz * bits / self.baud_rate))

    def serial_tx_clock_edge(self) -> None:
        """Apply one rising edge of the external TxC input.

        CR2 baud selections 1H and 2H use external TxC at 32x/64x
        respectively.  With 0H, TxC is a separate 1x baud input.
        Internal baud-generator selections are ignored by this entry point.
        """
        code = self.cr2 & self.CR2_BAUD_MASK
        if code not in (0x00, 0x01, 0x02):
            return
        if self._tx_shift is None:
            self._start_tx()
            if self._tx_shift is None:
                return
        self._external_tx_clocks += 1
        divider = 1 if code == 0 else self._external_clock_divider()
        if self._external_tx_clocks < divider:
            return
        self._external_tx_clocks = 0
        value = self._tx_shift
        self._tx_shift = None
        self._tx_cycles = 0
        for observer in tuple(self._output_observers):
            observer(value)
        self._set_pending(self.LEVEL_TRANSMIT)
        self._start_tx()

    def serial_rx_clock_edge(self, rx_level: bool) -> None:
        """Apply one rising edge of the external RxC input.

        In 1x mode each edge represents a complete serial bit.  In 32x/64x
        mode the edge stream is divided to the selected baud rate and the
        sampled level at the terminal edge is accumulated into a character.
        This is the logical serial-clock boundary; analog edge shape and
        metastability are outside the model.
        """
        code = self.cr2 & self.CR2_BAUD_MASK
        if code not in (0x00, 0x01, 0x02) or not (self.cr3 & self.CR3_RXE):
            return
        self._external_rx_clocks += 1
        divider = 1 if code == 0 else self._external_clock_divider()
        if self._external_rx_clocks < divider:
            return
        self._external_rx_clocks = 0
        bit = 1 if rx_level else 0
        self._external_rx_bits.append(bit)
        frame_bits = (
            1 + self.data_bits + (1 if self.cr2 & self.CR2_PEN else 0) + int(self.stop_bits)
        )
        if len(self._external_rx_bits) < frame_bits:
            return
        bits = self._external_rx_bits[:frame_bits]
        self._external_rx_bits.clear()
        if bits[0] != 0 or bits[-1] != 1:
            self.receive_byte(0, framing_error=True)
            return
        value = sum(bits[index + 1] << index for index in range(self.data_bits))
        parity_error = False
        if self.cr2 & self.CR2_PEN:
            parity = bits[1 + self.data_bits]
            ones = value.bit_count() + parity
            parity_error = bool(ones & 1) == bool(self.cr2 & self.CR2_EP)
        self.receive_byte(value, parity_error=parity_error)

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        self._tick_timers(cycles)
        remaining = cycles
        if self._break_cycles:
            self._break_cycles -= remaining
            if self._break_cycles > 0:
                return
            remaining = 0
            self._finish_break()
        if self._break_high_cycles:
            self._break_high_cycles -= remaining
            if self._break_high_cycles > 0:
                return
            self._break_high_cycles = 0
            self._break_mode = None
            self._start_tx()
            return
        if self._tx_shift is None:
            if (self.cr3 & self.CR3_SBRK) and self._tx_buffer is not None:
                self.cr3 &= ~self.CR3_SBRK
                self._start_break("single")
                return
            self._start_tx()
            return
        self._tx_cycles -= remaining
        if self._tx_cycles > 0:
            return
        value = self._tx_shift
        self._tx_shift = None
        self._tx_cycles = 0
        if self.cr3 & self.CR3_TBRK:
            self._start_break("single") if (self.cr3 & self.CR3_SBRK) else self._start_break(
                "continuous"
            )
            return
        if self.cr3 & self.CR3_SBRK:
            self.cr3 &= ~self.CR3_SBRK
            self._start_break("single")
            return
        for observer in tuple(self._output_observers):
            observer(value)
        self._set_pending(self.LEVEL_TRANSMIT)
        self._start_tx()

    def receive_byte(
        self,
        value: int,
        *,
        parity_error: bool = False,
        framing_error: bool = False,
        break_detect: bool = False,
    ) -> None:
        if break_detect:
            self._status_errors |= self.STATUS_BD
            self._set_pending(self.LEVEL_RECEIVE)
            return
        if not (self.cr3 & self.CR3_RXE):
            return
        mask = (1 << self.data_bits) - 1
        if self.rx:
            self._status_errors |= self.STATUS_OE
        self.rx.append(value & mask)
        if parity_error:
            self._status_errors |= self.STATUS_PE
        if framing_error:
            self._status_errors |= self.STATUS_FE
        self._set_pending(self.LEVEL_RECEIVE)

    def set_cts(self, asserted: bool) -> None:
        previous = self._cts
        self._cts = bool(asserted)
        if not previous and self._cts:
            self._start_tx()
        elif previous and not self._cts and self._tx_buffer is not None:
            self._start_tx()

    def set_port1_inputs(self, value: int) -> None:
        value &= 0xFF
        previous = self.port1_inputs
        self.port1_inputs = value
        changed = previous ^ value
        if self.cr1 & self.CR1_BIT1 and (changed & 0x80) and (value & 0x80):
            self._set_pending(self.LEVEL_TIMER2)
        if self.mode & self.MODE_TSC and (previous & 0x20) and not (value & 0x20):
            self._trigger_timer5()
        if self.cr1 & self.CR1_BRKI and not (value & 0x40) and self._tx_shift is not None:
            self._status_errors |= self.STATUS_BD
            self._set_pending(self.LEVEL_TRANSMIT)
        for bit, timer in ((0x04, 1), (0x08, 2)):
            if (
                (self.mode & (self.MODE_CT2 if timer == 1 else self.MODE_CT3))
                and (changed & bit)
                and (value & bit)
            ):
                self.event_pulse(timer)

    def set_port2_inputs(self, value: int) -> None:
        self.port2_inputs = value & 0xFF
        if (self.mode & self.MODE_P2C_MASK) == self.P2_HANDSHAKE_INPUT:
            self._port2_ibf = False

    def strobe_port2(self, value: int) -> None:
        if (self.mode & self.MODE_P2C_MASK) != self.P2_HANDSHAKE_INPUT:
            return
        self.port2_inputs = value & 0xFF
        self._port2_ibf = True
        self._set_pending(self.LEVEL_TIMER5)

    def acknowledge_port2(self) -> None:
        if (self.mode & self.MODE_P2C_MASK) == self.P2_HANDSHAKE_OUTPUT:
            self._port2_obf = False
            self._set_pending(self.LEVEL_TIMER5)

    def event_pulse(self, timer: int) -> None:
        index = int(timer) - 1
        if index not in (1, 2):
            raise ValueError("8256 event timer must be 2 or 3")
        if not (self.mode & (self.MODE_CT2 if index == 1 else self.MODE_CT3)):
            return
        self._decrement_timer(index)

    def _timer_frequency(self) -> float:
        return float(self.timer_frequency)

    def _tick_timers(self, cycles: int) -> None:
        if not cycles:
            return
        self._timer_accumulator += cycles * self._timer_frequency() / self.clock_hz
        ticks = int(self._timer_accumulator)
        self._timer_accumulator -= ticks
        for _ in range(ticks):
            for index in range(5):
                if index in (1, 2) and (
                    self.mode & (self.MODE_CT2 if index == 1 else self.MODE_CT3)
                ):
                    continue
                if index == 3 and (self.mode & self.MODE_T24):
                    continue
                if index == 4 and (self.mode & self.MODE_T35):
                    continue
                self._decrement_timer(index)

    def _decrement_timer(self, index: int) -> None:
        if not self._timer_running[index]:
            return
        if self._timer_counts[index] == 0:
            self._timer_counts[index] = 0xFF
        else:
            self._timer_counts[index] -= 1
        if self._timer_counts[index] != 0:
            return
        if index == 0:
            self._set_pending(self.LEVEL_TIMER1)
        elif index == 1:
            self._set_pending(self.LEVEL_TIMER2)
        elif index == 2:
            self._set_pending(self.LEVEL_TIMER3)
        elif index == 3:
            self._set_pending(self.LEVEL_TIMER4)
        elif index == 4:
            self._set_pending(self.LEVEL_TIMER5)
        # All counter/timer interrupt levels self-disable when their terminal
        # count generates the request.  Cascaded operation is represented by
        # the paired counters; exact transistor-level carry timing is outside
        # this functional model.
        if index == 1 and (self.mode & self.MODE_T24):
            if self._timer_counts[3] > 0:
                self._timer_counts[3] -= 1
        elif index == 2 and (self.mode & self.MODE_T35):
            if self._timer_counts[4] > 0:
                self._timer_counts[4] -= 1
        self.interrupt_enable &= ~(1 << (self.LEVEL_TIMER1 + index))

    def _timer_write(self, index: int, value: int) -> None:
        if index < 0 or index > 4:
            return
        self._timer_counts[index] = value & 0xFF
        self._timer_running[index] = True
        if index == 4 and (self.mode & self.MODE_TSC):
            self._timer5_save = value & 0xFF
            self._timer_running[index] = False
        self._timer_latch = [None] * 5

    def _timer_read(self, index: int) -> int:
        latched = self._timer_latch[index]
        if latched is not None:
            self._timer_latch[index] = None
            return latched
        if index in (3, 4) and (
            (index == 3 and self.mode & self.MODE_T24) or (index == 4 and self.mode & self.MODE_T35)
        ):
            low = 1 if index == 3 else 2
            self._timer_latch[index] = self._timer_counts[low]
        return self._timer_counts[index]

    def _trigger_timer5(self) -> None:
        if not (self.mode & self.MODE_TSC):
            return
        self._timer_counts[4] = self._timer5_save
        self._timer_running[4] = True
        if self.mode & self.MODE_T35:
            self._timer_counts[2] = 0xFF
            self._timer_running[2] = True

    def _port1_direction(self, bit: int) -> bool:
        return bool(self.port1_control & (1 << bit))

    def _read_port1(self) -> int:
        result = 0
        for bit in range(8):
            if self._port1_direction(bit):
                result |= self.port1_latch & (1 << bit)
            else:
                result |= self.port1_inputs & (1 << bit)
        return result

    def _read_port2(self) -> int:
        mode = self.mode & self.MODE_P2C_MASK
        if mode == self.P2_HANDSHAKE_INPUT:
            return self.port2_inputs
        if mode == self.P2_HANDSHAKE_OUTPUT:
            return self.port2_latch
        result = 0
        if mode in (self.P2_OUTPUT_INPUT, self.P2_OUTPUT_OUTPUT):
            result |= self.port2_latch & 0xF0
        else:
            result |= self.port2_inputs & 0xF0
        if mode in (self.P2_INPUT_OUTPUT, self.P2_OUTPUT_OUTPUT):
            result |= self.port2_latch & 0x0F
        else:
            result |= self.port2_inputs & 0x0F
        return result

    def _write_port2(self, value: int) -> None:
        mode = self.mode & self.MODE_P2C_MASK
        if mode in (self.P2_OUTPUT_INPUT, self.P2_OUTPUT_OUTPUT, self.P2_INPUT_OUTPUT):
            self.port2_latch = value & 0xFF
        elif mode == self.P2_HANDSHAKE_OUTPUT:
            self.port2_latch = value & 0xFF
            self._port2_obf = True

    def _acknowledge_interrupt(self) -> None:
        level = self.interrupt_level
        if level is None:
            return
        self._pending_interrupts &= ~(1 << level)
        if self.cr3 & self.CR3_NIE:
            self._in_service |= 1 << level
        self._notify_interrupt()

    def end_of_interrupt(self) -> None:
        level = self._highest_in_service()
        if level is not None:
            self._in_service &= ~(1 << level)
            self._notify_interrupt()

    def external_interrupt(self, asserted: bool = True) -> None:
        if asserted:
            self._set_pending(self.LEVEL_EXTERNAL)
        else:
            self._pending_interrupts &= ~(1 << self.LEVEL_EXTERNAL)
            self._notify_interrupt()

    def reset(self) -> None:
        self.cr1 = 0
        self.cr2 = 0
        self.cr3 = 0
        self.mode = 0
        self.port1_control = 0
        self.interrupt_enable = 0
        self._pending_interrupts = 0
        self._in_service = 0
        self.port1_latch = 0
        self.port1_inputs = 0
        self.port2_latch = 0
        self.port2_inputs = 0
        self._port2_ibf = False
        self._port2_obf = False
        self._status_errors = 0
        self._tx_buffer: int | None = None
        self._tx_shift: int | None = None
        self._tx_cycles = 0
        self._external_tx_clocks = 0
        self._external_rx_clocks = 0
        self._external_rx_bits: list[int] = []
        self._break_cycles = 0
        self._break_high_cycles = 0
        self._break_mode = None
        self._cts = True
        self._timer_counts = [0] * 5
        self._timer_running = [False] * 5
        self._timer5_save = 0
        self._timer_latch: list[int | None] = [None] * 5
        self._timer_accumulator = 0.0
        self.rx.clear()
        self._bus_address = 0
        self._bus_cs = False
        self._notify_interrupt()

    def _highest_in_service(self) -> int | None:
        for level in range(8):
            if self._in_service & (1 << level):
                return level
        return None

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "bus_address": self._bus_address,
            "bus_cs": self._bus_cs,
            "cr1": self.cr1,
            "cr2": self.cr2,
            "cr3": self.cr3,
            "mode": self.mode,
            "port1_control": self.port1_control,
            "interrupt_enable": self.interrupt_enable,
            "pending_interrupts": self._pending_interrupts,
            "in_service": self._in_service,
            "port1_latch": self.port1_latch,
            "port1_inputs": self.port1_inputs,
            "port2_latch": self.port2_latch,
            "port2_inputs": self.port2_inputs,
            "port2_ibf": self._port2_ibf,
            "port2_obf": self._port2_obf,
            "status_errors": self._status_errors,
            "rx": bytes(self.rx),
            "tx_buffer": self._tx_buffer,
            "tx_shift": self._tx_shift,
            "tx_cycles": self._tx_cycles,
            "external_tx_clocks": self._external_tx_clocks,
            "external_rx_clocks": self._external_rx_clocks,
            "external_rx_bits": list(self._external_rx_bits),
            "break_cycles": self._break_cycles,
            "break_high_cycles": self._break_high_cycles,
            "break_mode": self._break_mode,
            "cts": self._cts,
            "timer_counts": list(self._timer_counts),
            "timer_running": list(self._timer_running),
            "timer5_save": self._timer5_save,
            "timer_accumulator": self._timer_accumulator,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        self._bus_address = int(state.get("bus_address", 0)) & 0x1F
        self._bus_cs = bool(state.get("bus_cs", False))
        if self.clock_hz <= 0:
            raise ValueError("invalid 8256 clock frequency")
        self.cr1 = int(state.get("cr1", 0)) & 0xFF
        self.cr2 = int(state.get("cr2", 0)) & 0xFF
        self.cr3 = int(state.get("cr3", 0)) & 0x7E
        self.mode = int(state.get("mode", 0)) & 0xFF
        self.port1_control = int(state.get("port1_control", 0)) & 0xFF
        self.interrupt_enable = int(state.get("interrupt_enable", 0)) & 0xFF
        self._pending_interrupts = int(state.get("pending_interrupts", 0)) & 0xFF
        self._in_service = int(state.get("in_service", 0)) & 0xFF
        self.port1_latch = int(state.get("port1_latch", 0)) & 0xFF
        self.port1_inputs = int(state.get("port1_inputs", 0)) & 0xFF
        self.port2_latch = int(state.get("port2_latch", 0)) & 0xFF
        self.port2_inputs = int(state.get("port2_inputs", 0)) & 0xFF
        self._port2_ibf = bool(state.get("port2_ibf", False))
        self._port2_obf = bool(state.get("port2_obf", False))
        self._status_errors = int(state.get("status_errors", 0)) & 0x0F
        self.rx.clear()
        self.rx.extend(bytes(state.get("rx", b"")))
        self._tx_buffer = state.get("tx_buffer")
        self._tx_shift = state.get("tx_shift")
        self._tx_cycles = max(0, int(state.get("tx_cycles", 0)))
        self._external_tx_clocks = max(0, int(state.get("external_tx_clocks", 0)))
        self._external_rx_clocks = max(0, int(state.get("external_rx_clocks", 0)))
        self._external_rx_bits = [int(v) & 1 for v in state.get("external_rx_bits", [])]
        self._break_cycles = max(0, int(state.get("break_cycles", 0)))
        self._break_high_cycles = max(0, int(state.get("break_high_cycles", 0)))
        self._break_mode = state.get("break_mode")
        self._cts = bool(state.get("cts", True))
        self._timer_counts = [int(v) & 0xFF for v in state.get("timer_counts", [0] * 5)]
        self._timer_running = [bool(v) for v in state.get("timer_running", [False] * 5)]
        self._timer5_save = int(state.get("timer5_save", 0)) & 0xFF
        self._timer_latch = [None] * 5
        self._timer_accumulator = float(state.get("timer_accumulator", 0.0))
        self._notify_interrupt()


class Intel8256IOAdapter(Device):
    """Simple processor-I/O adapter for an Intel8256 instance."""

    name = "intel-8256-io-adapter"

    def __init__(self, device: Intel8256 | None = None, *, base_port: int = 0) -> None:
        self.device = device or Intel8256()
        self.base_port = int(base_port) & 0xFFFF

    def read(self, port: int) -> int:
        return self.device.read((int(port) - self.base_port) & 0x0F)

    def write(self, port: int, value: int) -> None:
        self.device.write((int(port) - self.base_port) & 0x0F, value)

    def peek(self, port: int = 0) -> int:
        return self.device.peek((int(port) - self.base_port) & 0x0F)

    def tick(self, cycles: int) -> None:
        self.device.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        self.base_port = int(state.get("base_port", self.base_port)) & 0xFFFF
        self.device.load_state(dict(state.get("device", {})))
