"""The IndexRef surface and every search term run under nu.run and nu.arun."""

from __future__ import annotations

import asyncio

import pytest
from _support.brackets import config

import nu
import nustd
from nu.lang.null import is_null
from nustd.search import (
    IndexRef,
    SearchDrop,
    SearchFabric,
    SearchPut,
    SearchQuery,
    SQLiteBackend,
)
from nustd.search.index import checked_name, index_name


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
    path = tmp_path / "search.db"
    return lambda body: nu.With(nustd.search.sqlite(Notes, path), body=body)


def logicals(page):
    return [hit["logical"] for hit in page["hits"]]


# --- surface ----------------------------------------------------------------


def test_registered_as_a_lazy_fabric():
    assert "search" in dir(nustd)
    assert nustd.search.IndexRef is IndexRef
    assert set(nustd.search.__all__) <= set(dir(nustd.search))


def test_is_a_fabric_ref_over_the_search_fabric():
    assert isinstance(Notes, nu.context.FabricRef)
    assert IndexRef.fabric is SearchFabric


def test_name_is_the_name_child():
    assert Notes.name is nu.tree.children(Notes)[1]
    assert nu.run(Notes.name)[0] == "notes"


@pytest.mark.parametrize("bad", ["", None, 42, IndexRef])
def test_name_that_is_no_non_empty_str_is_refused_when_read(bad, run):
    index = IndexRef(bad)
    with pytest.raises(TypeError, match="non-empty str"):
        run(index)


def test_index_name_takes_a_ref_or_its_name():
    assert index_name(Notes) is Notes.name
    assert index_name("notes") == "notes"
    assert checked_name("notes") == "notes"
    with pytest.raises(TypeError, match="non-empty str"):
        checked_name("")


def test_methods_build_the_matching_atoms():
    assert isinstance(Notes.put(("a",), ("a",), "x"), SearchPut)
    assert isinstance(Notes.drop(("a",)), SearchDrop)
    assert isinstance(Notes.query("x"), SearchQuery)
    assert Notes.query("x")._children[0] is Notes


def test_kinds():
    assert isinstance(Notes.put(("a",), ("a",), "x"), nu.Command)
    assert isinstance(Notes.drop(("a",)), nu.ScalarAction)
    assert isinstance(Notes.query("x"), nu.ScalarQuery)


@pytest.mark.parametrize("index", [IndexRef, "notes", None], ids=["class", "name", "none"])
@pytest.mark.parametrize(
    "build",
    [
        lambda index: SearchPut(index, ("a",), ("a",), "x"),
        lambda index: SearchDrop(index, ("a",)),
        lambda index: SearchQuery(index, "x"),
    ],
    ids=["put", "drop", "query"],
)
def test_index_slot_that_is_no_term_is_refused(build, index):
    with pytest.raises(TypeError, match="the index slot is a term"):
        build(index)


def test_unbound_index_reads_null_and_does_not_exist():
    assert nu.run(Notes.exists())[0] is False
    assert is_null(nu.run(Notes)[0])


@pytest.mark.parametrize("index", [Notes, "notes"], ids=["ref", "name"])
def test_preset_binds_under_the_index_name(index, tmp_path):
    spec = nustd.search.sqlite(index, tmp_path / "s.db")
    assert config(spec)["cls"] is SearchFabric
    assert config(spec)["tags"] == ("notes",)


def test_preset_carries_its_options(tmp_path):
    kwargs = config(nustd.search.sqlite(Notes, tmp_path / "s.db"))["kwargs"]
    assert kwargs["backend"] is SQLiteBackend
    assert kwargs["options"] == {
        "path": tmp_path / "s.db",
        "synchronous": "NORMAL",
        "busy_timeout": 60.0,
        "snippet_tokens": 16,
    }
    spec = nustd.search.sqlite(
        Notes, tmp_path / "s.db", synchronous="FULL", busy_timeout=5.0, snippet_tokens=8
    )
    options = config(spec)["kwargs"]["options"]
    assert (options["synchronous"], options["busy_timeout"], options["snippet_tokens"]) == (
        "FULL",
        5.0,
        8,
    )


@pytest.mark.parametrize("bad", ["", None, IndexRef])
def test_preset_refuses_what_is_no_index_when_it_opens(bad, tmp_path, run):
    spec = nustd.search.sqlite(bad, tmp_path / "s.db")
    with pytest.raises(TypeError, match="non-empty str"):
        run(nu.With(spec, body=nu.Noop()))


def test_preset_takes_its_name_and_file_as_terms(tmp_path, run):
    def bound(body):
        return nu.let(
            lambda name, path: nu.With(nustd.search.sqlite(name, path), body=body),
            name=nu.Str("no") + "tes",
            path=nu.Str(str(tmp_path)) + "/computed.db",
        )

    run(bound(Notes.put(("n", 1), ("n", 1), "computed binding")))
    assert logicals(run(bound(Notes.query("comp")))) == [("n", 1)]
    assert (tmp_path / "computed.db").exists()


def test_query_after_none_is_the_first_page(notes, run):
    run(notes(Notes.put(("n", 1), ("n", 1), "first page")))
    assert logicals(run(notes(Notes.query("first", after=None)))) == [("n", 1)]


# --- runs -------------------------------------------------------------------


def test_put_then_query(notes, run):
    run(notes(Notes.put(("notes", 3), ("notes", "i", 3), "Groceries for the week")))
    page = run(notes(Notes.query("groc")))
    assert page["cursor"] is None
    (hit,) = page["hits"]
    assert hit["logical"] == ("notes", 3)
    assert hit["physical"] == ("notes", "i", 3)
    assert hit["snippet"][0] == ("Groceries", True)
    assert set(hit) == {"logical", "physical", "snippet"}


def test_writes_in_one_program(notes, run):
    run(
        notes(
            nu.Sequential(
                Notes.put(("a",), ("a",), "first apple"),
                Notes.put(("b",), ("b",), "second apple"),
                Notes.drop(("a",)),
                Notes.put(("b",), ("b2",), "second apple"),
            )
        )
    )
    (hit,) = run(notes(Notes.query("apple")))["hits"]
    assert (hit["logical"], hit["physical"]) == (("b",), ("b2",))


def test_drop_yields_whether_there_was_a_doc(notes, run):
    run(notes(Notes.put(("a",), ("a",), "x")))
    assert run(notes(Notes.drop(("a",)))) is True
    assert run(notes(Notes.drop(("a",)))) is False


def test_slots_take_terms(notes, run):
    term = nu.let(lambda p, t: Notes.put(p, p, t), p=("t", 1), t="computed text")
    run(notes(term))
    query = nu.let(lambda q: Notes.query(q, limit=nu.Len([1])), q="comp")
    assert logicals(run(notes(query))) == [("t", 1)]


def test_pages_through_the_cursor(notes, run):
    run(notes(nu.Sequential(*(Notes.put(("d", i), ("d", i), f"page word {i}") for i in range(5)))))
    first = run(notes(Notes.query("page", limit=2)))
    second = run(notes(Notes.query("page", limit=2, after=first["cursor"])))
    third = run(notes(Notes.query("page", limit=2, after=second["cursor"])))
    seen = logicals(first) + logicals(second) + logicals(third)
    assert sorted(seen) == [("d", i) for i in range(5)]
    assert third["cursor"] is None


def test_exists_inside_the_binding(notes, run):
    assert run(notes(Notes.exists())) is True
    assert run(notes(Other.exists())) is False


def test_a_str_name_reaches_the_same_index(tmp_path, run):
    path = tmp_path / "s.db"
    run(nu.With(nustd.search.sqlite("notes", path), body=Notes.put(("a",), ("a",), "named")))
    page = run(nu.With(nustd.search.sqlite(Notes, path), body=Notes.query("named")))
    assert logicals(page) == [("a",)]


def test_two_indexes_in_one_tree_do_not_meet(tmp_path, run):
    tree = nu.With(
        nustd.search.sqlite(Notes, tmp_path / "notes.db"),
        nustd.search.sqlite(Other, tmp_path / "other.db"),
        body=nu.Sequential(
            Notes.put(("n",), ("n",), "shared word"),
            Other.put(("o",), ("o",), "shared word"),
        ),
    )
    run(tree)
    both = nu.With(
        nustd.search.sqlite(Notes, tmp_path / "notes.db"),
        nustd.search.sqlite(Other, tmp_path / "other.db"),
        body=nu.Dict.of(notes=Notes.query("shared"), other=Other.query("shared")),
    )
    out = run(both)
    assert logicals(out["notes"]) == [("n",)]
    assert logicals(out["other"]) == [("o",)]


def test_unbound_index_raises_naming_the_preset(run):
    with pytest.raises(RuntimeError, match="no search backend is bound"):
        run(Notes.query("x"))
