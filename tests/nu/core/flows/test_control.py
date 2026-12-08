"""Tests for the Control flows: IfDo, WhileDo, ForeverDo, ForEachDo, ForRangeDo, Delay, DelayedDo, SwitchDo, Park.

Control flows steer bodies under Query parameters. Coverage builds real
programs - condition / counter / iterable parameters over ``.set()`` bodies
that read and write a mem dict - and runs them through ``run`` / ``arun``. Class-hierarchy and ``param_slots`` checks pin the basis.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
from nu.core import Add, Iter, Lt
from nu.core.flows.control import (
    Delay,
    DelayedDo,
    ForEachDo,
    ForeverDo,
    ForRangeDo,
    IfDo,
    Park,
    SwitchDo,
    WhileDo,
)
from nu.engine.validation import ValidationError
from nu.lang import Attr, Cardinality, Context, Control, Literal
from nu.lang.helpers import arun, compile, run, validate


class S(nu.Shape):
    """The mem slots the bodies below write."""

    a = nu.mem.ObjectRef.slot()
    b = nu.mem.ObjectRef.slot()
    d = nu.mem.ObjectRef.slot()
    i = nu.mem.ObjectRef.slot()
    sum = nu.mem.ObjectRef.slot()


def _set(name: str, value: object) -> nu.Nu:
    return getattr(S, name).set(Literal(value))


def _incr(name: str) -> nu.Nu:
    """A body that increments slot ``name`` by one."""
    return getattr(S, name).set(Add(getattr(S, name), Literal(1)))


def _seed(**values: object) -> tuple[dict, Context]:
    """A mem dict for ``S`` holding ``values``, and a Context with it bound."""
    data = dict(values)
    return data, Context().bind(dict, data, S)


# --- basis ----------------------------------------------------------------


def test_controls_are_control():
    for kind in (IfDo, WhileDo, ForeverDo, ForEachDo, ForRangeDo, Delay, DelayedDo, SwitchDo):
        assert issubclass(kind, Control)


def test_control_is_void():
    program = compile(IfDo(Literal(True), _set("a", 1)))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.VOID


def test_ifdo_param_slots_mark_the_condition():
    # A runtime condition: one on a literal folds away before indexing.
    program = compile(IfDo(Literal(factory=lambda: True), _set("a", 1)))
    assert program.attr(program.root, Attr.PARAM_SLOTS) == frozenset({0})


def test_foreach_param_slots_mark_the_items():
    program = compile(ForEachDo(Iter(Literal([1])), _incr("sum")))
    assert program.attr(program.root, Attr.PARAM_SLOTS) == frozenset({0})


# --- IfDo -----------------------------------------------------------------


def test_ifdo_runs_then_when_truthy():
    data, ctx = _seed()
    run(IfDo(Literal(True), _set("a", 1)), ctx)
    assert data["a"] == 1


def test_ifdo_skips_then_when_falsy():
    data, ctx = _seed()
    run(IfDo(Literal(False), _set("a", 1)), ctx)
    assert "a" not in data


def test_ifdo_runs_else_when_falsy():
    data, ctx = _seed()
    run(IfDo(Literal(False), _set("a", 1), _set("b", 2)), ctx)
    assert "a" not in data
    assert data["b"] == 2


def test_ifdo_else_left_out_holds_no_branch_and_none_is_a_branch():
    assert len(nu.tree.children(IfDo(Literal(True), _set("a", 1)))) == 2
    with_none = IfDo(S.a, _set("a", 1), None)
    assert len(nu.tree.children(with_none)) == 3
    # A None branch is a value, not a body: the laws refuse it.
    with pytest.raises(ValidationError, match="flow_body_is_mutator"):
        validate(compile(with_none))


async def test_ifdo_async_runs_then():
    data, ctx = _seed()
    await arun(IfDo(Literal(True), _set("a", 1)), ctx)
    assert data["a"] == 1


# --- WhileDo --------------------------------------------------------------


def test_whiledo_loops_until_condition_fails():
    cond = Lt(S.i, Literal(3))
    data, ctx = _seed(i=0)
    run(WhileDo(cond, _incr("i")), ctx)
    assert data["i"] == 3


async def test_whiledo_async_loops():
    cond = Lt(S.i, Literal(3))
    data, ctx = _seed(i=0)
    await arun(WhileDo(cond, _incr("i")), ctx)
    assert data["i"] == 3


# --- ForEachDo ------------------------------------------------------------


def test_foreach_runs_body_per_item():
    data, ctx = _seed(sum=0)
    run(ForEachDo(Iter(Literal([1, 2, 3])), lambda item: S.sum.set(Add(S.sum, item))), ctx)
    assert data["sum"] == 6


def test_foreach_takes_a_tree_body_that_reads_no_item():
    data, ctx = _seed(sum=0)
    run(ForEachDo(Iter(Literal([10, 20])), S.sum.set(Add(S.sum, 1))), ctx)
    assert data["sum"] == 2


async def test_foreach_async_runs_body_per_item():
    data, ctx = _seed(sum=0)
    await arun(ForEachDo(Iter(Literal([1, 2, 3])), lambda item: S.sum.set(Add(S.sum, item))), ctx)
    assert data["sum"] == 6


def test_foreach_item_does_not_outlive_the_loop():
    data, ctx = _seed(sum=0)
    run(ForEachDo(Iter(Literal([1, 2])), lambda item: S.sum.set(Add(S.sum, item))), ctx)
    assert data == {"sum": 3}  # nothing of the loop's frame lands in the caller's dict


# --- ForRangeDo -----------------------------------------------------------


def test_forrange_sums_the_index_over_the_range():
    data, ctx = _seed(sum=0)
    run(ForRangeDo(0, 4, lambda i: S.sum.set(Add(S.sum, i))), ctx)
    assert data["sum"] == 6  # 0 + 1 + 2 + 3


def test_forrange_honours_step():
    data, ctx = _seed(sum=0)
    run(ForRangeDo(0, 10, lambda k: S.sum.set(Add(S.sum, k)), step=2), ctx)
    assert data["sum"] == 20  # 0 + 2 + 4 + 6 + 8


# --- Delay ----------------------------------------------------------------


def test_delay_is_childless_control():
    d = Delay(Literal(0.0))
    assert isinstance(d, Control)
    assert len(nu.tree.children(d)) == 1  # the delay param, no body


def test_delay_runs_and_yields_none():
    value, _ = run(Delay(Literal(0.0)))
    assert value is None


async def test_delay_runs_async():
    value, _ = await arun(Delay(Literal(0.0)))
    assert value is None


def test_delay_composes_before_body():
    data, ctx = _seed()
    run(Delay(Literal(0.0)) >> _set("a", 1), ctx)
    assert data["a"] == 1


# --- DelayedDo ------------------------------------------------------------


def test_delayed_runs_body_after_delay():
    data, ctx = _seed()
    run(DelayedDo(Literal(0.0), _set("a", 1)), ctx)
    assert data["a"] == 1


async def test_delayed_async_runs_body_after_delay():
    data, ctx = _seed()
    await arun(DelayedDo(Literal(0.0), _set("a", 1)), ctx)
    assert data["a"] == 1


# --- SwitchDo -------------------------------------------------------------


def test_switch_runs_the_matching_case():
    data, ctx = _seed()
    run(SwitchDo(Literal("b"), {"a": _set("a", 1), "b": _set("b", 2)}), ctx)
    assert "a" not in data
    assert data["b"] == 2


def test_switch_runs_the_default_when_no_case_matches():
    tree = SwitchDo(Literal("z"), {"a": _set("a", 1)}, default=_set("d", 9))
    data, ctx = _seed()
    run(tree, ctx)
    assert "a" not in data
    assert data["d"] == 9


def test_switch_without_default_runs_nothing_on_miss():
    data, ctx = _seed()
    run(SwitchDo(Literal("z"), {"a": _set("a", 1)}), ctx)
    assert "a" not in data


def test_switch_default_left_out_holds_no_branch_and_none_is_a_branch():
    bare = SwitchDo(Literal("z"), {"a": _set("a", 1)})
    assert len(nu.tree.children(bare)) == 3  # selector, labels, one case
    with_none = SwitchDo(Literal("z"), {"a": _set("a", 1)}, default=None)
    assert len(nu.tree.children(with_none)) == 4
    with pytest.raises(ValidationError, match="flow_body_is_mutator"):
        validate(compile(with_none))


async def test_switch_async_runs_the_matching_case():
    data, ctx = _seed()
    await arun(SwitchDo(Literal("b"), {"a": _set("a", 1), "b": _set("b", 2)}), ctx)
    assert data["b"] == 2


# --- ForeverDo ------------------------------------------------------------
# Runs endlessly by design, so it is exercised structurally, not driven.


def test_foreverdo_compiles_as_a_void_control():
    program = compile(ForeverDo(_set("a", 1)))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.VOID
    assert program.attr(program.root, Attr.PARAM_SLOTS) == frozenset()


# --- Park -----------------------------------------------------------------
# Never finishes; cancellation ends it. The identity of Race.


def test_park_is_a_childless_void_control():
    assert issubclass(Park, Control)
    program = compile(Park())
    assert nu.tree.children(Park()) == ()
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.VOID
    validate(program)


def test_park_refuses_the_sync_runtime():
    with pytest.raises(RuntimeError, match="async-only atom \\(Park\\)"):
        run(Park())
    with pytest.raises(RuntimeError, match="Park requires an async runtime; use arun"):
        Park()._compile(0, ())(None)


async def test_park_never_finishes_until_cancelled():
    task = asyncio.ensure_future(arun(Park()))
    await asyncio.sleep(0.02)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.parametrize(
    "race",
    [
        lambda x: nu.Race(x, Park()),
        lambda x: nu.Race(Park(), x),
        lambda x: nu.Race(x, Park(), Park()),
    ],
    ids=["x-park", "park-x", "x-park-park"],
)
async def test_race_with_park_behaves_as_the_other_branch(race):
    """``Race(x, Park()) = x``: same writes, and it returns when ``x`` does."""
    x = DelayedDo(Literal(0.01), _set("a", 1))
    alone, alone_ctx = _seed()
    await arun(x, alone_ctx)
    raced, raced_ctx = _seed()
    await asyncio.wait_for(arun(race(x), raced_ctx), 5.0)
    assert raced == alone == {"a": 1}


async def test_race_with_park_propagates_the_other_branchs_error():
    with pytest.raises(ZeroDivisionError):
        await asyncio.wait_for(arun(nu.Race(S.a.set(nu.Div(1, 0)), Park())), 5.0)
