# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.cpu.intel8080.cpu import Intel8080
from emulator.cpu.intel8080.timing import (
    Intel8080MachineCycle,
    Intel8080State,
    Intel8080StatusBit,
    decode_status,
    instruction_timing,
    iter_timing_events,
    status_word,
)
from emulator.devices.mcs80 import MCS80Bus


def test_status_words_match_documented_8080_machine_cycle_bits():
    assert status_word(Intel8080MachineCycle.FETCH) == 0xA2
    assert status_word(Intel8080MachineCycle.MEMORY_READ) == 0x82
    assert status_word(Intel8080MachineCycle.MEMORY_WRITE) == 0x02
    assert status_word(Intel8080MachineCycle.STACK_READ) == 0x86
    assert status_word(Intel8080MachineCycle.STACK_WRITE) == 0x04
    assert status_word(Intel8080MachineCycle.INPUT) == 0x42
    assert status_word(Intel8080MachineCycle.OUTPUT) == 0x10
    assert status_word(Intel8080MachineCycle.INTERRUPT) == 0x23
    assert status_word(Intel8080MachineCycle.HALT) == 0x8A
    assert status_word(Intel8080MachineCycle.HALT_INTERRUPT) == 0x2B


def test_nop_timing_trace_has_fetch_t1_t2_t3_t4():
    events = list(iter_timing_events(instruction_timing(0x00), address=0x1234))
    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
        Intel8080State.T4,
    ]
    assert all(event.cycle == Intel8080MachineCycle.FETCH for event in events)
    assert events[0].sync
    assert events[2].dbin
    assert not events[2].write
    assert events[0].address == 0x1234


def test_mvi_a_trace_has_fetch_and_memory_read():
    timing = instruction_timing(0x3E)
    events = list(iter_timing_events(timing, address=0x2000))
    assert [event.cycle for event in events] == [
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.FETCH,
        Intel8080MachineCycle.MEMORY_READ,
        Intel8080MachineCycle.MEMORY_READ,
        Intel8080MachineCycle.MEMORY_READ,
    ]
    assert events[-1].dbin


def test_ready_low_inserts_wait_state_before_t3():
    timing = instruction_timing(0x3E)
    events = list(iter_timing_events(timing, ready=iter([False, True, True])))
    states = [event.state for event in events[:6]]
    assert states == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.WAIT,
        Intel8080State.T3,
        Intel8080State.T4,
        Intel8080State.T1,
    ]
    assert events[2].wait and not events[2].ready


def test_memory_write_trace_asserts_write_without_dbin():
    timing = instruction_timing(0x77)  # MOV M,A
    events = list(iter_timing_events(timing, address=0x4000))
    write_t3 = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.MEMORY_WRITE and event.state == Intel8080State.T3
    ][0]
    assert write_t3.write
    assert not write_t3.dbin


def test_all_opcode_metadata_still_has_matching_machine_cycle_count():
    for opcode in range(256):
        timing = instruction_timing(opcode)
        assert timing.cycles == len(timing.machine_cycles)
        assert sum(1 for _ in iter_timing_events(timing)) >= 3


def test_timed_step_binds_fetch_transaction_to_fetch_t3():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x00
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    result, events = cpu.timed_step()
    assert result == 1
    fetch = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.FETCH and event.state == Intel8080State.T3
    ][0]
    assert fetch.operation == "read"
    assert fetch.address == 0x1000
    assert fetch.data == 0x00


def test_timed_step_binds_mvi_operand_memory_read():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    _, events = cpu.timed_step()
    reads = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.MEMORY_READ and event.state == Intel8080State.T3
    ]
    assert len(reads) == 1
    assert reads[0].address == 0x1001
    assert reads[0].data == 0xA5
    assert reads[0].operation == "read"


def test_timed_step_binds_memory_write_transaction():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x77,))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h = 0x20
    cpu.l = 0x00
    cpu.a = 0x5A
    _, events = cpu.timed_step()
    writes = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.MEMORY_WRITE and event.state == Intel8080State.T3
    ]
    assert len(writes) == 1
    assert writes[0].address == 0x2000
    assert writes[0].data == 0x5A
    assert writes[0].operation == "write"


def test_timed_step_preserves_real_bus_wait_transaction_metadata():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    _, events = cpu.timed_step()
    assert [event.operation for event in events if event.state == Intel8080State.T3] == [
        "read",
        "read",
    ]


def test_stateful_timed_instruction_executes_bus_transaction_at_t3():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    assert cpu.pc == 0x1000
    assert bus.program[0x1001] == 0xA5
    events = []
    while not session.complete:
        event = session.step()
        events.append(event)
        if event.state == Intel8080State.T3 and event.cycle == Intel8080MachineCycle.FETCH:
            assert cpu.pc == 0x1000
    assert cpu.a == 0xA5
    assert cpu.pc == 0x1002
    assert [event.operation for event in events if event.state == Intel8080State.T3] == [
        "read",
        "read",
    ]


def test_stateful_timed_memory_write_occurs_before_architectural_commit():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x77
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h = 0x20
    cpu.l = 0x00
    cpu.a = 0x5A
    session = cpu.begin_timed_instruction()
    seen_write = False
    while not session.complete:
        event = session.step()
        if event.state == Intel8080State.T3 and event.cycle == Intel8080MachineCycle.MEMORY_WRITE:
            seen_write = True
            assert bus.program[0x2000] == 0x5A
    assert seen_write
    assert cpu.pc == 0x1001


def test_stateful_timed_instruction_inserts_persistent_wait_states():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()

    events = []
    for _ in range(4):
        event = session.step(ready=False)
        events.append(event)
        if event.state == Intel8080State.T2:
            break
    assert [event.state for event in events] == [Intel8080State.T1, Intel8080State.T2]

    waits = []
    waits.append(session.step(ready=False))
    waits.append(session.step(ready=False))
    assert all(event.state == Intel8080State.WAIT for event in waits)
    assert all(not event.ready and event.wait for event in waits)

    event = session.step(ready=True)
    assert event.state == Intel8080State.WAIT
    event = session.step(ready=True)
    assert event.state == Intel8080State.T3
    assert event.operation == "read"


def test_stateful_timed_instruction_uses_bus_ready_by_default():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    bus.ready = False
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    assert session.step().state == Intel8080State.T1
    assert session.step().state == Intel8080State.T2
    assert session.step().state == Intel8080State.WAIT
    bus.ready = True
    assert session.step().state == Intel8080State.WAIT
    assert session.step().state == Intel8080State.T3


def test_native_timed_mvi_updates_register_only_at_operand_t3_and_commit():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    seen_operand = False
    while not session.complete:
        event = session.step()
        if event.cycle == Intel8080MachineCycle.MEMORY_READ and event.state == Intel8080State.T3:
            seen_operand = True
            assert cpu.a == 0
            assert cpu.pc == 0x1000
    assert seen_operand
    assert cpu.a == 0xA5
    assert cpu.pc == 0x1002


def test_native_timed_mov_register_has_no_planning_replay_bus():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x78  # MOV A,B
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.b = 0x5A
    session = cpu.begin_timed_instruction()
    events = session.run()
    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
        Intel8080State.T4,
        Intel8080State.T5,
    ]
    assert cpu.a == 0x5A
    assert cpu.pc == 0x1001


def test_native_timed_mvi_memory_writes_at_memory_write_t3():
    bus = MCS80Bus()
    bus.program[0x1000:0x1002] = bytes((0x36, 0xA5))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h = 0x20
    cpu.l = 0x00
    session = cpu.begin_timed_instruction()
    while not session.complete:
        event = session.step()
        if event.cycle == Intel8080MachineCycle.MEMORY_WRITE and event.state == Intel8080State.T3:
            assert bus.program[0x2000] == 0xA5
    assert cpu.pc == 0x1002


def test_native_timed_slice_matches_documented_state_count():
    opcodes = [0x00, 0x78, 0x7E, 0x77, 0x36, 0x04, 0x35, 0x34, 0x86, 0x80, 0xBE, 0xC6, 0xFE]
    for opcode in opcodes:
        bus = MCS80Bus()
        bus.program[0x1000] = opcode
        bus.program[0x1001] = 0x23
        bus.program[0x1002] = 0x01
        bus.program[0x2300] = 0x11
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.h, cpu.l, cpu.a, cpu.b = 0x23, 0x00, 0x40, 0x11
        session = cpu.begin_timed_instruction()
        events = session.run()
        assert len(events) == instruction_timing(opcode).states


def test_native_timed_inr_dcr_register_commits_flags_without_touching_carry():
    for opcode, initial, expected, expected_ac in (
        (0x04, 0x0F, 0x10, 1),
        (0x05, 0x10, 0x0F, 0),  # borrow out of bit 3 clears AC
        (0x05, 0x01, 0x00, 1),  # no borrow out of bit 3 sets AC
    ):
        bus = MCS80Bus()
        bus.program[0x1000] = opcode
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.b = initial
        cpu.carry = 1
        session = cpu.begin_timed_instruction()
        session.run()
        assert cpu.b == expected
        assert cpu.auxiliary_carry == expected_ac
        assert cpu.carry == 1
        assert cpu.pc == 0x1001


def test_native_timed_alu_register_and_immediate_match_functional_results():
    for opcode, a, operand in (
        (0x80, 0x12, 0x23),
        (0x91, 0x40, 0x01),
        (0xA2, 0xF0, 0x0F),
        (0xB8, 0x20, 0x20),
        (0xC6, 0x12, 0x34),
        (0xDE, 0x40, 0x01),
    ):
        bus = MCS80Bus()
        bus.program[0x1000] = opcode
        bus.program[0x1001] = operand
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.a = a
        cpu.b = operand
        cpu.carry = 1
        expected = Intel8080(MCS80Bus())
        expected.a = a
        expected.b = operand
        expected.carry = 1
        expected.bus.program[0x1000] = opcode
        expected.bus.program[0x1001] = operand
        expected.pc = 0x1000
        expected.step()
        session = cpu.begin_timed_instruction()
        session.run()
        assert (cpu.a, cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (
            expected.a,
            expected.sign,
            expected.zero,
            expected.auxiliary_carry,
            expected.parity,
            expected.carry,
        )


def test_native_timed_register_pair_and_direct_memory_state_counts_and_effects():
    cases = [
        (0x01, bytes((0x01, 0x34, 0x12)), 10),
        (0x03, bytes((0x03,)), 5),
        (0x02, bytes((0x02,)), 7),
        (0x0A, bytes((0x0A,)), 7),
        (0x32, bytes((0x32, 0x00, 0x20)), 13),
        (0x3A, bytes((0x3A, 0x00, 0x20)), 13),
        (0x22, bytes((0x22, 0x00, 0x20)), 16),
        (0x2A, bytes((0x2A, 0x00, 0x20)), 16),
    ]
    for opcode, program, states in cases:
        bus = MCS80Bus()
        bus.program[0x1000 : 0x1000 + len(program)] = program
        bus.program[0x2000] = 0x56
        bus.program[0x2001] = 0x34
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.sp = 0x1234
        cpu.a = 0xA5
        cpu.b, cpu.c = 0x10, 0xFF
        session = cpu.begin_timed_instruction()
        events = session.run()
        assert len(events) == states
        assert len(events) == instruction_timing(opcode).states


def test_native_timed_lxi_commits_pair_at_second_operand_t3():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0x21, 0x34, 0x12))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    seen = False
    while not session.complete:
        event = session.step()
        if (
            event.cycle == Intel8080MachineCycle.MEMORY_READ
            and event.state == Intel8080State.T3
            and event.address == 0x1002
        ):
            seen = True
            assert (cpu.h, cpu.l) == (0x12, 0x34)
    assert seen
    assert cpu.pc == 0x1003


def test_native_timed_stax_ldax_use_register_pair_address():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x02
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.b, cpu.c, cpu.a = 0x20, 0x10, 0x5A
    session = cpu.begin_timed_instruction()
    events = session.run()
    write = [
        e
        for e in events
        if e.state == Intel8080State.T3 and e.cycle == Intel8080MachineCycle.MEMORY_WRITE
    ][0]
    assert write.address == 0x2010
    assert write.data == 0x5A
    assert bus.program[0x2010] == 0x5A

    bus.program[0x1000] = 0x0A
    bus.program[0x2010] = 0xC3
    cpu.a = 0
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    events = session.run()
    read = [
        e
        for e in events
        if e.state == Intel8080State.T3 and e.cycle == Intel8080MachineCycle.MEMORY_READ
    ][0]
    assert read.address == 0x2010
    assert cpu.a == 0xC3


def test_native_timed_shld_and_lhld_transfer_both_bytes():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0x22, 0x00, 0x20))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h, cpu.l = 0x12, 0x34
    session = cpu.begin_timed_instruction()
    events = session.run()
    writes = [
        e
        for e in events
        if e.state == Intel8080State.T3 and e.cycle == Intel8080MachineCycle.MEMORY_WRITE
    ]
    assert [(e.address, e.data) for e in writes] == [(0x2000, 0x34), (0x2001, 0x12)]

    bus.program[0x1000:0x1003] = bytes((0x2A, 0x00, 0x20))
    bus.program[0x2000:0x2002] = bytes((0x78, 0x56))
    cpu.h, cpu.l = 0, 0
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    events = session.run()
    reads = [
        e
        for e in events
        if e.state == Intel8080State.T3 and e.cycle == Intel8080MachineCycle.MEMORY_READ
    ]
    assert [(e.address, e.data) for e in reads[-2:]] == [(0x2000, 0x78), (0x2001, 0x56)]
    assert (cpu.h, cpu.l) == (0x56, 0x78)


def _run_native_session(cpu):
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    return events


def test_native_timed_dad_updates_hl_and_only_carry():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x19  # DAD D
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h, cpu.l = 0x12, 0x34
    cpu.d, cpu.e = 0xED, 0xCC
    cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity = 1, 0, 1, 0
    events = _run_native_session(cpu)
    assert cpu.h == 0x00 and cpu.l == 0x00
    assert cpu.carry == 1
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity) == (1, 0, 1, 0)
    assert len(events) == 10


def test_native_timed_dad_sets_carry_on_16_bit_overflow():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x29  # DAD H
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h, cpu.l = 0x90, 0x00
    cpu.carry = 0
    events = _run_native_session(cpu)
    assert (cpu.h, cpu.l) == (0x20, 0x00)
    assert cpu.carry == 1
    assert len(events) == 10


def test_native_timed_pchl_commits_program_counter_from_hl():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xE9
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h, cpu.l = 0x34, 0x56
    events = _run_native_session(cpu)
    assert cpu.pc == 0x3456
    assert len(events) == 5


def test_native_timed_sphl_commits_stack_pointer_from_hl():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xF9
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.h, cpu.l = 0x78, 0x9A
    events = _run_native_session(cpu)
    assert cpu.sp == 0x789A
    assert len(events) == 5


def test_native_timed_xchg_swaps_de_hl():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xEB
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.d, cpu.e = 0x12, 0x34
    cpu.h, cpu.l = 0xAB, 0xCD
    events = _run_native_session(cpu)
    assert (cpu.d, cpu.e, cpu.h, cpu.l) == (0xAB, 0xCD, 0x12, 0x34)
    assert len(events) == 4


def test_native_timed_push_uses_high_then_low_stack_writes():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xE5  # PUSH H
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    cpu.h = 0x12
    cpu.l = 0x34
    session = cpu.begin_timed_instruction()
    events = session.run()
    writes = [
        event for event in events if event.state == Intel8080State.T3 and event.operation == "write"
    ]
    assert [(event.address, event.data) for event in writes] == [(0x1FFF, 0x12), (0x1FFE, 0x34)]
    assert cpu.sp == 0x1FFE
    assert cpu.pc == 0x1001
    assert bus.program[0x1FFF] == 0x12
    assert bus.program[0x1FFE] == 0x34
    assert len(events) == 11


def test_native_timed_push_psw_encodes_flags():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xF5  # PUSH PSW
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    cpu.a = 0xA5
    cpu.sign = 1
    cpu.zero = 0
    cpu.auxiliary_carry = 1
    cpu.parity = 0
    cpu.carry = 1
    session = cpu.begin_timed_instruction()
    session.run()
    assert bus.program[0x1FFF] == 0xA5
    assert bus.program[0x1FFE] == 0x93


def test_native_timed_pop_reads_low_then_high_and_updates_pair_after_reads():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xC1  # POP B
    bus.program[0x2000] = 0x34
    bus.program[0x2001] = 0x12
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
        if (
            events[-1].cycle == Intel8080MachineCycle.STACK_READ
            and events[-1].state == Intel8080State.T3
        ):
            if events[-1].address == 0x2000:
                assert cpu.b == 0
                assert cpu.c == 0
    reads = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.STACK_READ
        and event.state == Intel8080State.T3
        and event.operation == "read"
    ]
    assert [(event.address, event.data) for event in reads] == [(0x2000, 0x34), (0x2001, 0x12)]
    assert (cpu.b, cpu.c) == (0x12, 0x34)
    assert cpu.sp == 0x2002
    assert cpu.pc == 0x1001
    assert len(events) == 10


def test_native_timed_pop_psw_restores_accumulator_and_flags():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xF1  # POP PSW
    bus.program[0x2000] = 0xD7
    bus.program[0x2001] = 0xA5
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    session = cpu.begin_timed_instruction()
    session.run()
    assert cpu.a == 0xA5
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (1, 1, 1, 1, 1)
    assert cpu.sp == 0x2002


def test_native_timed_xthl_exchanges_stack_top_without_changing_sp():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xE3  # XTHL
    bus.program[0x2000] = 0xF0
    bus.program[0x2001] = 0x0D
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    cpu.h = 0x0B
    cpu.l = 0x3C
    session = cpu.begin_timed_instruction()
    events = session.run()
    assert (cpu.h, cpu.l) == (0x0D, 0xF0)
    assert cpu.sp == 0x2000
    assert bus.program[0x2000] == 0x3C
    assert bus.program[0x2001] == 0x0B
    writes = [
        event for event in events if event.state == Intel8080State.T3 and event.operation == "write"
    ]
    assert [(event.address, event.data) for event in writes] == [(0x2000, 0x3C), (0x2001, 0x0B)]
    assert len(events) == 18


def test_native_timed_jmp_fetches_target_and_commits_pc():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0xC3, 0x56, 0x34))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    events = cpu.begin_timed_instruction().run()
    reads = [
        event for event in events if event.state == Intel8080State.T3 and event.operation == "read"
    ]
    assert [(event.address, event.data) for event in reads] == [
        (0x1000, 0xC3),
        (0x1001, 0x56),
        (0x1002, 0x34),
    ]
    assert cpu.pc == 0x3456
    assert len(events) == 10


def test_native_timed_conditional_jmp_preserves_sequential_pc_when_false():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0xCA, 0x56, 0x34))  # JZ
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.zero = 0
    events = cpu.begin_timed_instruction().run()
    assert cpu.pc == 0x1003
    assert len(events) == 10


def test_native_timed_call_pushes_return_address_and_targets_subroutine():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0xCD, 0x56, 0x34))
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    events = cpu.begin_timed_instruction().run()
    writes = [
        event for event in events if event.state == Intel8080State.T3 and event.operation == "write"
    ]
    assert [(event.address, event.data) for event in writes] == [(0x1FFF, 0x10), (0x1FFE, 0x03)]
    assert cpu.pc == 0x3456
    assert cpu.sp == 0x1FFE
    assert len(events) == 17


def test_native_timed_conditional_call_not_taken_consumes_eleven_states_without_stack_write():
    bus = MCS80Bus()
    bus.program[0x1000:0x1003] = bytes((0xC4, 0x56, 0x34))  # CNC
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    cpu.zero = 1
    events = cpu.begin_timed_instruction().run()
    assert not any(event.operation == "write" for event in events)
    assert cpu.pc == 0x1003
    assert cpu.sp == 0x2000
    assert len(events) == 11


def test_native_timed_ret_pops_target_and_updates_stack_pointer():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xC9
    bus.program[0x2000] = 0x56
    bus.program[0x2001] = 0x34
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    events = cpu.begin_timed_instruction().run()
    reads = [
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.STACK_READ and event.state == Intel8080State.T3
    ]
    assert [(event.address, event.data) for event in reads] == [(0x2000, 0x56), (0x2001, 0x34)]
    assert cpu.pc == 0x3456
    assert cpu.sp == 0x2002
    assert len(events) == 10


def test_native_timed_conditional_ret_not_taken_is_five_states():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xC0  # RNZ
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.zero = 1
    events = cpu.begin_timed_instruction().run()
    assert cpu.pc == 0x1001
    assert cpu.sp == 0
    assert len(events) == 5


def test_native_timed_rst_pushes_pc_and_targets_vector():
    bus = MCS80Bus()
    bus.program[0x1000] = 0xEF  # RST 5
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.sp = 0x2000
    events = cpu.begin_timed_instruction().run()
    writes = [
        event for event in events if event.state == Intel8080State.T3 and event.operation == "write"
    ]
    assert [(event.address, event.data) for event in writes] == [(0x1FFF, 0x10), (0x1FFE, 0x00)]
    assert cpu.pc == 0x0028
    assert cpu.sp == 0x1FFE
    assert len(events) == 11


def test_native_in_executes_operand_read_then_input_at_t3():
    bus = MCS80Bus()
    bus.program[0x2000:0x2002] = bytes((0xDB, 0x42))
    bus.ports[0x42] = 0xA5
    cpu = Intel8080(bus)
    cpu.pc = 0x2000
    session = cpu.begin_timed_instruction()
    events = session.run()
    assert len(events) == 10
    assert cpu.a == 0xA5
    assert cpu.pc == 0x2002
    operand = [
        e
        for e in events
        if e.cycle == Intel8080MachineCycle.MEMORY_READ and e.state == Intel8080State.T3
    ][0]
    assert operand.address == 0x2001
    assert operand.data == 0x42
    io = [
        e for e in events if e.cycle == Intel8080MachineCycle.INPUT and e.state == Intel8080State.T3
    ][0]
    assert io.address == 0x42
    assert io.data == 0xA5
    assert io.dbin and not io.write


def test_native_out_executes_operand_read_then_output_at_t3():
    bus = MCS80Bus()
    bus.program[0x2000:0x2002] = bytes((0xD3, 0x17))
    cpu = Intel8080(bus)
    cpu.pc = 0x2000
    cpu.a = 0x5C
    session = cpu.begin_timed_instruction()
    events = session.run()
    assert len(events) == 10
    assert bus.ports[0x17] == 0x5C
    assert cpu.pc == 0x2002
    io = [
        e
        for e in events
        if e.cycle == Intel8080MachineCycle.OUTPUT and e.state == Intel8080State.T3
    ][0]
    assert io.address == 0x17
    assert io.data == 0x5C
    assert io.write and not io.dbin


def test_native_di_disables_interrupts_immediately():
    bus = MCS80Bus()
    bus.program[0x2000] = 0xF3
    cpu = Intel8080(bus)
    cpu.pc = 0x2000
    cpu.interrupt_enabled = True
    events = cpu.begin_timed_instruction().run()
    assert len(events) == 4
    assert not cpu.interrupt_enabled
    assert not cpu.interrupt_enable_pending
    assert cpu.pc == 0x2001


def test_native_ei_sets_delayed_interrupt_enable():
    bus = MCS80Bus()
    bus.program[0x2000] = 0xFB
    cpu = Intel8080(bus)
    cpu.pc = 0x2000
    events = cpu.begin_timed_instruction().run()
    assert len(events) == 4
    assert not cpu.interrupt_enabled
    assert cpu.interrupt_enable_pending
    assert cpu.pc == 0x2001


def test_native_instruction_after_ei_commits_delayed_enable_at_completion():
    bus = MCS80Bus()
    bus.program[0x2000:0x2003] = bytes((0xFB, 0x00, 0x00))
    cpu = Intel8080(bus)
    cpu.pc = 0x2000
    cpu.begin_timed_instruction().run()
    assert not cpu.interrupt_enabled
    assert cpu.interrupt_enable_pending
    cpu.begin_timed_instruction().run()
    assert cpu.interrupt_enabled
    assert not cpu.interrupt_enable_pending


@pytest.mark.parametrize("opcode", (0x07, 0x0F, 0x17, 0x1F, 0x27, 0x2F, 0x37, 0x3F))
def test_misc_accumulator_native_timing_is_four_states(opcode):
    bus = MCS80Bus()
    bus.program[0x1000] = opcode
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    assert [event.state for event in events] == [
        Intel8080State.T1,
        Intel8080State.T2,
        Intel8080State.T3,
        Intel8080State.T4,
    ]
    assert all(event.cycle == Intel8080MachineCycle.FETCH for event in events)
    assert cpu.pc == 0x1001


def test_native_rotate_operations_match_8080_carry_behavior():
    cases = (
        (0x07, 0x81, 0, 0x03, 1),
        (0x0F, 0x01, 0, 0x80, 1),
        (0x17, 0x81, 0, 0x02, 1),
        (0x17, 0x01, 1, 0x03, 0),
        (0x1F, 0x01, 0, 0x00, 1),
        (0x1F, 0x80, 1, 0xC0, 0),
    )
    for opcode, accumulator, carry, expected_accumulator, expected_carry in cases:
        bus = MCS80Bus()
        bus.program[0x1000] = opcode
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.accumulator = accumulator
        cpu.carry = carry
        session = cpu.begin_timed_instruction()
        while not session.complete:
            session.step()
        assert cpu.accumulator == expected_accumulator
        assert cpu.carry == expected_carry


def test_native_cma_preserves_flags():
    bus = MCS80Bus()
    bus.program[0x1000] = 0x2F
    cpu = Intel8080(bus)
    cpu.pc = 0x1000
    cpu.accumulator = 0x55
    cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry = 1, 0, 1, 0, 1
    session = cpu.begin_timed_instruction()
    while not session.complete:
        session.step()
    assert cpu.accumulator == 0xAA
    assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity, cpu.carry) == (1, 0, 1, 0, 1)


def test_native_stc_and_cmc_change_only_carry():
    for opcode, initial_carry, expected_carry in (
        (0x37, 0, 1),
        (0x37, 1, 1),
        (0x3F, 0, 1),
        (0x3F, 1, 0),
    ):
        bus = MCS80Bus()
        bus.program[0x1000] = opcode
        cpu = Intel8080(bus)
        cpu.pc = 0x1000
        cpu.accumulator = 0x5A
        cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity = 1, 0, 1, 0
        cpu.carry = initial_carry
        session = cpu.begin_timed_instruction()
        while not session.complete:
            session.step()
        assert cpu.carry == expected_carry
        assert (cpu.sign, cpu.zero, cpu.auxiliary_carry, cpu.parity) == (1, 0, 1, 0)


def test_status_word_decoder_matches_documented_machine_cycle_classes():
    expected = {
        Intel8080MachineCycle.FETCH: Intel8080StatusBit.MEMORY_READ
        | Intel8080StatusBit.MACHINE_CYCLE_1
        | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.MEMORY_READ: Intel8080StatusBit.MEMORY_READ
        | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.MEMORY_WRITE: Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.STACK_READ: Intel8080StatusBit.MEMORY_READ
        | Intel8080StatusBit.STACK
        | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.STACK_WRITE: Intel8080StatusBit.STACK,
        Intel8080MachineCycle.INPUT: Intel8080StatusBit.INPUT | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.OUTPUT: Intel8080StatusBit.OUTPUT,
        Intel8080MachineCycle.INTERRUPT: Intel8080StatusBit.INTERRUPT_ACKNOWLEDGE
        | Intel8080StatusBit.MACHINE_CYCLE_1
        | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.HALT: Intel8080StatusBit.MEMORY_READ
        | Intel8080StatusBit.HALT
        | Intel8080StatusBit.WRITE,
        Intel8080MachineCycle.HALT_INTERRUPT: Intel8080StatusBit.INTERRUPT_ACKNOWLEDGE
        | Intel8080StatusBit.WRITE
        | Intel8080StatusBit.HALT
        | Intel8080StatusBit.MACHINE_CYCLE_1,
    }
    for cycle, bits in expected.items():
        assert decode_status(status_word(cycle)) == bits


def test_native_control_trace_has_no_conflicting_bus_controls():
    bus = MCS80Bus()
    bus.program[0x0000:0x0002] = bytes((0x3E, 0xA5))
    cpu = Intel8080(bus)
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    for event in events:
        assert not (event.dbin and event.write), event
        if event.wait:
            assert event.state == Intel8080State.WAIT
            assert event.ready is False
        if event.state == Intel8080State.T3 and event.cycle in (
            Intel8080MachineCycle.FETCH,
            Intel8080MachineCycle.MEMORY_READ,
        ):
            assert event.dbin


def test_interrupt_acknowledge_trace_exposes_inta_without_memory_read_status():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.pc = 0x1234
    cpu.sp = 0x8000
    cpu.interrupt_enabled = True
    cpu.request_interrupt(0xCF)
    session = cpu.begin_timed_instruction()
    event = session.step()
    assert event.cycle == Intel8080MachineCycle.INTERRUPT
    assert decode_status(event.status) & Intel8080StatusBit.INTERRUPT_ACKNOWLEDGE
    assert not (decode_status(event.status) & Intel8080StatusBit.MEMORY_READ)
    assert event.sync
    assert event.dbin is False


def test_halt_trace_exposes_hlta_status_without_write_control():
    bus = MCS80Bus()
    bus.program[0] = 0x76
    cpu = Intel8080(bus)
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    halt_t1 = next(
        event
        for event in events
        if event.cycle == Intel8080MachineCycle.HALT and event.state == Intel8080State.T1
    )
    bits = decode_status(halt_t1.status)
    assert bits & Intel8080StatusBit.HALT
    assert bits & Intel8080StatusBit.MEMORY_READ


def test_reset_trace_has_no_stale_bus_control_or_hlda_state():
    bus = MCS80Bus()
    cpu = Intel8080(bus)
    cpu.hlda = True
    cpu.assert_reset()
    session = cpu.begin_timed_instruction()
    events = []
    while not session.complete:
        events.append(session.step())
    assert all(event.cycle == Intel8080MachineCycle.RESET for event in events)
    assert all(event.status == 0 for event in events)
    assert all(not event.sync and not event.dbin and not event.write for event in events)
    assert all(not event.hlda and not event.bus_floating for event in events)
