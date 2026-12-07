"""The fts interactions: put a doc, drop it, query a ranked page.

Slot 0 of every atom is the index: an ``IndexRef`` yielding the
``FtsFabric`` bound under the index's name. Everything else is a child, so
an id, a text or a query can come from any term. A slot that is left out
is not in the tree at all.

=========  ==========================  ============  =======
atom       slots                       sort          mutates
=========  ==========================  ============  =======
FtsPut     (index, id, text[, data])   Command       {0}
FtsDrop    (index, id)                 ScalarAction  {0}
FtsQuery   (index, q, limit[, after])  ScalarQuery   -
=========  ==========================  ============  =======

A doc is ``(id, text, data)``: ``id`` is its key, ``data`` what it carries
back with every hit, both ``bytes``.

A sync run calls the backend's sync methods, an async run its async twins, so
no fts call blocks the event loop.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import Command, Nu, ScalarAction, ScalarQuery
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET

from ._base import DEFAULT_LIMIT
from .fabric import FtsFabric


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import BytesArg, IntArg, StrArg
    from nu.lang.runtime import Runtime
    from nu.lang.sentinels import Unset

    from .protocol import FtsBackend


__all__ = ["FtsDrop", "FtsPut", "FtsQuery"]


# --- child helpers ----------------------------------------------------------


def _index_node(index: object) -> Nu:
    """The index slot, a term such as an ``IndexRef``; anything else is refused."""
    if not isinstance(index, Nu):
        msg = (
            f"the index slot is a term, such as an IndexRef, got {index!r}: "
            "build fts terms from the index, as index.query(q)"
        )
        raise TypeError(msg)
    return index


def _backend(value: object) -> FtsBackend:
    """The open backend behind the index slot's value; NULL means nothing was bound."""
    if is_null(value) or value is None:
        hint = f" for {value.hint}" if is_null(value) and value.hint else ""
        msg = (
            f"no full text backend is bound{hint}: wrap the tree in "
            "nu.With(nustd.fts.sqlite(index, path), body=...)"
        )
        raise RuntimeError(msg)
    if not isinstance(value, FtsFabric):
        raise TypeError(f"the index slot yielded {type(value).__name__}, not an FtsFabric")
    return value.backend


# --- write ------------------------------------------------------------------


class FtsPut(Command):
    """Stores a doc under its id, replacing the one there.

    Args:
        index: the index slot, an ``IndexRef``.
        id: the doc's id, ``bytes``.
        text: the text to find it by.
        data: what the doc carries back with every hit, ``bytes``. Left out,
            empty.

    Notes:
        - Idempotent: putting the doc already there changes nothing, so a
          put can safely run twice.
        - Putting under an id already held replaces its text and its data.

    Example:
        Notes.put(b"note-3", "Groceries", b"/notes/3")
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self,
        index: object,
        id: BytesArg,
        text: StrArg,
        data: BytesArg | Unset = UNSET,
    ) -> None:
        rest = () if data is UNSET else (data,)
        super().__init__(_index_node(index), id, text, *rest)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, id_of, text, *rest = children

        def thunk(rt: Runtime) -> None:
            data = rest[0](rt) if rest else b""
            _backend(index(rt)).put(id_of(rt), text(rt), data)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, id_of, text, *rest = children

        async def athunk(rt: Runtime) -> None:
            backend = _backend(await index(rt))
            data = await rest[0](rt) if rest else b""
            await backend.aput(await id_of(rt), await text(rt), data)

        return athunk


class FtsDrop(ScalarAction):
    """Removes the doc under an id.

    Args:
        index: the index slot, an ``IndexRef``.
        id: the doc's id, ``bytes``.

    Notes:
        - An id with no doc is a no-op, so a drop can safely run twice.

    Yields:
        Whether there was a doc to drop, a ``bool``.

    Example:
        Notes.drop(b"note-3")
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, index: object, id: BytesArg) -> None:
        super().__init__(_index_node(index), id)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, id_of = children

        def thunk(rt: Runtime) -> bool:
            return _backend(index(rt)).drop(id_of(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, id_of = children

        async def athunk(rt: Runtime) -> bool:
            backend = _backend(await index(rt))
            return await backend.adrop(await id_of(rt))

        return athunk


# --- read -------------------------------------------------------------------


class FtsQuery(ScalarQuery):
    """A ranked page of the docs holding every word of a query.

    Args:
        index: the index slot, an ``IndexRef``.
        q: the words a person typed. Never query syntax: punctuation only
            splits words, every word must appear, each as a prefix, so a
            query typed half way already finds.
        limit: the most hits on the page, 1 or more.
        after: the ``cursor`` of the page before. Left out, the first page.

    Notes:
        - The cursor is the next page's place in the ranking, a count of
          hits. A put or drop between two pages shifts the ranking, so a
          page may repeat a hit or miss one.
        - Hits are what the index holds, unchecked: a doc whose source is
          gone stays until it is dropped.

    Yields:
        A dict: ``hits``, a list of ``{id, data, snippet}``, best first, and
        ``cursor``, an ``int``, None on the last page. ``snippet`` is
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
        after: IntArg | Unset = UNSET,
    ) -> None:
        rest = () if after is UNSET else (after,)
        super().__init__(_index_node(index), q, limit, *rest)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, q, limit, *rest = children

        def thunk(rt: Runtime) -> dict[str, object]:
            backend = _backend(index(rt))
            after = rest[0](rt) if rest else 0
            return backend.query(q(rt), limit=limit(rt), after=after).to_dict()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, q, limit, *rest = children

        async def athunk(rt: Runtime) -> dict[str, object]:
            backend = _backend(await index(rt))
            after = await rest[0](rt) if rest else 0
            page = await backend.aquery(await q(rt), limit=await limit(rt), after=after)
            return page.to_dict()

        return athunk
