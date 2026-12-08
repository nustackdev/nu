"""Structural tests for the iteration atoms.

These atoms are declared structurally (subclass + Declared attrs, no compile)
because the StreamQuery sources and the one Action all need a fabric/stream
runtime that is not wired yet. So the tests assert sort, cardinality, declared
mutation, and synthesized effects - the facts the language attributes onto a
compiled description - and never evaluate.
"""

from __future__ import annotations

import pytest

import nu
from nu.core.iteration import Enumerate, Iter, Next, Reversed, Zip
from nu.lang import LAWS, Attr, Cardinality, Effect, Ref, Sort, gate
from nu.lang.helpers import compile, validate


_SOURCES = (Iter, Enumerate, Zip, Reversed)


# --- sort ----------------------------------------------------------------


@pytest.mark.parametrize("source", _SOURCES)
def test_a_source_is_a_stream_query(source):
    program = compile(source(Ref("xs")))
    assert program.attr(program.root, Attr.SORT) is Sort.STREAM_QUERY


def test_next_is_a_scalar_action():
    program = compile(Next(Ref("it")))
    assert program.attr(program.root, Attr.SORT) is Sort.SCALAR_ACTION


# --- cardinality ---------------------------------------------------------


@pytest.mark.parametrize("source", _SOURCES)
def test_a_source_yields_a_stream(source):
    program = compile(source(Ref("xs")))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.STREAM


def test_next_yields_a_scalar():
    program = compile(Next(Ref("it")))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.SCALAR


# --- effects -------------------------------------------------------------


def test_next_declares_a_write_on_its_iterator():
    # Slot 0 is the mutation slot, so a Ref there binds as a WRITE.
    program = compile(Next(Ref()))
    assert program.attr(program.root, Attr.MUTATES) == frozenset({0})
    assert program.attr(program.root, Attr.COMPOSITION_EFFECTS) == frozenset({(Ref, Effect.WRITE)})


def test_a_source_only_reads_its_children():
    # A StreamQuery source declares no mutation, so a Ref child is a READ.
    program = compile(Iter(Ref()))
    assert program.attr(program.root, Attr.MUTATES) == frozenset()
    assert program.attr(program.root, Attr.COMPOSITION_EFFECTS) == frozenset({(Ref, Effect.READ)})


# --- laws ----------------------------------------------------------------


@pytest.mark.parametrize("source", _SOURCES)
def test_a_source_validates(source):
    program = compile(source(Ref("xs")))
    assert validate(program) is program


def test_next_validates():
    program = compile(Next(Ref("it")))
    assert validate(program) is program


def test_an_action_yields_so_it_fits_a_query_slot():
    # Next is a dual-citizen: it mutates AND yields, so unlike a void Command
    # it composes inside a Query. A Command in the same slot would be refused.
    from nu.core import Add
    from nu.domains.shape.interactions import SetCmd
    from nu.lang import Literal

    assert gate(compile(Add(Next(Ref("it")), Literal(1))), *LAWS) == []
    verdict = gate(compile(Add(SetCmd(Ref("x"), Literal(1)), Literal(2))), *LAWS)
    assert any(v.law == "composition" for v in verdict)


# --- evaluation (Iter) ---------------------------------------------------


def test_iter_streams_a_scalar_iterable():
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Iter(Literal([1, 2, 3]))))
    assert value == [1, 2, 3]


def test_iter_lifts_a_range_value_into_a_stream():
    # range is a Python value (a type), not a Nu stream atom; Iter lifts it.
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Iter(Literal(range(0, 4)))))
    assert value == [0, 1, 2, 3]


def test_enumerate_pairs_index_and_item():
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Enumerate(Iter(Literal(["a", "b", "c"])))))
    assert value == [(0, "a"), (1, "b"), (2, "c")]


def test_enumerate_honors_a_start():
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Enumerate(Iter(Literal(["a", "b"])), Literal(1))))
    assert value == [(1, "a"), (2, "b")]


def test_zip_threads_sources_to_shortest():
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Zip(Iter(Literal([1, 2, 3])), Iter(Literal(["a", "b"])))))
    assert value == [(1, "a"), (2, "b")]


def test_reversed_walks_a_source_backwards():
    from nu.core import Collect
    from nu.lang import Literal
    from nu.lang.helpers import run

    value, _ = run(Collect(Reversed(Iter(Literal([1, 2, 3])))))
    assert value == [3, 2, 1]


# --- StepUntil ----------------------------------------------------------------


def test_step_until_yields_the_first_value_that_holds():
    assert nu.run(nu.StepUntil(1, lambda n: nu.Int(n) * 2, lambda n: nu.Int(n) > 50))[0] == 64


def test_step_until_checks_before_the_first_step():
    stepped = []

    def step(n):
        return nu.Literal(factory=lambda: stepped.append(1) or 0)

    assert nu.run(nu.StepUntil(9, step, lambda n: nu.Int(n) > 5))[0] == 9
    assert stepped == []


def test_step_until_walks_links_to_their_end():
    parents = nu.Dict({"c": "b", "b": "a", "a": "root"})
    walk = nu.StepUntil("c", lambda at: nu.Str(parents[at]), lambda at: nu.Str(at) == "root")
    assert nu.run(walk)[0] == "root"


def test_step_until_raises_past_its_limit():
    endless = nu.StepUntil(0, lambda n: nu.Int(n) + 1, lambda n: nu.Int(n) < 0, limit=5)
    with pytest.raises(RuntimeError, match="no end within 5 steps"):
        nu.run(endless)


def test_step_until_raises_the_given_error_and_message():
    endless = nu.StepUntil(
        0,
        lambda n: nu.Int(n) + 1,
        lambda n: nu.Int(n) < 0,
        limit=nu.Int(nu.Add(1, 2)),
        exc_cls=LookupError,
        msg=nu.Str("taken: ") + "all",
    )
    with pytest.raises(LookupError, match="taken: all"):
        nu.run(endless)


async def test_step_until_runs_async():
    term = nu.StepUntil(1, lambda n: nu.Int(n) + 1, lambda n: nu.Int(n) == 4)
    assert (await nu.arun(term))[0] == 4
