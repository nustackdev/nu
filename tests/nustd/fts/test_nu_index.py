"""The IndexRef surface and every fts term run under nu.run and nu.arun."""

from __future__ import annotations

import asyncio

import pytest
from _support.brackets import config

import nu
import nustd
from nu.lang.null import is_null
from nustd.fts import (
    FtsDrop,
    FtsFabric,
    FtsPut,
    FtsQuery,
    IndexRef,
    SQLiteBackend,
)


Notes = IndexRef("notes")
Other = IndexRef("other")


@pytest.fixture(params=["sync", "async"])
def mode(request):
    return request.param


@pytest.fixture
def run(mode):
    def go(term):
        if mode == "sync":
            return nu.run(term)[0]
        return asyncio.run(nu.arun(term))[0]

    return go


@pytest.fixture
def notes(tmp_path):
    """The Notes binding: wrap a body in it."""
    path = tmp_path / "notes.db"
    return lambda body: nu.With(nustd.fts.sqlite(Notes, path), body=body)


def ids(page):
    return [hit["id"] for hit in page["hits"]]


# --- surface ----------------------------------------------------------------


def test_registered_as_a_lazy_fabric():
    assert "fts" in dir(nustd)
    assert nustd.fts.IndexRef is IndexRef
    assert set(nustd.fts.__all__) <= set(dir(nustd.fts))


def test_is_a_fabric_ref_over_the_fts_fabric():
    assert isinstance(Notes, nu.context.FabricRef)
    assert IndexRef.fabric is FtsFabric


def test_name_is_the_name_child():
    assert Notes.name is nu.tree.children(Notes)[1]
    assert nu.run(Notes.name)[0] == "notes"


def test_methods_build_the_matching_atoms():
    assert isinstance(Notes.put(b"a", "x"), FtsPut)
    assert isinstance(Notes.drop(b"a"), FtsDrop)
    assert isinstance(Notes.query("x"), FtsQuery)
    assert Notes.query("x")._children[0] is Notes


def test_kinds():
    assert isinstance(Notes.put(b"a", "x"), nu.Command)
    assert isinstance(Notes.drop(b"a"), nu.ScalarAction)
    assert isinstance(Notes.query("x"), nu.ScalarQuery)


def test_a_slot_left_out_is_not_in_the_tree():
    assert len(Notes.put(b"a", "x")._children) == 3
    assert len(Notes.put(b"a", "x", b"d")._children) == 4
    assert len(Notes.query("x")._children) == 3
    assert len(Notes.query("x", after=2)._children) == 4


@pytest.mark.parametrize("index", [IndexRef, "notes", None], ids=["class", "name", "none"])
@pytest.mark.parametrize(
    "build",
    [
        lambda index: FtsPut(index, b"a", "x"),
        lambda index: FtsDrop(index, b"a"),
        lambda index: FtsQuery(index, "x"),
    ],
    ids=["put", "drop", "query"],
)
def test_index_slot_that_is_no_term_is_refused(build, index):
    with pytest.raises(TypeError, match="the index slot is a term"):
        build(index)


def test_unbound_index_reads_null_and_does_not_exist():
    assert nu.run(Notes.exists())[0] is False
    assert is_null(nu.run(Notes)[0])


def test_preset_binds_under_the_index_name(tmp_path):
    spec = nustd.fts.sqlite(Notes, tmp_path / "s.db")
    assert config(spec)["cls"] is FtsFabric
    assert config(spec)["tags"] == ("notes",)


def test_preset_carries_its_options(tmp_path):
    kwargs = config(nustd.fts.sqlite(Notes, tmp_path / "s.db"))["kwargs"]
    assert kwargs["backend"] is SQLiteBackend
    assert kwargs["options"] == {
        "path": tmp_path / "s.db",
        "synchronous": "NORMAL",
        "busy_timeout": 60.0,
        "snippet_tokens": 16,
    }
    spec = nustd.fts.sqlite(
        Notes, tmp_path / "s.db", synchronous="FULL", busy_timeout=5.0, snippet_tokens=8
    )
    options = config(spec)["kwargs"]["options"]
    assert (options["synchronous"], options["busy_timeout"], options["snippet_tokens"]) == (
        "FULL",
        5.0,
        8,
    )
    computed = nustd.fts.sqlite(Notes, nu.Str(str(tmp_path)) + "/t.db")
    assert config(computed)["kwargs"]["options"]["path"] == f"{tmp_path}/t.db"


# --- runs -------------------------------------------------------------------


def test_put_then_query(notes, run):
    run(notes(Notes.put(b"note-3", "Groceries for the week", b"/notes/3")))
    page = run(notes(Notes.query("groc")))
    assert page["cursor"] is None
    (hit,) = page["hits"]
    assert hit["id"] == b"note-3"
    assert hit["data"] == b"/notes/3"
    assert hit["snippet"][0] == ("Groceries", True)
    assert set(hit) == {"id", "data", "snippet"}


def test_data_left_out_is_empty(notes, run):
    run(notes(Notes.put(b"a", "plain")))
    (hit,) = run(notes(Notes.query("plain")))["hits"]
    assert hit["data"] == b""


def test_writes_in_one_program(notes, run):
    run(
        notes(
            nu.Sequential(
                Notes.put(b"a", "first apple"),
                Notes.put(b"b", "second apple"),
                Notes.drop(b"a"),
                Notes.put(b"b", "second apple", b"b2"),
            )
        )
    )
    (hit,) = run(notes(Notes.query("apple")))["hits"]
    assert (hit["id"], hit["data"]) == (b"b", b"b2")


def test_drop_yields_whether_there_was_a_doc(notes, run):
    run(notes(Notes.put(b"a", "x")))
    assert run(notes(Notes.drop(b"a"))) is True
    assert run(notes(Notes.drop(b"a"))) is False


def test_slots_take_terms(notes, run):
    term = nu.let(lambda i, t: Notes.put(i, t, i), i=b"t1", t="computed text")
    run(notes(term))
    query = nu.let(lambda q: Notes.query(q, limit=nu.Len([1])), q="comp")
    assert ids(run(notes(query))) == [b"t1"]


def test_pages_through_the_cursor(notes, run):
    run(notes(nu.Sequential(*(Notes.put(f"d{i}".encode(), f"page word {i}") for i in range(5)))))
    first = run(notes(Notes.query("page", limit=2)))
    second = run(notes(Notes.query("page", limit=2, after=first["cursor"])))
    third = run(notes(Notes.query("page", limit=2, after=second["cursor"])))
    seen = ids(first) + ids(second) + ids(third)
    assert sorted(seen) == sorted(f"d{i}".encode() for i in range(5))
    assert third["cursor"] is None


def test_exists_inside_the_binding(notes, run):
    assert run(notes(Notes.exists())) is True
    assert run(notes(Other.exists())) is False


def test_a_computed_name_reaches_the_same_index(tmp_path, run):
    path = tmp_path / "s.db"
    named = IndexRef(nu.Str("no") + "tes")
    run(nu.With(nustd.fts.sqlite(Notes, path), body=named.put(b"a", "named")))
    page = run(nu.With(nustd.fts.sqlite(Notes, path), body=Notes.query("named")))
    assert ids(page) == [b"a"]


def test_two_indexes_in_one_tree_do_not_meet(tmp_path, run):
    tree = nu.With(
        nustd.fts.sqlite(Notes, tmp_path / "notes.db"),
        nustd.fts.sqlite(Other, tmp_path / "other.db"),
        body=nu.Sequential(
            Notes.put(b"n", "shared word"),
            Other.put(b"o", "shared word"),
        ),
    )
    run(tree)
    both = nu.With(
        nustd.fts.sqlite(Notes, tmp_path / "notes.db"),
        nustd.fts.sqlite(Other, tmp_path / "other.db"),
        body=nu.Dict.of(notes=Notes.query("shared"), other=Other.query("shared")),
    )
    out = run(both)
    assert ids(out["notes"]) == [b"n"]
    assert ids(out["other"]) == [b"o"]


def test_unbound_index_raises_naming_the_preset(run):
    with pytest.raises(RuntimeError, match="no full text backend is bound"):
        run(Notes.query("x"))
