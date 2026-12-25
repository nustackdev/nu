"""``atomic_steps``: ``atomic`` around each step, never around what runs steps.

Structure first, which brackets land where, over two Shapes standing for two
stores. Then the runs that structure is for: a watch holds nothing open, and a
slow value of a ``let`` is not in the transaction.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
from nu import Shape, arun, run
from nustd.kv import (
    DictRef,
    IntRef,
    RetryOnConflict,
    ShapeRef,
    Snapshot,
    StrRef,
    Transaction,
    atomic,
    atomic_steps,
    memory_navigator,
    sqlite_navigator,
)
from nustd.kv.tree.coverage import touched
from nustd.pool.pools import tasks


class Rec(Shape):
    value = IntRef.slot()


class State(Shape):
    n = IntRef.slot()
    m = IntRef.slot()
    cur = StrRef.slot()
    counts = DictRef.slot(int)
    recs = DictRef.slot(Rec)


class Space(Shape):
    n = IntRef.slot()


def sig(term: object) -> str:
    """A term's nodes down to its steps; a retried transaction reads as ``State!``, a snapshot as ``State?``."""
    if isinstance(term, RetryOnConflict):
        body = nu.tree.children(term)[0]
        return sig(body).replace("(", "!(", 1) if isinstance(body, Transaction) else sig(body)
    name = type(term).__name__
    children = nu.tree.children(term)
    if isinstance(term, (Snapshot, Transaction)):
        scope = getattr(term.scope, "__name__", str(term.scope))
        mark = "?" if isinstance(term, Snapshot) else ""
        return f"{scope}{mark}({sig(children[0])})"
    if isinstance(term, (nu.lang.Flow, nu.lang.Span)) and children:
        inner = [sig(c) for c in children if not isinstance(c, (nu.Literal, nu.Noop))]
        return f"{name}({', '.join(inner)})"
    return name


WATCH = nu.ReactEvery(State.recs[State.cur].on_change(), State.n.set(1))
WATCHED = "ReactEvery(State?(OnChange), State!(SetCmd))"

CASES = {
    "a write": (State.n.set(1), "State!(SetCmd)"),
    "a read": (State.n + State.m, "Int(State?(Add))"),
    "no store": (nu.print("x"), "Print"),
    "steps commit on their own": (
        State.n.set(1) >> Space.n.set(2),
        "Sequential(State!(SetCmd), Space!(SetCmd))",
    ),
    "a bracket per shape": (
        State.recs["a"].value.set(State.n + Space.n),
        "State!(Space?(SetCmd))",
    ),
    "a condition is a step": (
        nu.IfDo(State.n > 0, State.m.set(1)),
        "IfDo(Bool(State?(Gt)), State!(SetCmd))",
    ),
    "flows in flows": (
        State.n.set(1) >> nu.IfDo(True, State.m.set(1) >> State.n.set(2)),
        "Sequential(State!(SetCmd), IfDo(Sequential(State!(SetCmd), State!(SetCmd))))",
    ),
    "a watch": (WATCH, WATCHED),
    "a let around a watch": (
        nu.let(
            lambda k: nu.ReactEvery(State.recs[nu.Str(k)].on_change(), nu.print(k)), k=State.cur
        ),
        "Let(ReactEvery(State?(OnChange), Print), State?(StrRef))",
    ),
    "a catch around a watch": (
        nu.TryCatch(WATCH, catch=State.m.set(1)),
        f"TryCatch({WATCHED}, State!(SetCmd))",
    ),
    "an else is a step": (
        nu.TryCatch(WATCH, else_=State.m.set(1)),
        f"TryCatch({WATCHED}, State!(SetCmd))",
    ),
    "a timeout around a watch": (nu.Timeout(5, WATCH), f"Timeout({WATCHED})"),
    "a retry sees the lost commit": (nu.Retry(State.n.set(1)), "Retry(State!(SetCmd))"),
    "a let": (
        nu.let(lambda v: State.n.set(nu.Int(v) + 1), v=State.n),
        "Let(State!(SetCmd), State?(IntRef))",
    ),
    "a let kept whole": (
        atomic(nu.let(lambda v: State.n.set(nu.Int(v) + 1), v=State.n)),
        "State!(Let(SetCmd, IntRef))",
    ),
    "a let whose body needs no store": (
        nu.let(lambda v: nu.print(v), v=State.n),
        "Let(Print, State?(IntRef))",
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_where_the_brackets_go(name) -> None:
    term, expected = CASES[name]
    out = atomic_steps(term)
    assert sig(out) == expected
    assert atomic_steps(out) is out


def test_the_store_is_opened_inside_a_with() -> None:
    out = atomic_steps(nu.With(memory_navigator(), body=State.n.set(1) >> nu.print(State.n)))
    run(out)
    assert touched(out) == {}


# --- brackets already there ---------------------------------------------------------


KEPT = {
    "a transaction over several steps": Transaction(State.n.set(1) >> State.m.set(2), scope=State),
    "one each": Transaction(State.n.set(1), scope=State)
    >> Transaction(State.m.set(2), scope=State),
    "a snapshot over a read": Snapshot(State.n, scope=State),
    "atomic over a flow": atomic(State.n.set(1) >> State.m.set(2)),
}


@pytest.mark.parametrize("name", KEPT)
def test_a_bracket_already_there_is_left_alone(name) -> None:
    assert atomic_steps(KEPT[name]) is KEPT[name]


GIVEN = {
    "another shape": (
        Transaction(State.n.set(Space.n), scope=State),
        "Space?(State(SetCmd))",
    ),
    "no scope": (Transaction(State.n.set(1)), "State(None(SetCmd))"),
    "a write in a snapshot": (Snapshot(State.n.set(1), scope=State), "State!(State?(SetCmd))"),
    "inside a step": (nu.print(Snapshot(State.n)), "State?(Print)"),
}


@pytest.mark.parametrize("name", GIVEN)
def test_a_bracket_already_there_gets_what_it_leaves_out(name) -> None:
    term, expected = GIVEN[name]
    out = atomic_steps(term)
    assert sig(out) == expected
    assert touched(out) == {}


def test_a_parent_ref_is_address_not_a_read() -> None:
    """A nested ref's parent sits in a structural slot: the walk sees only the ref itself."""

    class Rows(Shape):
        rows = DictRef.slot(int)

    class Book(Shape):
        inner = ShapeRef.slot(Rows)

    assert touched(Book.inner.rows.set_item("a", 1)) == {Book: True}


# --- running it -----------------------------------------------------------------------


@nu.host
async def slow() -> object:
    """A call out that takes a while."""
    await asyncio.sleep(0.4)
    return 5


async def _writer_gets_in(tmp_path, held: nu.Nu) -> bool:
    """Whether another task can write State while ``held`` runs."""
    seed = atomic(State.cur.set("a") >> State.n.set(0) >> State.recs["a"].value.set(0))
    other = nu.Delay(0.1) >> nu.Timeout(0.2, atomic(State.counts["w"].set(1)))
    program = seed >> nu.Race(held, other)
    store = sqlite_navigator(str(tmp_path / "s.db"))
    try:
        await arun(nu.With(store, body=program), max_parallel=4)
    except (TimeoutError, asyncio.TimeoutError):
        return False
    return True


async def test_a_watch_under_a_catch_keeps_no_writer_out(tmp_path) -> None:
    held = nu.TryCatch(WATCH, catch=State.m.set(1))
    assert await _writer_gets_in(tmp_path, atomic_steps(held))


async def test_an_awaited_value_is_not_in_the_transaction(tmp_path) -> None:
    held = nu.let(lambda v: State.n.set(nu.Int(v)), v=slow())
    assert await _writer_gets_in(tmp_path, atomic_steps(held))
    assert not await _writer_gets_in(tmp_path, atomic(held))


async def test_a_watch_keyed_by_a_let_reads_each_change_fresh() -> None:
    heard: list[int] = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def look(_into: object, value: object) -> object:
        """Records what the body read."""
        heard.append(value)

    watch = nu.let(
        lambda k: nu.ReactEvery(
            State.recs[nu.Str(k)].on_change(), look("", State.recs[nu.Str(k)].value)
        ),
        k=State.cur,
    )
    seed = State.cur.set("a") >> State.recs["a"].value.set(0)
    pokes = nu.ForEachDo(
        nu.list([1, 2]), lambda i: nu.Delay(0.05) >> State.recs["a"].value.set(nu.Int(i))
    )
    program = seed >> nu.Delay(0.05) >> nu.Race(watch, pokes >> nu.Delay(0.05))
    await arun(nu.With(memory_navigator(), body=atomic_steps(program)), max_parallel=4)
    assert heard == [1, 2]


class DroneDelay(nu.Delay):
    """An interaction somebody else wrote: the pass knows its kind and nothing more."""


def test_no_interaction_is_known_by_name() -> None:
    out = atomic_steps(State.n.set(1) >> DroneDelay(5) >> State.m.set(2))
    assert touched(out) == {}
    assert "DroneDelay" in sig(out)


async def test_a_body_shipped_to_a_pool_is_bracketed_inside() -> None:
    ship = tasks.teleport(lambda x: State.n.set(nu.Int(x) + 1), x=State.m)
    program = atomic_steps(
        State.m.set(4) >> ship >> nu.IfDo(State.n != 5, nu.raise_(ValueError, "no"))
    )
    await arun(nu.With(memory_navigator(), tasks.pool(), body=program))


RECS = State.recs["a"].value.set(1) >> State.recs["b"].value.set(2)
READ_OUT = {
    "a container": (nu.dict(State.counts), {"x": 1}),
    "its keys": (State.recs.keys(), ["a", "b"]),
    "a list of records": (nu.list(State.recs.values()), [{"value": 1}, {"value": 2}]),
    "one record": (State.recs["b"], {"value": 2}),
}


@pytest.mark.parametrize("name", READ_OUT)
def test_what_leaves_a_bracket_is_read_out(name) -> None:
    term, expected = READ_OUT[name]
    seed = atomic(RECS >> State.counts["x"].set(1))
    check = nu.let(
        lambda v: (
            nu.Delay(0) >> nu.IfDo(nu.Object(v) != expected, nu.raise_(ValueError, nu.str(v)))
        ),
        v=term,
    )
    run(nu.With(memory_navigator(), body=seed >> atomic_steps(check)))
