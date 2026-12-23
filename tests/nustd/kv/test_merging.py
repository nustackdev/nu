"""Brackets merge by storage: nested transactions are one transaction, whatever they are tagged with.

Over every storage, sync and async: one commit at the outermost, all of it or
none, reads through what is written so far. Then how a Shape finds its storage
(its own Navigator, its shards, the main one), and what a sharded commit does
when one shard is lost.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from _support.kv_handles import held_on

import nu
from nu import Context, Shape, arun, run
from nu.lang import ScalarQuery
from nustd import kv
from nustd.kv import PartialCommitError, Snapshot, Transaction, atomic
from virtuals import Navigator
from virtuals.codecs import NoOpCodec
from virtuals.storages.mem import InMemoryStorage
from virtuals.tkv.storage import StorageTransactionAbortedError, StorageTransactionConflictError


if TYPE_CHECKING:
    from collections.abc import Callable


class State(Shape):
    n = kv.IntRef.slot()
    m = kv.IntRef.slot()
    d = kv.DictRef.slot(int)


class App(Shape):
    n = kv.IntRef.slot()


SEED = atomic(State.n.set(0) >> State.m.set(0) >> State.d.set({"a": 1}))
BOOM = nu.raise_(ValueError, "boom")
SEEN = nu.Tuple.of(State.n, State.m, nu.list(State.d.keys()))
UNTOUCHED = (0, 0, ["a"])


def swallowed(term: nu.Nu, errors: type[Exception] = ValueError) -> nu.Nu:
    return nu.TryCatch(term, errors=errors, catch=nu.print(""))


@pytest.fixture(params=["memory", "sqlite", "rocksdb", "lmdb"])
def store(request, tmp_path):
    """A fresh ``navigator()`` spec of each storage, over the same files every time it is asked."""
    if request.param == "memory":
        return kv.memory_navigator
    if request.param != "sqlite":
        pytest.importorskip({"rocksdb": "rdbpy", "lmdb": "lmdb"}[request.param])
    make = getattr(kv, f"{request.param}_navigator")
    return lambda: make(str(tmp_path / "store"))


@pytest.fixture(params=["sync", "async"])
def go(request):
    if request.param == "sync":
        return lambda term: run(term)[0]
    return lambda term: asyncio.run(arun(term, max_parallel=4))[0]


def after(store, go, term: nu.Nu) -> object:
    """What the store holds once ``term`` ran on a seeded one."""
    out: dict = {}

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(_into: object, value: object) -> object:
        """Hands the read to the test."""
        out["seen"] = value

    go(nu.With(store(), body=SEED >> term >> nu.let(lambda v: keep("", v), v=atomic(SEEN))))
    n, m, keys = out["seen"]
    return n, m, sorted(keys)


LANDS = {
    "two merge": (
        atomic(atomic(State.n.set(1)) >> atomic(State.d["b"].set(2))),
        (1, 0, ["a", "b"]),
    ),
    "the inner one opens the store first": (
        atomic(atomic(State.n.set(7)) >> State.m.set(State.n + 1)),
        (7, 8, ["a"]),
    ),
    "the inner one reads what the outer wrote": (
        atomic(State.n.set(7) >> atomic(State.m.set(State.n + 1))),
        (7, 8, ["a"]),
    ),
    "a snapshot inside reads what the transaction wrote": (
        atomic(State.n.set(7) >> nu.let(lambda v: State.m.set(v), v=atomic(State.n))),
        (7, 7, ["a"]),
    ),
    "parallel arms": (
        atomic(nu.Parallel(*(atomic(State.d[k].set(1)) for k in "bcd"))),
        (0, 0, ["a", "b", "c", "d"]),
    ),
    "a raise after both": (
        swallowed(atomic(atomic(State.n.set(1)) >> atomic(State.d["b"].set(2)) >> BOOM)),
        UNTOUCHED,
    ),
    "a failed one that was caught": (
        swallowed(
            atomic(State.n.set(1) >> swallowed(atomic(State.d["b"].set(1) >> BOOM))),
            StorageTransactionAbortedError,
        ),
        UNTOUCHED,
    ),
    "a failed one three deep": (
        swallowed(
            atomic(State.n.set(1) >> atomic(swallowed(atomic(State.d["a"].erase() >> BOOM)))),
            StorageTransactionAbortedError,
        ),
        UNTOUCHED,
    ),
}


@pytest.mark.parametrize("name", LANDS)
def test_nested_transactions_are_one(store, go, name) -> None:
    term, expected = LANDS[name]
    assert after(store, go, term) == expected


# --- which storage ----------------------------------------------------------------------


@pytest.fixture
def stores():
    with (
        InMemoryStorage(codec=NoOpCodec()) as one,
        InMemoryStorage(codec=NoOpCodec()) as two,
    ):
        yield one, two


def on_n(site: tuple, path: tuple) -> bool:
    return site[0] == "n"


def not_on_n(site: tuple, path: tuple) -> bool:
    return site[0] != "n"


def keys_in(storage: InMemoryStorage) -> list[str]:
    ctx = Context().bind(Navigator, Navigator(storage))
    return [s for s in ("n", "m") if run(atomic(getattr(State, s).exists()), ctx)[0]]


WRITE_BOTH = State.n.set(1) >> State.m.set(1)


def test_a_write_never_reaches_a_store_that_is_not_its_own(stores) -> None:
    main, own = stores
    ctx = Context().bind(Navigator, Navigator(main)).bind(Navigator, Navigator(own), State)
    with pytest.raises(LookupError, match=r"no bracket is open on the store of State\.n"):
        run(Transaction(State.n.set(1)), ctx)
    assert keys_in(main) == keys_in(own) == []
    run(atomic(Transaction(State.n.set(1))), ctx)
    assert (keys_in(main), keys_in(own)) == ([], ["n"])


@pytest.mark.parametrize("tags", [(State,), ()], ids=["the Shape's own shards", "main shards"])
def test_a_shape_finds_its_shards(stores, tags) -> None:
    one, two = stores
    ctx = (
        Context()
        .bind(Navigator, Navigator(one), *tags, shard=on_n)
        .bind(Navigator, Navigator(two), *tags, shard=not_on_n)
    )
    run(atomic(WRITE_BOTH), ctx)
    assert (keys_in(one), keys_in(two)) == (["n"], ["m"])


def test_two_shards_on_one_storage_share_a_transaction(stores) -> None:
    one, _ = stores
    ctx = (
        Context()
        .bind(Navigator, Navigator(one), State, shard=on_n)
        .bind(Navigator, Navigator(one), State, shard=not_on_n)
    )
    with pytest.raises(ValueError, match="boom"):
        run(atomic(WRITE_BOTH >> BOOM), ctx)
    assert keys_in(one) == []
    run(atomic(WRITE_BOTH), ctx)
    assert keys_in(one) == ["n", "m"]


def _lose_commits_on(storage: InMemoryStorage, monkeypatch, times: int = 1) -> None:
    begin, left = storage.begin_transaction, [times]

    def begin_and_lose(**kwargs: object) -> object:
        txn = begin(**kwargs)
        if left[0]:
            left[0] -= 1
            monkeypatch.setattr(type(txn), "commit", _lose_on(storage, type(txn).commit))
        return txn

    monkeypatch.setattr(storage, "begin_transaction", begin_and_lose)


def _lose_on(storage: InMemoryStorage, commit):
    def lose(self) -> None:
        if self.storage is not storage:
            return commit(self)
        self.abort()
        raise StorageTransactionConflictError("lost")

    return lose


def _sharded(one: InMemoryStorage, two: InMemoryStorage) -> Context:
    return (
        Context()
        .bind(Navigator, Navigator(one), State, shard=on_n)
        .bind(Navigator, Navigator(two), State, shard=not_on_n)
    )


def test_a_shard_lost_before_any_landed_leaves_none_open(stores, monkeypatch) -> None:
    one, two = stores
    _lose_commits_on(one, monkeypatch)
    with pytest.raises(StorageTransactionConflictError):
        run(Transaction(WRITE_BOTH, scope=State), _sharded(one, two))
    assert not two._active_transactions
    assert keys_in(two) == []


def test_a_shard_lost_after_another_landed_is_not_retried(stores, monkeypatch) -> None:
    one, two = stores
    _lose_commits_on(two, monkeypatch)
    with pytest.raises(PartialCommitError):
        run(atomic(WRITE_BOTH), _sharded(one, two))
    assert (keys_in(one), keys_in(two)) == (["n"], [])


# --- reads, waits, detached work --------------------------------------------------------


async def test_snapshots_inside_a_snapshot_are_one_read(stores) -> None:
    ctx = Context().bind(Navigator, Navigator(stores[0]))
    await arun(atomic(State.n.set(0)), ctx)
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def look(_into: object, value: object) -> object:
        """Records a read."""
        seen.append(value)

    reads = Snapshot(look("", State.n) >> nu.Delay(0.1) >> look("", Snapshot(State.n)))
    await arun(nu.ParallelAsync(reads, nu.Delay(0.05) >> atomic(State.n.set(5))), ctx)
    assert seen == [0, 0]


async def test_a_debounced_run_commits_on_its_own(stores) -> None:
    ctx = Context().bind(Navigator, Navigator(stores[0]))

    def later(p: nu.Nu) -> nu.Nu:
        return nu.Debounce(0.05, atomic(State.m.set(State.n + 1)), pending=p)

    program = nu.let(lambda p: atomic(State.n.set(1) >> later(p)) >> nu.Delay(0.2), p=None)
    await arun(program, ctx)
    assert run(atomic(State.m), ctx)[0] == 2


class _Look(ScalarQuery):
    """Hands the runtime it is in to ``fn``."""

    def __init__(self, fn: Callable) -> None:
        super().__init__()
        self._fn = fn

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        return self._fn


def test_two_shapes_on_the_main_store_hold_one_handle(stores) -> None:
    held: list = []
    look = _Look(lambda rt: held.extend((held_on(rt, State), held_on(rt, App))))
    ctx = Context().bind(Navigator, Navigator(stores[0]))
    run(Transaction(Snapshot(look, scope=App), scope=State), ctx)
    assert held[0] is held[1] is not None
