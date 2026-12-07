"""The search interactions: put a doc, drop it, query a ranked page.

Slot 0 of every atom is the index: an ``IndexRef`` yielding the
``SearchFabric`` bound under the index's name. Everything else is a child,
so a path, a text or a query can come from any term.

=============  ===================================  ============  =======
atom           slots                                sort          mutates
=============  ===================================  ============  =======
SearchPut      (index, logical, physical, text)     Command       {0}
SearchDrop     (index, logical)                     ScalarAction  {0}
SearchQuery    (index, q, limit, after)             ScalarQuery   -
=============  ===================================  ============  =======

A doc is ``(logical, physical, text)``: ``logical`` is its id, ``physical``
a pointer it carries back with every hit. Paths are tuples of ``str`` and
``int`` segments.

A sync run calls the backend's sync methods, an async run its async twins, so
no search call blocks the event loop.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import UNSET, Command, Nu, ScalarAction, ScalarQuery, Unset
from nu.lang.null import is_null

from ._base import DEFAULT_LIMIT
from .fabric import SearchFabric


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import IntArg, NoneArg, StrArg
    from nu.lang.runtime import Runtime

    from .protocol import SearchBackend


__all__ = ["SearchDrop", "SearchPut", "SearchQuery"]


# --- child helpers ----------------------------------------------------------


def _index_node(index: object) -> Nu:
    """The index slot, a term such as an ``IndexRef``; anything else is refused."""
    if not isinstance(index, Nu):
        msg = (
            f"the index slot is a term, such as an IndexRef, got {index!r}: "
            "build search terms from the index, as index.query(q)"
        )
        raise TypeError(msg)
    return index


def _backend(value: object) -> SearchBackend:
    """The open backend behind the index slot's value; NULL means nothing was bound."""
    if is_null(value) or value is None:
        hint = f" for {value.hint}" if is_null(value) and value.hint else ""
        msg = (
            f"no search backend is bound{hint}: wrap the tree in "
            "nu.With(nustd.search.sqlite(index, path), body=...)"
        )
        raise RuntimeError(msg)
    if not isinstance(value, SearchFabric):
        raise TypeError(f"the index slot yielded {type(value).__name__}, not a SearchFabric")
    return value.backend


def _optional(value: object) -> object:
    """A child that may be left out: NULL reads as None."""
    return None if is_null(value) else value


# --- write ------------------------------------------------------------------


class SearchPut(Command):
    r"""Stores a doc under its logical path, replacing the one there.

    Args:
        index: the index slot, an ``IndexRef``.
        logical: the doc's id, a path.
        physical: the pointer the doc carries back with every hit, a path.
        text: the text to find it by.

    Notes:
        - Idempotent: putting the doc already there changes nothing, so a
          put can safely run twice.
        - Putting under a logical path already held replaces its text and
          its physical pointer.

    Example:
        Notes.put(("notes", 3, "title"), ("notes", "\ue001items", 3, "title"), "Groceries")
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, index: object, logical: object, physical: object, text: StrArg) -> None:
        super().__init__(_index_node(index), logical, physical, text)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, logical, physical, text = children

        def thunk(rt: Runtime) -> None:
            _backend(index(rt)).put(logical(rt), physical(rt), text(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, logical, physical, text = children

        async def athunk(rt: Runtime) -> None:
            backend = _backend(await index(rt))
            await backend.aput(await logical(rt), await physical(rt), await text(rt))

        return athunk


class SearchDrop(ScalarAction):
    """Removes the doc under a logical path.

    Args:
        index: the index slot, an ``IndexRef``.
        logical: the doc's id, a path.

    Notes:
        - A path with no doc is a no-op, so a drop can safely run twice.

    Yields:
        Whether there was a doc to drop, a ``bool``.

    Example:
        Notes.drop(("notes", 3, "title"))
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, index: object, logical: object) -> None:
        super().__init__(_index_node(index), logical)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, logical = children

        def thunk(rt: Runtime) -> bool:
            return _backend(index(rt)).drop(logical(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, logical = children

        async def athunk(rt: Runtime) -> bool:
            backend = _backend(await index(rt))
            return await backend.adrop(await logical(rt))

        return athunk


# --- read -------------------------------------------------------------------


class SearchQuery(ScalarQuery):
    """A ranked page of the docs holding every word of a query.

    Args:
        index: the index slot, an ``IndexRef``.
        q: the words a person typed. Never query syntax: punctuation only
            splits words, every word must appear, each as a prefix, so a
            query typed half way already finds.
        limit: the most hits on the page, 1 or more.
        after: the ``cursor`` of the page before; left out, or None, for
            the first page.

    Notes:
        - The cursor is the next page's place in the ranking, a count of
          hits. A put or drop between two pages shifts the ranking, so a
          page may repeat a hit or miss one.
        - Hits are what the index holds, unchecked: a doc whose source is
          gone stays until it is dropped.

    Yields:
        A dict: ``hits``, a list of ``{logical, physical, snippet}``, best
        first, and ``cursor``, an ``int``, None on the last page. ``snippet`` is
        ``(text, matched)`` pieces that join to the best stretch of the
        doc's text, ``matched`` marking the words the query hit.

    Example:
        Notes.query("groc", limit=10)
    """

    def __init__(
        self,
        index: object,
        q: StrArg,
        limit: IntArg = DEFAULT_LIMIT,
        after: IntArg | NoneArg | Unset = UNSET,
    ) -> None:
        super().__init__(_index_node(index), q, limit, 0 if after is UNSET else after)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, q, limit, after = children

        def thunk(rt: Runtime) -> dict[str, object]:
            backend = _backend(index(rt))
            page = backend.query(q(rt), limit=limit(rt), after=_optional(after(rt)))  # type: ignore[arg-type]
            return page.to_dict()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, q, limit, after = children

        async def athunk(rt: Runtime) -> dict[str, object]:
            backend = _backend(await index(rt))
            page = await backend.aquery(
                await q(rt),
                limit=await limit(rt),
                after=_optional(await after(rt)),  # type: ignore[arg-type]
            )
            return page.to_dict()

        return athunk
