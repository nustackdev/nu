r"""Where kv meets the search fabric: paths, the point ref, Index / Unindex and the checked query.

One in-memory store (``State``) and one SQLite index (``Search``). Checks:

- refs give their logical and physical paths; under a composite view the
  physical one keeps the data-layer segment, and ``logical_key`` of it is
  the logical one.
- the point ref reads one stored key: a value, NULL for nothing or a
  container; it counts as a store read for ``atomic``; it has no set.
- ``Index`` puts a leaf with its paths and current value once its set
  committed, ``Unindex`` drops it once its erase committed; an abort puts
  or drops nothing; the leaf's key is evaluated once; both are transparent
  and take only a leaf set or erase.
- ``IndexQuery`` checks every hit: a parent erased whole drops the doc, a
  stale physical pointer is repaired by walking the views, a doc put after
  the caller's snapshot opened is kept, the page refills to ``limit`` and
  its cursor skips no live hit.
- every run answers the same under ``nu.run`` and ``nu.arun``.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
import nustd
from nu import Context, Shape
from nu.lang import is_null
from nustd.kv import (
    DictRef,
    Index,
    IndexQuery,
    IntRef,
    LogDictRef,
    OrderedDictRef,
    PointRef,
    RefPaths,
    StrRef,
    Unindex,
    atomic,
)
from nustd.search import IndexRef, SearchFabric, SQLiteBackend
from virtuals import Navigator
from virtuals.codecs import NoOpCodec
from virtuals.storages.mem import InMemoryStorage
from virtuals.tkv.observer import data_layer, logical_key
from virtuals.tkv.storage import TransactionProtocol


DATA = data_layer("data")


class Note(Shape):
    title = StrRef.slot()
    body = StrRef.slot()
    stars = IntRef.slot()


class Folder(Shape):
    notes = LogDictRef.slot(Note)


class State(Shape):
    notes = DictRef.slot(Note)
    log = LogDictRef.slot(Note)
    folders = OrderedDictRef.slot(Folder)
    title = StrRef.slot()


Search = IndexRef("search")


@pytest.fixture(params=["sync", "async"])
def mode(request):
    return request.param


@pytest.fixture
def ctx(tmp_path):
    """State on in-memory storage, the search index on SQLite, both open."""
    fabric = SearchFabric(backend=SQLiteBackend, options={"path": str(tmp_path / "search.db")})
    with InMemoryStorage(codec=NoOpCodec()) as storage:
        base = Context().bind(Navigator, Navigator(storage), State)
        fabric.setup(base)
        try:
            yield base.bind(SearchFabric, fabric, "search")
        finally:
            fabric.cleanup()


@pytest.fixture
def go(ctx, mode):
    """Run a term atomically on the store, sync or async."""

    def run(term):
        term = atomic(term)
        if mode == "sync":
            return nu.run(term, ctx)[0]
        return asyncio.run(nu.arun(term, ctx))[0]

    return run


@pytest.fixture
def backend(ctx):
    return ctx.get(SearchFabric, "search").backend


def logicals(page):
    return [hit["logical"] for hit in page["hits"]]


def put(go, ref, text):
    go(Index(ref.set(text), Search))


# --- paths ------------------------------------------------------------------


def test_a_plain_path_is_the_same_both_ways(go):
    assert go(RefPaths(State.notes["n1"].title)) == {
        "logical": ("notes", "n1", "title"),
        "physical": ("notes", "n1", "title"),
    }


def test_a_composite_view_keeps_its_data_layer_in_the_physical_path(go):
    paths = go(RefPaths(State.folders["f"].notes["n1"].title))
    assert paths["logical"] == ("folders", "f", "notes", "n1", "title")
    assert paths["physical"] == ("folders", DATA, "f", "notes", DATA, "n1", "title")
    assert logical_key(paths["physical"]) == paths["logical"]


def test_a_container_ref_has_paths_too(go):
    assert go(RefPaths(State.log["n1"])) == {
        "logical": ("log", "n1"),
        "physical": ("log", DATA, "n1"),
    }


def test_paths_need_nothing_stored(go):
    assert go(RefPaths(State.title))["physical"] == ("title",)


def test_paths_take_a_kv_ref_only():
    with pytest.raises(TypeError, match="kv ref"):
        RefPaths(nu.Str("x"))
    with pytest.raises(TypeError, match="kv ref"):
        RefPaths(PointRef(State, ("title",)))


# --- point ref --------------------------------------------------------------


def test_the_point_ref_reads_one_stored_key(go):
    go(State.log["n1"].title.set("hello"))
    assert go(PointRef(State, ("log", DATA, "n1", "title"))) == "hello"


def test_the_point_ref_reads_null_for_nothing_or_a_container(go):
    go(State.log["n1"].title.set("hello"))
    assert is_null(go(PointRef(State, ("log", "n1", "title"))))
    assert is_null(go(PointRef(State, ("log", DATA, "n1"))))
    assert is_null(go(PointRef(State)))


def test_the_point_ref_takes_a_computed_path(go):
    go(State.title.set("t"))
    assert go(PointRef(State, nu.List.of("title"))) == "t"


def test_the_point_ref_is_a_store_read_and_has_no_set():
    term = atomic(PointRef(State, ("title",)))
    assert isinstance(term, nustd.kv.Snapshot)
    assert term.scope is State
    assert not hasattr(PointRef(State, ("title",)), "set")


def test_the_point_ref_refuses_a_str_path(go):
    with pytest.raises(TypeError, match="physical path"):
        go(PointRef(State, "title"))


# --- Index / Unindex --------------------------------------------------------


def test_index_puts_the_leaf_once_its_set_ran(go):
    assert go(Index(State.notes["n1"].title.set("Groceries for the week"), Search)) is None
    assert go(State.notes["n1"].title) == "Groceries for the week"
    page = go(IndexQuery(Search, State, "groc"))
    assert logicals(page) == [("notes", "n1", "title")]
    assert page["hits"][0]["physical"] == ("notes", "n1", "title")


def test_index_stores_the_physical_path_under_composite_views(go, backend):
    put(go, State.folders["f"].notes["n1"].title, "quarterly report")
    (hit,) = backend.query("quarterly").hits
    assert hit.logical == ("folders", "f", "notes", "n1", "title")
    assert hit.physical == ("folders", DATA, "f", "notes", DATA, "n1", "title")


def test_a_second_set_replaces_the_text(go):
    put(go, State.title, "apples")
    put(go, State.title, "pears")
    assert logicals(go(IndexQuery(Search, State, "apples"))) == []
    assert logicals(go(IndexQuery(Search, State, "pears"))) == [("title",)]


def test_index_reads_the_value_back_in_the_same_transaction(go, backend):
    go(
        Index(State.title.set("draft"), Search)
        >> Index(State.notes["n1"].title.set(State.title.upper()), Search)
    )
    texts = {hit.logical: "".join(t for t, _ in hit.snippet) for hit in backend.query("draft").hits}
    assert texts == {("title",): "draft", ("notes", "n1", "title"): "DRAFT"}


def test_unindex_drops_the_leaf_once_its_erase_ran(go, backend):
    put(go, State.log["n1"].title, "ship the release")
    assert go(Unindex(State.log["n1"].title.erase(), Search)) is None
    assert is_null(go(State.log["n1"].title))
    assert backend.query("ship").hits == ()


def test_a_body_that_raises_indexes_nothing(go, backend):
    with pytest.raises(ValueError, match="NULL"):
        go(Index(State.title.set(State.notes["gone"].title), Search))
    assert backend.query("gone").hits == ()


def test_the_brackets_take_one_leaf_write_only():
    with pytest.raises(TypeError, match="wraps one set on a kv leaf ref"):
        Index(State.notes["n1"].set({"title": "x"}), Search)
    with pytest.raises(TypeError, match="wraps one erase on a kv leaf ref"):
        Unindex(nu.Str("x"), Search)


@pytest.mark.parametrize(
    "body",
    [
        lambda: State.title.on_change(),
        lambda: State.title.erase(),
        lambda: State.title.fallback("x"),
        lambda: State.title,
    ],
    ids=["stream", "erase", "read", "ref"],
)
def test_index_takes_a_set_and_nothing_else(body):
    with pytest.raises(TypeError, match="wraps one set"):
        Index(body(), Search)


def test_unindex_takes_an_erase_and_nothing_else():
    with pytest.raises(TypeError, match="wraps one erase"):
        Unindex(State.title.set("x"), Search)
    with pytest.raises(TypeError, match="wraps one erase"):
        Unindex(State.title.on_change(), Search)
    with pytest.raises(TypeError, match="such as an IndexRef"):
        Index(State.title.set("x"), "search")


def test_the_brackets_count_as_a_store_write():
    term = atomic(Index(State.title.set("x"), Search))
    assert isinstance(nu.tree.children(term)[0], nustd.kv.Transaction)


def test_an_unbound_index_raises(ctx, mode):
    term = atomic(Index(State.title.set("x"), IndexRef("elsewhere")))
    with pytest.raises(RuntimeError, match="no search backend is bound for elsewhere"):
        if mode == "sync":
            nu.run(term, ctx)
        else:
            asyncio.run(nu.arun(term, ctx))


# --- IndexQuery: the read check ---------------------------------------------


def test_a_parent_erased_whole_is_dropped_by_the_read_check(go, backend):
    put(go, State.log["n1"].title, "meeting notes")
    put(go, State.log["n2"].title, "meeting agenda")
    go(State.log.del_item("n1"))
    assert len(backend.query("meeting").hits) == 2
    assert logicals(go(IndexQuery(Search, State, "meeting"))) == [("log", "n2", "title")]
    assert [hit.logical for hit in backend.query("meeting").hits] == [("log", "n2", "title")]


def test_a_stale_physical_pointer_is_repaired(go, backend):
    put(go, State.log["n1"].title, "travel plans")
    backend.put(("log", "n1", "title"), ("log", "n1", "title"), "travel plans")
    page = go(IndexQuery(Search, State, "travel"))
    assert page["hits"][0]["physical"] == ("log", DATA, "n1", "title")
    (hit,) = backend.query("travel").hits
    assert hit.physical == ("log", DATA, "n1", "title")


def test_a_stale_pointer_to_nothing_is_dropped(go, backend):
    backend.put(("log", "n9", "title"), ("log", "n9", "title"), "phantom")
    assert go(IndexQuery(Search, State, "phantom"))["hits"] == []
    assert backend.query("phantom").hits == ()


def test_an_aborted_write_puts_nothing(go, backend):
    with pytest.raises(ValueError, match="boom"):
        go(Index(State.log["n1"].title.set("lost draft"), Search) >> nu.raise_(ValueError, "boom"))
    assert is_null(go(State.log["n1"].title))
    assert backend.query("lost").hits == ()


def test_an_aborted_erase_keeps_the_doc(go, backend):
    put(go, State.log["n1"].title, "kept draft")
    with pytest.raises(ValueError, match="boom"):
        go(Unindex(State.log["n1"].title.erase(), Search) >> nu.raise_(ValueError, "boom"))
    assert go(State.log["n1"].title) == "kept draft"
    assert logicals(go(IndexQuery(Search, State, "kept"))) == [("log", "n1", "title")]


def test_the_put_waits_for_the_commit(go, backend):
    peek = nu.host(lambda: len(backend.query("pending").hits), name="Peek")
    inside = go(nu.let(lambda _: peek(), _=Index(State.title.set("pending words"), Search)))
    assert inside == 0
    assert len(backend.query("pending").hits) == 1


def test_the_drop_waits_for_the_commit(go, backend):
    put(go, State.title, "leaving words")
    peek = nu.host(lambda: len(backend.query("leaving").hits), name="Peek")
    assert go(nu.let(lambda _: peek(), _=Unindex(State.title.erase(), Search))) == 1
    assert backend.query("leaving").hits == ()


def test_with_no_transaction_the_put_runs_at_once(ctx, mode, backend):
    with InMemoryStorage(codec=NoOpCodec()) as storage:
        txn = storage.begin_transaction()
        bound = ctx.bind(Navigator, Navigator(storage), State).bind(TransactionProtocol, txn)
        term = Index(State.title.set("bare words"), Search)
        if mode == "sync":
            nu.run(term, bound)
        else:
            asyncio.run(nu.arun(term, bound))
        txn.commit()
    assert len(backend.query("bare").hits) == 1


def test_a_minted_key_is_evaluated_once(go, backend):
    minted = []

    def mint():
        minted.append(f"n{len(minted)}")
        return minted[-1]

    Mint = nu.host(mint, name="Mint")
    go(Index(State.notes[Mint()].title.set("hello minted"), Search))
    assert minted == ["n0"]
    assert go(State.notes["n0"].title) == "hello minted"
    assert logicals(go(IndexQuery(Search, State, "minted"))) == [("notes", "n0", "title")]


def test_unindex_evaluates_its_key_once(go, backend):
    put(go, State.notes["n0"].title, "first one")
    put(go, State.notes["n1"].title, "second one")
    minted = []

    def mint():
        minted.append(f"n{len(minted)}")
        return minted[-1]

    Mint = nu.host(mint, name="Mint")
    go(Unindex(State.notes[Mint()].title.erase(), Search))
    assert minted == ["n0"]
    assert [hit.logical for hit in backend.query("one").hits] == [("notes", "n1", "title")]


def test_the_page_refills_past_dropped_hits(go, backend):
    for i in range(5):
        put(go, State.notes[f"n{i}"].title, f"budget {i}")
    go(State.notes["n0"].erase() >> State.notes["n1"].erase() >> State.notes["n2"].erase())
    page = go(IndexQuery(Search, State, "budget", limit=2))
    assert sorted(logicals(page)) == [("notes", "n3", "title"), ("notes", "n4", "title")]
    assert len(backend.query("budget").hits) == 2


def test_a_doc_put_after_the_snapshot_opened_is_kept(ctx, backend):
    # Another writer commits and puts while this query's snapshot is open:
    # its hits are read back in a snapshot opened after the page, so the
    # doc is shown and kept, not dropped.
    def other():
        nu.run(atomic(Index(State.notes["late"].title.set("late arrival"), Search)), ctx)
        return 0

    Other = nu.host(other, name="Other")
    term = atomic(
        nu.let(
            lambda _, __: IndexQuery(Search, State, "late"),
            _=State.title.fallback(""),
            __=Other(),
        )
    )
    assert logicals(nu.run(term, ctx)[0]) == [("notes", "late", "title")]
    assert len(backend.query("late").hits) == 1


def test_the_cursor_skips_no_live_hit_past_dropped_ones(go, backend):
    for i in range(8):
        put(go, State.notes[f"n{i}"].title, f"ledger {i}")
    ranked = [hit.logical for hit in backend.query("ledger", limit=8).hits]
    go(State.notes[ranked[0][1]].erase() >> State.notes[ranked[2][1]].erase())
    first = go(IndexQuery(Search, State, "ledger", limit=3))
    rest = go(IndexQuery(Search, State, "ledger", limit=10, after=first["cursor"]))
    seen = logicals(first) + logicals(rest)
    assert sorted(seen) == sorted(ranked[1:2] + ranked[3:])
    assert len(seen) == len(set(seen))


def test_pages_follow_the_cursor(go):
    for i in range(5):
        put(go, State.notes[f"n{i}"].title, f"budget {i}")
    first = go(IndexQuery(Search, State, "budget", limit=3))
    assert len(first["hits"]) == 3
    assert first["cursor"] is not None
    rest = go(IndexQuery(Search, State, "budget", limit=3, after=first["cursor"]))
    assert len(rest["hits"]) == 2
    assert rest["cursor"] is None
    assert len(set(logicals(first)) | set(logicals(rest))) == 5


def test_a_cursor_reading_none_or_null_is_the_first_page(go):
    for i in range(3):
        put(go, State.notes[f"n{i}"].title, f"budget {i}")
    assert len(IndexQuery(Search, State, "budget")._children) == 4
    whole = logicals(go(IndexQuery(Search, State, "budget")))
    assert logicals(go(IndexQuery(Search, State, "budget", after=None))) == whole
    assert logicals(go(IndexQuery(Search, State, "budget", after=nu.NullForm()))) == whole


def test_a_hit_carries_its_paths_and_snippet(go):
    put(go, State.title, "the quick brown fox")
    (hit,) = go(IndexQuery(Search, State, "brown"))["hits"]
    assert ("brown", True) in hit["snippet"]
    assert set(hit) == {"logical", "physical", "snippet"}


def test_the_query_is_a_store_read():
    term = atomic(IndexQuery(Search, State, "x"))
    assert isinstance(term, nustd.kv.Snapshot)
    assert term.scope is State


def test_a_query_inside_a_write_sees_it_once_committed(go):
    term = nu.let(
        lambda _: IndexQuery(Search, State, "fresh"),
        _=Index(State.title.set("fresh words"), Search),
    )
    assert logicals(go(term)) == []
    assert logicals(go(IndexQuery(Search, State, "fresh"))) == [("title",)]


def test_the_limit_is_checked(go):
    with pytest.raises(ValueError, match="limit"):
        go(IndexQuery(Search, State, "x", limit=0))
