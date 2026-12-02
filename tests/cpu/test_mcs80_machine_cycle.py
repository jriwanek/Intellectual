# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.mcs80_cycle import (
    MCS80MachineCycleKind,
    MCS80TimingState,
    machine_cycle_descriptor,
)
from emulator.cpu.intel8080.timing import (
    Intel8080MachineCycle,
    Intel8080State,
)
from emulator.cpu.intel8080.timing import (
    cycle_descriptor as cycle_descriptor_8080,
)
from emulator.cpu.intel8080.timing import (
    to_mcs80_cycle as to_cycle_8080,
)
from emulator.cpu.intel8080.timing import (
    to_mcs80_state as to_state_8080,
)
from emulator.cpu.intel8085.timing import (
    Intel8085MachineCycle,
    Intel8085State,
)
from emulator.cpu.intel8085.timing import (
    cycle_descriptor as cycle_descriptor_8085,
)
from emulator.cpu.intel8085.timing import (
    to_mcs80_cycle as to_cycle_8085,
)
from emulator.cpu.intel8085.timing import (
    to_mcs80_state as to_state_8085,
)


def test_common_cycle_taxonomy_covers_both_cpus():
    expected = {kind.value for kind in MCS80MachineCycleKind}
    mapped_8080 = {
        to_cycle_8080(cycle)
        for cycle in Intel8080MachineCycle
        if cycle != Intel8080MachineCycle.HALT_INTERRUPT
    }
    assert mapped_8080 == set(MCS80MachineCycleKind)
    assert {cycle.value for cycle in Intel8085MachineCycle} == expected


def test_8080_and_8085_share_semantic_cycle_names():
    for cycle in Intel8080MachineCycle:
        if cycle != Intel8080MachineCycle.HALT_INTERRUPT:
            assert to_cycle_8080(cycle) in MCS80MachineCycleKind
    for kind in MCS80MachineCycleKind:
        assert to_cycle_8085(Intel8085MachineCycle(kind.value)) == kind


def test_interrupt_acknowledge_is_explicitly_common():
    assert (
        to_cycle_8080(Intel8080MachineCycle.INTERRUPT)
        == MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE
    )
    assert (
        to_cycle_8085(Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE)
        == MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE
    )
    assert cycle_descriptor_8080(Intel8080MachineCycle.INTERRUPT).interrupt_acknowledge
    assert cycle_descriptor_8085(Intel8085MachineCycle.INTERRUPT_ACKNOWLEDGE).interrupt_acknowledge


def test_common_descriptor_keeps_electrical_details_out_of_shared_layer():
    fetch = machine_cycle_descriptor(MCS80MachineCycleKind.FETCH)
    write = machine_cycle_descriptor(MCS80MachineCycleKind.MEMORY_WRITE)
    internal = machine_cycle_descriptor(MCS80MachineCycleKind.INTERNAL)
    assert fetch.external and fetch.read and not fetch.write
    assert write.external and write.write and not write.read
    assert not internal.external and not internal.read and not internal.write


def test_8080_and_8085_t_states_share_semantic_classes():
    for state in MCS80TimingState:
        if state.value != "T6":
            assert to_state_8080(Intel8080State(state.value)) == state
        assert to_state_8085(Intel8085State(state.value)) == state
