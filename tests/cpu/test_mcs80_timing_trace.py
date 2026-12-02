# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.mcs80_cycle import (
    MCS80MachineCycleKind,
    MCS80TimingState,
    MCS80TimingTrace,
    MCS80TimingTraceObserver,
    capture_mcs80_timing_trace,
    compare_mcs80_timing_traces,
    timing_event,
)


class RecordingObserver(MCS80TimingTraceObserver):
    def __init__(self):
        self.events = []

    def timing_event(self, event):
        self.events.append(event)


def test_trace_records_events_in_order_and_exposes_immutable_snapshot():
    trace = MCS80TimingTrace()
    first = timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1, address=0x1234)
    second = timing_event(
        MCS80MachineCycleKind.FETCH, MCS80TimingState.T2, address=0x1234, data=0x3E, read=True
    )

    trace.append(first)
    trace.append(second)

    assert len(trace) == 2
    assert tuple(trace) == (first, second)
    assert trace.snapshot() == (first, second)
    assert trace.events is not trace.snapshot()


def test_trace_notifies_object_and_callable_observers():
    trace = MCS80TimingTrace()
    object_observer = RecordingObserver()
    callable_events = []
    trace.add_observer(object_observer)
    trace.add_observer(callable_events.append)

    event = timing_event(
        MCS80MachineCycleKind.MEMORY_READ, MCS80TimingState.T3, address=0x2000, data=0x55, read=True
    )
    trace.append(event)

    assert object_observer.events == [event]
    assert callable_events == [event]


def test_trace_extend_clear_and_observer_removal():
    trace = MCS80TimingTrace()
    observed = []
    trace.add_observer(observed.append)
    events = [
        timing_event(MCS80MachineCycleKind.INTERNAL, MCS80TimingState.T1),
        timing_event(MCS80MachineCycleKind.INTERNAL, MCS80TimingState.T2),
    ]

    trace.extend(events)
    trace.remove_observer(observed.append)
    trace.clear()
    trace.append(events[0])

    assert observed == events
    assert trace.events == (events[0],)


def test_bounded_trace_capture_marks_truncation_without_notifying_dropped_events():
    events = [
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1),
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T2),
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T3),
    ]
    observed = []
    trace = MCS80TimingTrace(max_events=2)
    trace.add_observer(observed.append)
    trace.extend(events)

    assert trace.events == tuple(events[:2])
    assert trace.truncated is True
    assert observed == events[:2]


def test_trace_comparison_reports_first_semantic_mismatch_and_length():
    expected = [
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1, address=0x100),
        timing_event(
            MCS80MachineCycleKind.FETCH, MCS80TimingState.T2, address=0x100, data=0x3E, read=True
        ),
    ]
    actual = [
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1, address=0x100),
        timing_event(
            MCS80MachineCycleKind.FETCH, MCS80TimingState.T3, address=0x100, data=0x3E, read=True
        ),
        timing_event(MCS80MachineCycleKind.INTERNAL, MCS80TimingState.T1),
    ]
    result = compare_mcs80_timing_traces(expected, actual)

    assert not result.equal
    assert result.expected_length == 2
    assert result.actual_length == 3
    assert result.differences[0].index == 1
    assert result.differences[0].fields == ("state",)
    assert result.differences[1].index == 2
    assert result.differences[1].fields == ("length",)


def test_trace_comparison_can_limit_reported_differences():
    event = timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1)
    result = compare_mcs80_timing_traces([event, event], [], max_differences=1)
    assert len(result.differences) == 1
    assert result.differences[0].fields == ("length",)


def test_capture_projects_native_events_into_bounded_common_trace():
    native = [1, 2, 3]
    trace = capture_mcs80_timing_trace(
        native,
        lambda value: timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1, data=value),
        max_events=2,
    )
    assert [event.data for event in trace] == [1, 2]
    assert trace.truncated


def test_trace_dict_round_trip_preserves_semantic_events_and_truncation():
    trace = MCS80TimingTrace(max_events=1)
    events = [
        timing_event(MCS80MachineCycleKind.FETCH, MCS80TimingState.T1, address=0x1234),
        timing_event(
            MCS80MachineCycleKind.FETCH, MCS80TimingState.T2, address=0x1234, data=0x3E, read=True
        ),
    ]
    trace.extend(events)

    restored = MCS80TimingTrace.from_dict(trace.to_dict())

    assert restored.events == (events[0],)
    assert restored.max_events == 1
    assert restored.truncated is True


def test_trace_json_round_trip_is_deterministic():
    trace = MCS80TimingTrace()
    trace.append(
        timing_event(
            MCS80MachineCycleKind.OUTPUT,
            MCS80TimingState.T3,
            address=0x12,
            data=0xA5,
            write=True,
            ready=False,
        )
    )

    payload = trace.dumps()
    restored = MCS80TimingTrace.loads(payload)

    assert restored.events == trace.events
    assert restored.dumps() == payload


def test_trace_deserialization_rejects_wrong_format_and_version():
    trace = MCS80TimingTrace()
    data = trace.to_dict()

    data["format"] = "wrong"
    try:
        MCS80TimingTrace.from_dict(data)
        assert False
    except ValueError as exc:
        assert "not an MCS-80 timing trace" in str(exc)

    data = trace.to_dict()
    data["version"] = 99
    try:
        MCS80TimingTrace.from_dict(data)
        assert False
    except ValueError as exc:
        assert "unsupported MCS-80 timing trace version" in str(exc)


def test_bus_all_exports_are_importable():
    namespace = {}
    exec("from emulator.bus import *", namespace)
    assert namespace["compare_mcs80_timing_traces"] is compare_mcs80_timing_traces
    assert namespace["capture_mcs80_timing_trace"] is capture_mcs80_timing_trace
