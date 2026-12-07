"""The SQLite FTS5 backend, plain Python: every call sync and through its async twin."""

from __future__ import annotations

import asyncio

import pytest

from nustd.search import SearchBackend, SearchHit, SearchPage, SQLiteBackend
from nustd.search._base import check_path, dump_path, load_path


@pytest.fixture
def path(tmp_path):
    return tmp_path / "search" / "index.db"


@pytest.fixture
def backend(path):
    backend = SQLiteBackend(path)
    backend.open()
    yield backend
    backend.close()


@pytest.fixture(params=["sync", "async"])
def call(request, backend):
    """``call(name, *args, **kwargs)``: the backend's sync call, or its async twin run to the end."""

    def go(name, *args, **kwargs):
        if request.param == "sync":
            return getattr(backend, name)(*args, **kwargs)
        return asyncio.run(getattr(backend, f"a{name}")(*args, **kwargs))

    return go


def logicals(page):
    return [hit.logical for hit in page.hits]


def joined(hit):
    return "".join(text for text, _ in hit.snippet)


# --- put / query ------------------------------------------------------------


def test_is_a_search_backend(backend):
    assert isinstance(backend, SearchBackend)


def test_put_then_query_finds_the_doc(call):
    call("put", ("notes", 3, "title"), ("notes", "items", 3, "title"), "Groceries for the week")
    page = call("query", "groceries")
    assert isinstance(page, SearchPage)
    (hit,) = page.hits
    assert isinstance(hit, SearchHit)
    assert hit.logical == ("notes", 3, "title")
    assert hit.physical == ("notes", "items", 3, "title")
    assert page.cursor is None


def test_snippet_pieces_mark_the_matched_words(call):
    call("put", ("a",), ("a",), "the quick brown fox")
    (hit,) = call("query", "qui").hits
    assert hit.snippet == (("the ", False), ("quick", True), (" brown fox", False))
    assert joined(hit) == "the quick brown fox"


def test_snippet_is_cut_to_its_tokens(path):
    backend = SQLiteBackend(path, snippet_tokens=3)
    backend.open()
    try:
        backend.put(("a",), ("a",), "one two three four five six seven eight nine ten")
        (hit,) = backend.query("five").hits
        assert ("five", True) in hit.snippet
        assert len(joined(hit).replace("…", "").split()) == 3
    finally:
        backend.close()


def test_every_word_must_appear(call):
    call("put", ("a",), ("a",), "red apple")
    call("put", ("b",), ("b",), "green apple")
    assert sorted(logicals(call("query", "apple"))) == [("a",), ("b",)]
    assert logicals(call("query", "apple red")) == [("a",)]
    assert logicals(call("query", "apple blue")) == []


def test_each_word_is_a_prefix(call):
    call("put", ("a",), ("a",), "Groceries")
    for typed in ("g", "gr", "gro", "groc", "grocer", "groceries"):
        assert logicals(call("query", typed)) == [("a",)], typed
    assert logicals(call("query", "groceriesx")) == []


def test_case_and_diacritics_do_not_matter(call):
    call("put", ("a",), ("a",), "Café NAÏVE Ünïcödé")
    assert logicals(call("query", "cafe naive unicode")) == [("a",)]
    assert logicals(call("query", "CAFÉ")) == [("a",)]


def test_non_latin_words_are_found(call):
    call("put", ("a",), ("a",), "кот и собака")
    assert logicals(call("query", "соб")) == [("a",)]  # noqa: RUF001


def test_better_match_ranks_first(call):
    call("put", ("once",), ("once",), "fox among many other words in a long sentence here")
    call("put", ("twice",), ("twice",), "fox fox")
    assert logicals(call("query", "fox")) == [("twice",), ("once",)]


@pytest.mark.parametrize(
    "q",
    [
        'apple"',
        '"',
        "apple AND",
        "OR apple",
        "NOT",
        "NEAR(apple",
        "apple*",
        "*",
        "^apple",
        "text:apple",
        "apple - ",
        "(apple",
        "apple)",
        "{text}: apple",
        "apple + pie",
        "'; DROP TABLE docs; --",
    ],
)
def test_query_syntax_is_never_read(call, q):
    call("put", ("a",), ("a",), "apple pie and text")
    page = call("query", q)
    assert logicals(page) in ([("a",)], [])
    assert logicals(call("query", "apple")) == [("a",)]


def test_operator_words_are_plain_words(call):
    call("put", ("a",), ("a",), "this AND that OR not")
    call("put", ("b",), ("b",), "this that")
    assert logicals(call("query", "and")) == [("a",)]
    assert logicals(call("query", "or not")) == [("a",)]


@pytest.mark.parametrize("q", ["", "   ", "!?", "--", "_"])
def test_query_without_words_is_an_empty_page(call, q):
    call("put", ("a",), ("a",), "anything")
    page = call("query", q)
    assert page.hits == ()
    assert page.cursor is None


def test_words_split_on_punctuation(call):
    call("put", ("a",), ("a",), "re-use the e-mail")
    assert logicals(call("query", "email")) == []
    assert logicals(call("query", "e-mail")) == [("a",)]
    assert logicals(call("query", "mail,use")) == [("a",)]


# --- upsert, drop -------------------------------------------------------


def test_put_is_idempotent(call):
    for _ in range(3):
        call("put", ("a",), ("p",), "same text")
    (hit,) = call("query", "same").hits
    assert hit.physical == ("p",)


def test_put_again_replaces_text_and_physical(call):
    call("put", ("a",), ("old",), "first words")
    call("put", ("a",), ("new",), "second words")
    assert logicals(call("query", "first")) == []
    (hit,) = call("query", "second").hits
    assert hit.physical == ("new",)
    assert len(call("query", "words").hits) == 1


def test_int_and_str_segments_are_two_ids(call):
    call("put", ("n", 1), ("n", 1), "the int one")
    call("put", ("n", "1"), ("n", "1"), "the str one")
    assert sorted(logicals(call("query", "one")), key=repr) == [("n", "1"), ("n", 1)]
    assert logicals(call("query", "int")) == [("n", 1)]
    assert logicals(call("query", "str")) == [("n", "1")]


def test_a_list_path_is_the_tuple_path(call):
    call("put", ["a", 1], ["p"], "listed")
    call("put", ("a", 1), ("p",), "listed")
    (hit,) = call("query", "listed").hits
    assert hit.logical == ("a", 1)


def test_drop_removes_and_says_whether_there_was_one(call):
    call("put", ("a",), ("a",), "gone soon")
    call("put", ("b",), ("b",), "stays soon")
    assert call("drop", ("a",)) is True
    assert call("drop", ("a",)) is False
    assert logicals(call("query", "soon")) == [("b",)]


def test_drop_then_put_again_finds_it(call):
    call("put", ("a",), ("a",), "back again")
    call("drop", ("a",))
    call("put", ("a",), ("a2",), "back again")
    (hit,) = call("query", "back").hits
    assert hit.physical == ("a2",)


def test_mark_characters_in_text_do_not_break_snippets(call):
    call("put", ("a",), ("a",), "left\x02inner\x03right")
    (hit,) = call("query", "inner").hits
    assert ("inner", True) in hit.snippet
    assert joined(hit) == "left inner right"


# --- pages ------------------------------------------------------------------


def test_pages_cover_every_hit_once(call):
    for i in range(25):
        call("put", ("doc", i), ("doc", i), f"common word number {i}")
    seen, cursor, sizes = [], None, []
    while True:
        page = call("query", "common", limit=10, after=cursor)
        sizes.append(len(page.hits))
        seen += logicals(page)
        cursor = page.cursor
        if cursor is None:
            break
    assert sizes == [10, 10, 5]
    assert sorted(seen) == [("doc", i) for i in range(25)]


def test_exact_multiple_of_the_limit_ends_without_an_empty_page(call):
    for i in range(4):
        call("put", ("doc", i), ("doc", i), "even")
    first = call("query", "even", limit=2)
    second = call("query", "even", limit=2, after=first.cursor)
    assert len(first.hits) == len(second.hits) == 2
    assert second.cursor is None


def test_the_cursor_is_the_next_pages_place(call):
    for i in range(5):
        call("put", ("doc", i), ("doc", i), "place")
    first = call("query", "place", limit=2)
    assert first.cursor == 2
    assert call("query", "place", limit=2, after=first.cursor).cursor == 4
    assert call("query", "place", limit=2, after=0).hits == first.hits


def test_a_caller_that_drops_what_it_paged_past_lowers_the_cursor(call):
    for i in range(6):
        call("put", ("doc", i), ("doc", i), "same same")
    first = call("query", "same", limit=3)
    for logical in logicals(first):
        call("drop", logical)
    second = call("query", "same", limit=3, after=first.cursor - len(first.hits))
    assert sorted(logicals(first) + logicals(second)) == [("doc", i) for i in range(6)]


def test_pages_hold_together_while_scores_move(call):
    # bm25 hangs on the whole index: drops between pages move every score.
    # Paging by place, with the cursor lowered by what was dropped, still
    # reaches every live doc.
    for i in range(60):
        call("put", ("doc", i), ("doc", i), "apple " + "filler " * (i % 7))
    live = {("doc", i) for i in range(60)}
    first = call("query", "apple", limit=10)
    for logical in logicals(first)[:5]:
        call("drop", logical)
        live.discard(logical)
    seen, cursor = set(logicals(first)[5:]), first.cursor - 5
    while cursor is not None:
        page = call("query", "apple", limit=10, after=cursor)
        seen |= set(logicals(page))
        cursor = page.cursor
    assert seen == live


@pytest.mark.parametrize("bad", ["", "3", 1.5, -1, True])
def test_a_cursor_that_was_not_given_is_refused(call, bad):
    call("put", ("a",), ("a",), "word")
    with pytest.raises(ValueError, match="a page's cursor"):
        call("query", "word", after=bad)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "3"])
def test_limit_is_a_positive_int(call, bad):
    with pytest.raises(ValueError, match="limit"):
        call("query", "word", limit=bad)


# --- checks -----------------------------------------------------------------


@pytest.mark.parametrize(
    "bad", ["abc", b"abc", 3, None, {"a": 1}, ("a", 1.5), ("a", True), ("a", None)]
)
def test_a_path_that_is_no_tuple_of_str_and_int_is_refused(call, bad):
    with pytest.raises(TypeError, match="path"):
        call("put", bad, ("p",), "text")
    with pytest.raises(TypeError, match="path"):
        call("put", ("l",), bad, "text")
    with pytest.raises(TypeError, match="path"):
        call("drop", bad)


def test_an_empty_path_is_refused(call):
    with pytest.raises(ValueError, match="at least one segment"):
        call("put", (), ("p",), "text")


@pytest.mark.parametrize("bad", [None, 3, b"bytes"])
def test_text_is_a_str(call, bad):
    with pytest.raises(TypeError, match="text is a str"):
        call("put", ("a",), ("a",), bad)


def test_query_is_a_str(call):
    with pytest.raises(TypeError, match="query is a str"):
        call("query", None)


@pytest.mark.parametrize("bad", [0, 65])
def test_snippet_tokens_range(path, bad):
    with pytest.raises(ValueError, match="snippet_tokens"):
        SQLiteBackend(path, snippet_tokens=bad)


def test_paths_dump_stably():
    assert dump_path(("a", 1, "d")) == '["a",1,"d"]'
    assert dump_path(["a", 1]) == dump_path(("a", 1))
    assert dump_path(("1",)) != dump_path((1,))
    assert load_path(dump_path(("кот", 0, "x y"))) == ("кот", 0, "x y")
    assert check_path(["a"]) == ("a",)


# --- open / close -----------------------------------------------------------


def test_closed_backend_refuses_calls(path):
    backend = SQLiteBackend(path)
    with pytest.raises(RuntimeError, match="not open"):
        backend.query("x")
    backend.open()
    backend.close()
    with pytest.raises(RuntimeError, match="not open"):
        backend.put(("a",), ("a",), "x")
    backend.close()  # a second close is a no-op


def test_docs_outlive_the_backend(path):
    first = SQLiteBackend(path)
    first.open()
    first.put(("a",), ("a",), "kept on disk")
    first.close()
    second = SQLiteBackend(path)
    second.open()
    try:
        assert logicals(second.query("kept")) == [("a",)]
    finally:
        second.close()


def test_two_backends_on_one_file_see_each_other(path):
    one, two = SQLiteBackend(path), SQLiteBackend(path)
    one.open()
    two.open()
    try:
        one.put(("a",), ("a",), "written by one")
        assert logicals(two.query("one")) == [("a",)]
        two.drop(("a",))
        assert logicals(one.query("one")) == []
    finally:
        one.close()
        two.close()


def test_file_is_in_wal_mode(backend, path):
    import sqlite3

    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        conn.close()


def test_async_twins_run_side_by_side(backend):
    async def main():
        await asyncio.gather(
            *(backend.aput(("doc", i), ("doc", i), f"parallel {i}") for i in range(20))
        )
        return await backend.aquery("parallel", limit=50)

    page = asyncio.run(main())
    assert sorted(logicals(page)) == [("doc", i) for i in range(20)]
