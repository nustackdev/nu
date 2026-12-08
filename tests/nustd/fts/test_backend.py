"""The SQLite FTS5 backend, plain Python: every call sync and through its async twin."""

from __future__ import annotations

import asyncio

import pytest

from nustd.fts import FtsBackend, FtsHit, FtsPage, SQLiteBackend


@pytest.fixture
def path(tmp_path):
    return tmp_path / "fts" / "index.db"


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


def ids(page):
    return [hit.id for hit in page.hits]


def doc(i):
    return f"doc{i}".encode()


def joined(hit):
    return "".join(text for text, _ in hit.snippet)


# --- put / query ------------------------------------------------------------


def test_is_an_fts_backend(backend):
    assert isinstance(backend, FtsBackend)


def test_put_then_query_finds_the_doc(call):
    call("put", b"note-3", "Groceries for the week", b"/notes/3")
    page = call("query", "groceries")
    assert isinstance(page, FtsPage)
    (hit,) = page.hits
    assert isinstance(hit, FtsHit)
    assert hit.id == b"note-3"
    assert hit.data == b"/notes/3"
    assert page.cursor is None


def test_snippet_pieces_mark_the_matched_words(call):
    call("put", b"a", "the quick brown fox")
    (hit,) = call("query", "qui").hits
    assert hit.snippet == (("the ", False), ("quick", True), (" brown fox", False))
    assert joined(hit) == "the quick brown fox"


def test_snippet_is_cut_to_its_tokens(path):
    backend = SQLiteBackend(path, snippet_tokens=3)
    backend.open()
    try:
        backend.put(b"a", "one two three four five six seven eight nine ten")
        (hit,) = backend.query("five").hits
        assert ("five", True) in hit.snippet
        assert len(joined(hit).replace("…", "").split()) == 3
    finally:
        backend.close()


def test_every_word_must_appear(call):
    call("put", b"a", "red apple")
    call("put", b"b", "green apple")
    assert sorted(ids(call("query", "apple"))) == [b"a", b"b"]
    assert ids(call("query", "apple red")) == [b"a"]
    assert ids(call("query", "apple blue")) == []


def test_each_word_is_a_prefix(call):
    call("put", b"a", "Groceries")
    for typed in ("g", "gr", "gro", "groc", "grocer", "groceries"):
        assert ids(call("query", typed)) == [b"a"], typed
    assert ids(call("query", "groceriesx")) == []


def test_case_and_diacritics_do_not_matter(call):
    call("put", b"a", "Café NAÏVE Ünïcödé")
    assert ids(call("query", "cafe naive unicode")) == [b"a"]
    assert ids(call("query", "CAFÉ")) == [b"a"]


def test_non_latin_words_are_found(call):
    call("put", b"a", "кот и собака")
    assert ids(call("query", "соб")) == [b"a"]  # noqa: RUF001


def test_better_match_ranks_first(call):
    call("put", b"once", "fox among many other words in a long sentence here")
    call("put", b"twice", "fox fox")
    assert ids(call("query", "fox")) == [b"twice", b"once"]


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
    call("put", b"a", "apple pie and text")
    page = call("query", q)
    assert ids(page) in ([b"a"], [])
    assert ids(call("query", "apple")) == [b"a"]


def test_operator_words_are_plain_words(call):
    call("put", b"a", "this AND that OR not")
    call("put", b"b", "this that")
    assert ids(call("query", "and")) == [b"a"]
    assert ids(call("query", "or not")) == [b"a"]


@pytest.mark.parametrize("q", ["", "   ", "!?", "--", "_"])
def test_query_without_words_is_an_empty_page(call, q):
    call("put", b"a", "anything")
    page = call("query", q)
    assert page.hits == ()
    assert page.cursor is None


def test_words_split_on_punctuation(call):
    call("put", b"a", "re-use the e-mail")
    assert ids(call("query", "email")) == []
    assert ids(call("query", "e-mail")) == [b"a"]
    assert ids(call("query", "mail,use")) == [b"a"]


# --- upsert, drop -------------------------------------------------------


def test_put_is_idempotent(call):
    for _ in range(3):
        call("put", b"a", "same text", b"p")
    (hit,) = call("query", "same").hits
    assert hit.data == b"p"


def test_put_again_replaces_text_and_data(call):
    call("put", b"a", "first words", b"old")
    call("put", b"a", "second words", b"new")
    assert ids(call("query", "first")) == []
    (hit,) = call("query", "second").hits
    assert hit.data == b"new"
    assert len(call("query", "words").hits) == 1


def test_data_left_out_is_empty(call):
    call("put", b"a", "no data")
    (hit,) = call("query", "data").hits
    assert hit.data == b""


def test_ids_and_data_are_bytes_as_given(call):
    call("put", b"\x00\xff", "binary id", b"\x01")
    call("put", bytearray(b"ba"), "from a bytearray")
    (hit,) = call("query", "binary").hits
    assert hit.id == b"\x00\xff"
    assert hit.data == b"\x01"
    assert ids(call("query", "bytearray")) == [b"ba"]


def test_drop_removes_and_says_whether_there_was_one(call):
    call("put", b"a", "gone soon")
    call("put", b"b", "stays soon")
    assert call("drop", b"a") is True
    assert call("drop", b"a") is False
    assert ids(call("query", "soon")) == [b"b"]


def test_drop_then_put_again_finds_it(call):
    call("put", b"a", "back again")
    call("drop", b"a")
    call("put", b"a", "back again", b"a2")
    (hit,) = call("query", "back").hits
    assert hit.data == b"a2"


def test_mark_characters_in_text_do_not_break_snippets(call):
    call("put", b"a", "left\x02inner\x03right")
    (hit,) = call("query", "inner").hits
    assert ("inner", True) in hit.snippet
    assert joined(hit) == "left inner right"


# --- pages ------------------------------------------------------------------


def test_pages_cover_every_hit_once(call):
    for i in range(25):
        call("put", doc(i), f"common word number {i}")
    seen, cursor, sizes = [], 0, []
    while cursor is not None:
        page = call("query", "common", limit=10, after=cursor)
        sizes.append(len(page.hits))
        seen += ids(page)
        cursor = page.cursor
    assert sizes == [10, 10, 5]
    assert sorted(seen) == sorted(doc(i) for i in range(25))


def test_exact_multiple_of_the_limit_ends_without_an_empty_page(call):
    for i in range(4):
        call("put", doc(i), "even")
    first = call("query", "even", limit=2)
    second = call("query", "even", limit=2, after=first.cursor)
    assert len(first.hits) == len(second.hits) == 2
    assert second.cursor is None


def test_the_cursor_is_the_next_pages_place(call):
    for i in range(5):
        call("put", doc(i), "place")
    first = call("query", "place", limit=2)
    assert first.cursor == 2
    assert call("query", "place", limit=2, after=first.cursor).cursor == 4
    assert call("query", "place", limit=2, after=0).hits == first.hits


def test_a_caller_that_drops_what_it_paged_past_lowers_the_cursor(call):
    for i in range(6):
        call("put", doc(i), "same same")
    first = call("query", "same", limit=3)
    for id_ in ids(first):
        call("drop", id_)
    second = call("query", "same", limit=3, after=first.cursor - len(first.hits))
    assert sorted(ids(first) + ids(second)) == sorted(doc(i) for i in range(6))


def test_pages_hold_together_while_scores_move(call):
    # bm25 hangs on the whole index: drops between pages move every score.
    # Paging by place, with the cursor lowered by what was dropped, still
    # reaches every live doc.
    for i in range(60):
        call("put", doc(i), "apple " + "filler " * (i % 7))
    live = {doc(i) for i in range(60)}
    first = call("query", "apple", limit=10)
    for id_ in ids(first)[:5]:
        call("drop", id_)
        live.discard(id_)
    seen, cursor = set(ids(first)[5:]), first.cursor - 5
    while cursor is not None:
        page = call("query", "apple", limit=10, after=cursor)
        seen |= set(ids(page))
        cursor = page.cursor
    assert seen == live


@pytest.mark.parametrize("bad", [None, "", "3", 1.5, -1, True])
def test_a_cursor_that_was_not_given_is_refused(call, bad):
    call("put", b"a", "word")
    with pytest.raises(ValueError, match="a page's cursor"):
        call("query", "word", after=bad)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "3"])
def test_limit_is_a_positive_int(call, bad):
    with pytest.raises(ValueError, match="limit"):
        call("query", "word", limit=bad)


# --- checks -----------------------------------------------------------------


@pytest.mark.parametrize("bad", ["abc", 3, None, ("a",)])
def test_an_id_or_data_that_is_not_bytes_is_refused(call, bad):
    with pytest.raises(TypeError, match="id is bytes"):
        call("put", bad, "text")
    with pytest.raises(TypeError, match="data is bytes"):
        call("put", b"a", "text", bad)
    with pytest.raises(TypeError, match="id is bytes"):
        call("drop", bad)


def test_an_empty_id_is_refused(call):
    with pytest.raises(ValueError, match="id is not empty"):
        call("put", b"", "text")


@pytest.mark.parametrize("bad", [None, 3, b"bytes"])
def test_text_is_a_str(call, bad):
    with pytest.raises(TypeError, match="text is a str"):
        call("put", b"a", bad)


def test_query_is_a_str(call):
    with pytest.raises(TypeError, match="query is a str"):
        call("query", None)


@pytest.mark.parametrize("bad", [0, 65])
def test_snippet_tokens_range(path, bad):
    with pytest.raises(ValueError, match="snippet_tokens"):
        SQLiteBackend(path, snippet_tokens=bad)


# --- open / close -----------------------------------------------------------


def test_closed_backend_refuses_calls(path):
    backend = SQLiteBackend(path)
    with pytest.raises(RuntimeError, match="not open"):
        backend.query("x")
    backend.open()
    backend.close()
    with pytest.raises(RuntimeError, match="not open"):
        backend.put(b"a", "x")
    backend.close()  # a second close is a no-op


def test_docs_outlive_the_backend(path):
    first = SQLiteBackend(path)
    first.open()
    first.put(b"a", "kept on disk")
    first.close()
    second = SQLiteBackend(path)
    second.open()
    try:
        assert ids(second.query("kept")) == [b"a"]
    finally:
        second.close()


def test_two_backends_on_one_file_see_each_other(path):
    one, two = SQLiteBackend(path), SQLiteBackend(path)
    one.open()
    two.open()
    try:
        one.put(b"a", "written by one")
        assert ids(two.query("one")) == [b"a"]
        two.drop(b"a")
        assert ids(one.query("one")) == []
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
        await asyncio.gather(*(backend.aput(doc(i), f"parallel {i}") for i in range(20)))
        return await backend.aquery("parallel", limit=50)

    page = asyncio.run(main())
    assert sorted(ids(page)) == sorted(doc(i) for i in range(20))
