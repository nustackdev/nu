"""Where a program out of an MEval runs, promised and not.

Promised, an ``MEval`` is planned like any other node, so it runs or is refused
just as its *static twin* is: the same tree with the program written in its
place. Unpromised, its program runs where the ``MEval`` stands, and ``STANDS``
says what that comes to. Two things differ from the twin even when promised: the
smart ``Parallel`` takes no ``MEval``, and the program plans its own arms.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

import pytest

import nu
from nu.engine.structure import Declared
from nu.engine.validation import ValidationError
from nu.lang import Attr


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


# --- atoms that say where they ran ---------------------------------------


class Ran(nu.Shape):
    """Where the probes record."""

    log = nu.ObjectRef.slot()


class Portable(nu.ScalarAction):
    """Records under its name which thunk ran it, and whether on a worker thread."""

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, name: str) -> None:
        super().__init__()
        self._name = name

    def _record(self, rt: Runtime, path: str) -> None:
        worker = threading.current_thread().name.startswith("nu-worker")
        rt.ctx.get(dict, Ran)["log"][self._name] = f"{path} {'worker' if worker else 'caller'}"

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        return lambda rt: self._record(rt, "sync")

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> None:
            self._record(rt, "async")

        return athunk


class AsyncOnly(Portable):
    _requires_async = Declared(value=True, name="requires_async")


class SyncOnly(Portable):
    _async_affinity = Declared(value=False, name="async_affinity")


PROGRAMS = {
    "portable": lambda: Portable("p"),
    "async only": lambda: AsyncOnly("a"),
    "sync only": lambda: SyncOnly("s"),
    "both": lambda: AsyncOnly("a") >> SyncOnly("s"),
}

PLACES = {
    "root": lambda x: x,
    "sequence": lambda x: nu.Noop() >> x,
    "beside async": lambda x: AsyncOnly("before") >> x,
    "span": lambda x: nu.TryCatch(x, finally_=nu.Noop()),
    "async span": lambda x: nu.Timeout(5.0, x),
    "fan out": lambda x: nu.ForEachParAsync([1], lambda _: x),
    "Race": lambda x: nu.Race(x),
    "AnyN": lambda x: nu.AnyN(x),
    "beside sync in Race": lambda x: nu.Race(SyncOnly("before") >> x),
    "ParallelAsync": lambda x: nu.ParallelAsync(x),
    "ParallelThreaded": lambda x: nu.ParallelThreaded(x),
    "ParallelThreaded on the loop": lambda x: nu.Timeout(5.0, nu.ParallelThreaded(x)),
}


def promised(program: nu.Nu) -> nu.Nu:
    folds = nu.compile(program).attrs
    names = (Attr.HAS_ASYNC_ONLY_ATOM, Attr.HAS_SYNC_ONLY_ATOM)
    return nu.mrun(nu.MNu.of(program), promise={str(name): folds[name][0] for name in names})


def unpromised(program: nu.Nu) -> nu.Nu:
    return nu.mrun(nu.MNu.of(program))


def outcome(term: nu.Nu, drive: str, max_parallel: int) -> dict | str:
    """Where each probe in ``term`` ran, or ``"refused"``."""
    log: dict = {}
    ctx = nu.Context().bind(dict, {"log": log}, Ran)
    try:
        if drive == "sync":
            nu.run(term, ctx, max_parallel=max_parallel)
        else:
            asyncio.run(nu.arun(term, ctx, max_parallel=max_parallel))
    except nu.meta.EvalPromiseError:
        raise
    except (RuntimeError, ValidationError) as error:
        assert "async-only" in str(error) or "sync-only" in str(error), error
        return "refused"
    return log


# --- promised ------------------------------------------------------------


@pytest.mark.parametrize("program", PROGRAMS)
@pytest.mark.parametrize("place", PLACES)
def test_promised_it_ends_as_its_static_twin(place, program) -> None:
    placed, built = PLACES[place], PROGRAMS[program]
    for drive, max_parallel in (("sync", 1), ("sync", 4), ("async", 1), ("async", 4)):
        twin = outcome(placed(built()), drive, max_parallel)
        assert outcome(placed(promised(built())), drive, max_parallel) == twin
        assert outcome(placed(promised(promised(built()))), drive, max_parallel) == twin


def test_promised_async_only_a_sync_run_is_refused_before_anything_runs() -> None:
    log: dict = {}
    ctx = nu.Context().bind(dict, {"log": log}, Ran)
    with pytest.raises(RuntimeError, match=r"async-only atom \(MEval\)"):
        nu.run(Portable("before") >> promised(AsyncOnly("a")), ctx)
    assert log == {}


def test_what_stands_beside_a_promised_program_is_planned_with_it() -> None:
    arms = nu.Parallel(Portable("p"), Portable("q"))
    ran = outcome(arms >> promised(AsyncOnly("a")), "async", 4)
    assert ran == dict.fromkeys("pqa", "async caller")


@pytest.mark.parametrize(
    ("flow", "program", "law"),
    [
        (nu.ParallelThreaded, "async only", "parallel_threaded_no_async_only_child"),
        (nu.ParallelAsync, "sync only", "parallel_async_no_sync_only_child"),
    ],
)
def test_the_parallel_laws_judge_the_promise(flow, program, law) -> None:
    with pytest.raises(ValidationError, match=law):
        nu.validate(nu.compile(flow(promised(PROGRAMS[program]()))))


def test_the_smart_parallel_takes_no_meval_promised_or_not() -> None:
    for wrap in (promised, unpromised):
        with pytest.raises(ValidationError, match="no_dynamic_under_smart_parallel"):
            nu.validate(nu.compile(nu.Parallel(wrap(Portable("p")))))


def test_the_arms_inside_a_program_are_planned_from_its_own_root() -> None:
    # On the loop, portable arms inherit it. The program does not know it is there.
    def arms() -> nu.Nu:
        return nu.Parallel(Portable("p"), Portable("q"))

    assert outcome(nu.Timeout(5.0, arms()), "async", 4) == dict.fromkeys("pq", "async caller")
    for wrap in (promised, unpromised):
        ran = outcome(nu.Timeout(5.0, wrap(arms())), "async", 4)
        assert ran == dict.fromkeys("pq", "sync worker")


@pytest.mark.parametrize("name", [Attr.HAS_ASYNC_ONLY_ATOM, Attr.HAS_SYNC_ONLY_ATOM])
@pytest.mark.parametrize("claim", [True, False, None])
def test_the_promise_is_the_fold_value(name, claim) -> None:
    promise = {} if claim is None else {str(name): claim}
    tree = nu.Noop() >> nu.mrun(nu.MNu.of(Portable("p")), promise=promise)
    assert nu.compile(tree).attrs[name][0] is bool(claim)


def test_the_atoms_of_the_carrier_count_whatever_is_promised() -> None:
    carrier = nu.Timeout(5.0, nu.MNu.of(Portable("p")))
    tree = nu.MEval(carrier, promise={"has_async_only_atom": False})
    assert nu.compile(tree).attrs[Attr.HAS_ASYNC_ONLY_ATOM][0] is True


# --- unpromised ----------------------------------------------------------

ATOMS = {"portable": {"p"}, "async only": {"a"}, "sync only": {"s"}, "both": {"a", "s"}}

#: The places a pool takes off the loop.
OFF_LOOP = {"beside sync in Race", "ParallelThreaded", "ParallelThreaded on the loop"}

#: Drive, pool, place: what each program comes to. ``loop`` runs every atom on
#: the event loop, ``sync`` runs all but async-only ones, on the named thread.
STANDS = [
    *[("async", 1, place, "loop") for place in PLACES],
    *[("async", 4, place, "loop") for place in PLACES if place not in OFF_LOOP],
    # The arm was planned off the loop, for the sync-only atom it is known to hold.
    ("async", 4, "beside sync in Race", "sync worker"),
    ("async", 4, "ParallelThreaded", "sync worker"),
    ("async", 4, "ParallelThreaded on the loop", "sync worker"),
    ("sync", 1, "root", "sync caller"),
    ("sync", 1, "sequence", "sync caller"),
    ("sync", 1, "span", "sync caller"),
    ("sync", 1, "ParallelThreaded", "sync caller"),
    ("sync", 4, "ParallelThreaded", "sync worker"),
]


@pytest.mark.parametrize(("drive", "max_parallel", "place", "stands"), STANDS)
def test_unpromised_it_runs_where_the_meval_stands(drive, max_parallel, place, stands) -> None:
    for name, build in PROGRAMS.items():
        ran = outcome(PLACES[place](unpromised(build())), drive, max_parallel)
        if stands != "loop" and "a" in ATOMS[name]:
            assert ran == "refused", name
            continue
        ran.pop("before", None)
        assert ran == dict.fromkeys(ATOMS[name], "async caller" if stands == "loop" else stands)
