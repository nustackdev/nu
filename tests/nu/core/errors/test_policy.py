"""Tests for the Policy span: TryCatch (full v1 parity).

TryCatch is a transparent Span: it forwards the body's yield (scalar / stream /
nothing) and, on a matching failure, runs a fallback in the body's place. The
suite pins the basis, the success/caught/propagated paths across void, scalar,
and stream bodies, the typed ``errors`` filter, the two context disciplines
(catch runs with ``error`` let-bound for as long as it runs, a stream catch for
its whole drain; ``finally_`` persists against the live ctx), the async
surface, and ``else_``, on both drives. Failures come from the raising
``BoomAction`` support atom and a local failing-stream atom.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from _support.async_atoms import AsyncOnlyAction, BoomAction, SyncOnlyAction

import nu
from nu.core.errors import TryCatch
from nu.core.iteration import Iter
from nu.core.transform import Map
from nu.engine.structure import Declared
from nu.lang import (
    NULL,
    Attr,
    Cardinality,
    Context,
    Literal,
    Policy,
    ScalarAction,
    Span,
    StreamQuery,
    wire,
)
from nu.lang.helpers import acollect, afirst, arun, collect, compile, first, run


if TYPE_CHECKING:
    from nu.domains.shape.interactions import SetCmd


class S(nu.Shape):
    """The mem slots the bodies, catches and finallys below write."""

    a = nu.mem.ObjectRef.slot()
    done = nu.mem.ObjectRef.slot()
    seen = nu.mem.ObjectRef.slot()


def _set(name: str, value: object) -> SetCmd:
    return getattr(S, name).set(Literal(value))


def _mem() -> tuple[dict, Context]:
    """An empty mem dict for ``S``, and a Context with it bound."""
    data: dict = {}
    return data, Context().bind(dict, data, S)


class _BoomStream(StreamQuery):
    """Yields ``0..n-1`` then raises ``ValueError(name)`` mid-stream."""

    def __init__(self, n: int, name: str) -> None:
        super().__init__()
        self._n = n
        self._name = name

    def _compile(self, nid, children):
        n = self._n
        name = self._name

        def thunk(rt):
            def gen():
                yield from range(n)
                raise ValueError(name)

            return gen()

        return thunk


# --- basis ----------------------------------------------------------------


def test_trycatch_is_a_policy_span() -> None:
    assert issubclass(TryCatch, Policy)
    assert issubclass(TryCatch, Span)


def test_trycatch_is_transparent_and_forwards_body_cardinality() -> None:
    program = compile(TryCatch(Literal(5)))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.TRANSPARENT
    assert program.attr(program.root, Attr.CHILD_CARDINALITY) is Cardinality.SCALAR

    stream = compile(TryCatch(Iter(Literal([1, 2]))))
    assert stream.attr(stream.root, Attr.CHILD_CARDINALITY) is Cardinality.STREAM


# --- scalar body ----------------------------------------------------------


def test_scalar_success_forwards_the_body_value() -> None:
    value, _ = run(TryCatch(Literal(5)))
    assert value == 5


def test_scalar_failure_runs_the_catch_in_place() -> None:
    value, _ = run(TryCatch(BoomAction("boom"), Literal(9)))
    assert value == 9


def test_catch_can_read_the_error_handed_to_it() -> None:
    # The catch lambda gets the error; reading it yields the exception
    # string, which forwards as the result.
    value, _ = run(TryCatch(BoomAction("boom"), lambda error: error))
    assert value == "boom"


def test_the_error_frame_never_reaches_the_caller() -> None:
    # The error's frame is pushed for the catch alone; the caller's Context
    # comes back as it went in.
    ctx = Context()
    _, out = run(TryCatch(BoomAction("boom"), lambda error: error), ctx)
    assert out is ctx


def test_catch_writes_land_on_the_live_context() -> None:
    # No isolated copy: a catch writing a mem slot bound outside is seen after.
    catch = lambda error: S.seen.set(error)  # noqa: E731
    data, ctx = _mem()
    run(TryCatch(BoomAction("boom"), catch), ctx)
    assert data["seen"] == "boom"


def test_stream_catch_reads_the_error_for_its_whole_drain() -> None:
    # The fallback stream reads the error per item, lazily, while it drains.
    tree = TryCatch(
        _BoomStream(1, "mid"), lambda error: Map(Iter(Literal([1, 2])), lambda _: error)
    )
    items, _ = collect(compile(tree))
    assert items == [0, "mid", "mid"]


def test_a_catch_lambda_takes_at_most_the_error() -> None:
    with pytest.raises(TypeError, match="hands its body 1 value"):
        TryCatch(BoomAction("boom"), lambda error, extra: error)


def test_failure_without_a_catch_propagates() -> None:
    with pytest.raises(ValueError, match="boom"):
        run(TryCatch(BoomAction("boom")))


def test_a_noop_catch_still_catches() -> None:
    """``except: pass``: a catch given is a catch, whatever it is."""
    value, _ = run(TryCatch(BoomAction("boom"), catch=lambda err: nu.Noop()))
    assert value is None
    value, _ = run(TryCatch(BoomAction("boom"), catch=nu.Noop()))
    assert value is None


def test_a_noop_finally_alone_still_propagates() -> None:
    with pytest.raises(ValueError, match="boom"):
        run(TryCatch(BoomAction("boom"), finally_=nu.Noop()))


def test_errors_without_a_catch_is_refused() -> None:
    with pytest.raises(TypeError, match="catch="):
        TryCatch(BoomAction("boom"), errors=ValueError)


# --- typed errors filter --------------------------------------------------


def test_error_outside_the_filter_propagates_unretried() -> None:
    with pytest.raises(ValueError, match="boom"):
        run(TryCatch(BoomAction("boom"), Literal(9), errors=KeyError))


def test_error_inside_the_filter_is_caught() -> None:
    value, _ = run(TryCatch(BoomAction("boom"), Literal(9), errors=ValueError))
    assert value == 9


# --- finally_ -------------------------------------------------------------


def test_finally_runs_on_success_and_persists() -> None:
    data, ctx = _mem()
    value, _ = run(TryCatch(Literal(5), finally_=_set("done", True)), ctx)
    assert value == 5
    assert data["done"] is True


def test_finally_runs_after_a_caught_failure() -> None:
    data, ctx = _mem()
    value, _ = run(TryCatch(BoomAction("boom"), Literal(9), _set("done", True)), ctx)
    assert value == 9
    assert data["done"] is True


def test_finally_runs_even_when_the_failure_propagates() -> None:
    data, ctx = _mem()
    tree = TryCatch(BoomAction("boom"), finally_=_set("done", True))
    with pytest.raises(ValueError, match="boom"):
        run(tree, ctx)
    # finally ran against the live ctx before the error propagated.
    assert data["done"] is True


# --- void body ------------------------------------------------------------


def test_void_success_forwards_nothing_and_the_body_effect_lands() -> None:
    data, ctx = _mem()
    value, _ = run(TryCatch(_set("a", 1)), ctx)
    assert value is None
    assert data["a"] == 1


# --- stream body ----------------------------------------------------------


def test_stream_success_forwards_the_whole_stream() -> None:
    items, _ = collect(compile(TryCatch(Iter(Literal([1, 2, 3])))))
    assert items == [1, 2, 3]


def test_stream_failure_mid_drain_appends_the_catch_stream() -> None:
    # The body emits its prefix, then fails; the fallback stream follows it.
    tree = TryCatch(_BoomStream(2, "mid"), Iter(Literal([9])))
    items, _ = collect(compile(tree))
    assert items == [0, 1, 9]


def test_stream_finally_runs_after_the_stream_drains() -> None:
    tree = TryCatch(Iter(Literal([1, 2])), finally_=_set("done", True))
    data, ctx = _mem()
    items, _ = collect(compile(tree), ctx)
    assert items == [1, 2]
    assert data["done"] is True


# --- async surface --------------------------------------------------------


async def test_async_scalar_failure_runs_the_catch() -> None:
    value, _ = await arun(TryCatch(BoomAction("boom"), Literal(9)))
    assert value == 9


async def test_async_catch_reads_the_error_and_finally_persists() -> None:
    data, ctx = _mem()
    value, _ = await arun(
        TryCatch(BoomAction("boom"), lambda error: error, _set("done", True)), ctx
    )
    assert value == "boom"
    assert data["done"] is True


async def test_async_failure_without_a_catch_propagates() -> None:
    with pytest.raises(ValueError, match="boom"):
        await arun(TryCatch(BoomAction("boom")))


# --- else_ ----------------------------------------------------------------


class _Step(ScalarAction):
    """Logs its name, then raises ``error`` or yields ``value``; runs on both paths."""

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self, log: list, name: str, value: object = None, error: BaseException | None = None
    ) -> None:
        super().__init__()
        self._log, self._name, self._value, self._error = log, name, value, error

    def _eval(self, rt, nid):
        self._log.append(self._name)
        if self._error is not None:
            raise self._error
        return self._value

    async def _aeval(self, rt, nid):
        return self._eval(rt, nid)


both_drives = pytest.mark.parametrize("drive", ["sync", "async"])


def _value(drive: str, tree: nu.Nu) -> object:
    return (run(tree) if drive == "sync" else asyncio.run(arun(tree)))[0]


def _items(drive: str, tree: nu.Nu) -> list:
    program = compile(tree)
    return (collect(program) if drive == "sync" else asyncio.run(acollect(program)))[0]


def _first(drive: str, tree: nu.Nu) -> object:
    program = compile(tree)
    return (first(program) if drive == "sync" else asyncio.run(afirst(program)))[0]


@both_drives
@pytest.mark.parametrize("given", [(), ("catch",), ("finally_",), ("catch", "finally_")])
@pytest.mark.parametrize("value", [5, None, NULL])
def test_else_runs_after_the_body_and_the_body_value_stays(drive, given, value) -> None:
    log: list = []
    branches = {name: _Step(log, name, "dropped") for name in given}
    tree = TryCatch(_Step(log, "body", value), else_=_Step(log, "else_", "dropped"), **branches)
    assert _value(drive, tree) is value
    assert log == ["body", "else_", *(["finally_"] if "finally_" in given else [])]


@both_drives
def test_else_does_not_run_after_a_caught_error(drive) -> None:
    log: list = []
    tree = TryCatch(
        _Step(log, "body", error=ValueError("boom")),
        catch=_Step(log, "catch", 9),
        else_=_Step(log, "else_"),
        finally_=_Step(log, "finally_"),
    )
    assert _value(drive, tree) == 9
    assert log == ["body", "catch", "finally_"]


@both_drives
@pytest.mark.parametrize(
    "error", [ValueError, asyncio.CancelledError, KeyboardInterrupt, GeneratorExit]
)
def test_else_does_not_run_after_an_error_nothing_caught(drive, error) -> None:
    log: list = []
    tree = TryCatch(
        _Step(log, "body", error=error()),
        catch=_Step(log, "catch"),
        errors=KeyError,
        else_=_Step(log, "else_"),
        finally_=_Step(log, "finally_"),
    )
    with pytest.raises(error):
        _value(drive, tree)
    assert log == ["body", "finally_"]


@both_drives
@pytest.mark.parametrize("error", [ValueError, asyncio.CancelledError])
def test_an_error_in_else_passes_the_catch_and_still_runs_finally(drive, error) -> None:
    log: list = []
    tree = TryCatch(
        _Step(log, "body"),
        catch=_Step(log, "catch"),
        else_=_Step(log, "else_", error=error()),
        finally_=_Step(log, "finally_"),
    )
    with pytest.raises(error):
        _value(drive, tree)
    assert log == ["body", "else_", "finally_"]


@pytest.mark.parametrize(
    ("body", "else_"),
    [(nu.Delay(60), nu.Noop()), (nu.Noop(), nu.Delay(60))],
    ids=["in the body", "in else_"],
)
async def test_a_task_cancel_skips_the_rest_but_finally(body, else_) -> None:
    log: list = []
    tree = TryCatch(
        body,
        catch=_Step(log, "catch"),
        else_=else_ >> _Step(log, "else_"),
        finally_=_Step(log, "finally_"),
    )
    task = asyncio.ensure_future(arun(tree))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert log == ["finally_"]


@both_drives
def test_stream_else_runs_once_after_the_drain_and_before_finally(drive) -> None:
    log: list = []
    body = Map(Iter(Literal([1, 2])), lambda _: _Step(log, "item", 7))
    tree = TryCatch(body, else_=_Step(log, "else_"), finally_=_Step(log, "finally_"))
    assert _items(drive, tree) == [7, 7]
    assert log == ["item", "item", "else_", "finally_"]


@both_drives
def test_stream_else_does_not_run_when_the_catch_takes_over(drive) -> None:
    log: list = []
    tree = TryCatch(
        Map(Iter(Literal([1, 0])), lambda n: nu.Div(1, n)),
        catch=Iter(Literal([9])),
        else_=_Step(log, "else_"),
        finally_=_Step(log, "finally_"),
    )
    assert _items(drive, tree) == [1.0, 9]
    assert log == ["finally_"]


@both_drives
def test_stream_else_does_not_run_when_the_consumer_stops_early(drive) -> None:
    log: list = []
    tree = TryCatch(
        Iter(Literal([1, 2])), else_=_Step(log, "else_"), finally_=_Step(log, "finally_")
    )
    assert _first(drive, tree) == 1
    assert log == ["finally_"]


@both_drives
def test_an_error_in_a_stream_else_passes_the_catch(drive) -> None:
    log: list = []
    tree = TryCatch(
        Iter(Literal([1])),
        catch=Iter(Literal([9])),
        else_=BoomAction("boom"),
        finally_=_Step(log, "finally_"),
    )
    with pytest.raises(ValueError, match="boom"):
        _items(drive, tree)
    assert log == ["finally_"]


@pytest.mark.parametrize("branch", ["else_", "finally_"])
@pytest.mark.parametrize(
    "place",
    [
        lambda x: x >> nu.Noop(),
        lambda x: nu.Race(x),
        lambda x: nu.ParallelAsync(x, nu.Noop()),
        lambda x: nu.ForEachDo(Literal([1]), lambda _: x),
    ],
    ids=[">>", "Race", "ParallelAsync", "ForEachDo"],
)
async def test_a_flow_with_else_goes_where_one_with_finally_goes(place, branch) -> None:
    log: list = []
    program = TryCatch(nu.Noop() >> _Step(log, "body"), **{branch: _Step(log, branch, 1)})
    await arun(place(program))
    assert log == ["body", branch]


@pytest.mark.parametrize("branch", ["else_", "finally_"])
@pytest.mark.parametrize("atom", [AsyncOnlyAction("x"), SyncOnlyAction("x"), _set("a", 1)])
def test_else_counts_in_the_attributes_as_finally_does(atom, branch) -> None:
    root = compile(TryCatch(Iter(Literal([1])), **{branch: atom})).attrs
    own = compile(atom).attrs
    for name in (Attr.HAS_ASYNC_ONLY_ATOM, Attr.HAS_SYNC_ONLY_ATOM, Attr.COMPOSITION_EFFECTS):
        assert root[name][0] == own[name][0]
    assert root[Attr.CHILD_CARDINALITY][0] is Cardinality.STREAM


def test_else_survives_a_rewrite_and_the_wire() -> None:
    old, new = Literal("old"), Literal("new")
    tree = TryCatch(Literal(5), else_=S.done.set(old))
    grafted = nu.tree.graft(tree, old, new)
    assert not nu.tree.equal(tree, grafted)
    data, ctx = _mem()
    assert run(wire.loads(wire.dumps(grafted)), ctx)[0] == 5
    assert data["done"] == "new"


def test_else_and_finally_with_the_same_branch_are_different_terms() -> None:
    assert not nu.tree.equal(
        TryCatch(Literal(5), else_=nu.Noop()), TryCatch(Literal(5), finally_=nu.Noop())
    )


def test_the_first_four_arguments_keep_their_positions() -> None:
    data, ctx = _mem()
    tree = TryCatch(BoomAction("boom"), Literal(9), _set("done", True), ValueError)
    assert run(tree, ctx)[0] == 9
    assert data["done"] is True


@both_drives
def test_an_error_that_can_not_describe_itself_is_the_one_caught(drive) -> None:
    class MuteError(Exception):
        def __str__(self) -> str:
            raise ValueError("no words")

    error = MuteError()
    body = _Step([], "body", error=error)
    assert _value(drive, TryCatch(body, catch=lambda err: nu.Str(err))) == "MuteError"
    with pytest.raises(MuteError) as raised:
        _value(drive, TryCatch(body, catch=lambda err: nu.Raise(err)))
    assert raised.value is error
