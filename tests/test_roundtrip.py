"""Round-trip: compile(serialize(p)) == p for tasks 001-050
(port of AtpRtlRoundTripTest)."""

import pytest

from regtab import AtpToRtlSerializer, Bindings, RtlCompiler
from task_runner import task_ids, task_rtl

TASKS = [t for t in task_ids() if t.isdigit() and int(t) <= 50]


@pytest.mark.parametrize("task_id", TASKS, ids=lambda t: f"task_{t}")
def test_round_trip(task_id):
    p = RtlCompiler.compile(task_rtl(task_id))
    s = AtpToRtlSerializer.serialize(p)
    p2 = RtlCompiler.compile(s)
    assert p2 == p


def test_explicit_subrows_survive_round_trip_with_named_binding():
    bindings = Bindings.of().cell("probe", lambda cell: True)
    original = RtlCompiler.compile("""
        { [ { [EXT('probe') ? VAL] } { [VAL] } ] }
        { [ { [EXT('probe') ? VAL] } { [VAL] } ] }
    """, bindings)

    serialized = AtpToRtlSerializer.serialize(original)
    reparsed = RtlCompiler.compile(serialized, bindings)

    assert reparsed == original


def test_implicit_and_explicit_subrows_keep_their_structure():
    original = RtlCompiler.compile("""
        [ [VAL] [VAL] ]
        [ { [VAL] } { [VAL] } ]
    """)

    reparsed = RtlCompiler.compile(AtpToRtlSerializer.serialize(original))

    assert reparsed == original
    implicit = RtlCompiler.compile("[ [VAL] [VAL] ]")
    assert "{ " not in AtpToRtlSerializer.serialize(implicit)


def test_conditioned_quantified_subrow_round_trip():
    original = RtlCompiler.compile("[ { !BLANK ? [VAL] }+ ]")

    reparsed = RtlCompiler.compile(AtpToRtlSerializer.serialize(original))

    assert reparsed == original


def test_default_subrow_run_uses_compact_boundaries():
    original = RtlCompiler.compile("[ { [VAL] } { [VAL] } { [VAL] } ]")

    serialized = AtpToRtlSerializer.serialize(original)

    assert serialized == "[ [ VAL ] { [ VAL ] } [ VAL ] ]"
    assert RtlCompiler.compile(serialized) == original
