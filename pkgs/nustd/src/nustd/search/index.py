"""IndexRef: a named search index, the Ref every search term reaches its backend through."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef
from nu.factory import host
from nu.lang import UNSET, ScalarQuery, Unset
from nu.lang.null import Null, is_null

from ._base import DEFAULT_LIMIT
from .fabric import SearchFabric
from .interactions import SearchDrop, SearchPut, SearchQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.forms.primitives import Bool
    from nu.lang import IntArg, NoneArg, Nu, StrArg
    from nu.lang.runtime import Runtime


__all__ = ["IndexName", "IndexRef", "checked_name", "index_name"]


def index_name(index: IndexRef | StrArg) -> StrArg:
    """The index's name: an ``IndexRef``'s name term, or the name given.

    Nothing is looked into here: the name is checked when it is read, by
    :data:`IndexName` or by the ref itself.
    """
    return index.name if isinstance(index, IndexRef) else index


def checked_name(name: object) -> str:
    """``name``, checked to be a non-empty ``str``: what an index is called.

    Raises:
        TypeError: anything else.
    """
    if isinstance(name, str) and name:
        return name
    raise TypeError(f"a search index is an IndexRef or its name, a non-empty str, got {name!r}")


#: ``IndexName(name)``: :func:`checked_name` as a query, refusing a bad name when it runs.
IndexName = host(checked_name, name="IndexName")


class IndexRef(FabricRef):
    """A named search index: the ``SearchFabric`` bound under its name, and the terms that reach it.

    The name is the tag a backend binds under, so several indexes live in
    one tree without meeting. Every term holds this ref itself, so one
    ``IndexRef`` held in a module serves any number of terms and trees.

    Args:
        name: the index's name, any non-empty ``str``, or a term yielding
            one, evaluated and checked each time the ref is read: anything
            else raises ``TypeError`` when it runs.

    Notes:
        - Reading it is a lookup and nothing else: the bound
          ``SearchFabric``, or NULL when nothing is bound under the name.
          Every search atom takes it in slot 0 and does the work itself.
        - ``exists()`` asks whether a backend is bound.
        - The index knows nothing about where the text came from: a doc's
          paths are ids and pointers for the caller, never read here.

    Yields:
        The bound ``SearchFabric``, or NULL when nothing is bound for the name.

    Example:
        Notes = nustd.search.IndexRef("notes")

        app = nu.With(
            nustd.search.sqlite(Notes, ".store/search.db"),
            body=nu.Seq(
                Notes.put(("notes", 3), ("notes", 3), "Groceries for the week"),
                Notes.query("groc"),
            ),
        )
    """

    fabric = SearchFabric

    def __init__(self, name: StrArg) -> None:
        # Children: [fabric, name]. The name is checked each time the ref is
        # read, a literal the same as a term.
        super().__init__(None, name)

    @property
    def name(self) -> Nu:
        """The index's name, the tag its backend binds under: the name child, a term."""
        return self._children[1]

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children[0], children[1]

        def thunk(rt: Runtime) -> object:
            f = fabric(rt)
            name = checked_name(name_of(rt))
            if rt.ctx.has(f, name):
                return rt.ctx.get(f, name)
            return Null(name)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children[0], children[1]

        async def athunk(rt: Runtime) -> object:
            f = await fabric(rt)
            name = checked_name(await name_of(rt))
            if rt.ctx.has(f, name):
                return rt.ctx.get(f, name)
            return Null(name)

        return athunk

    # --- terms --------------------------------------------------------------

    def put(self, logical: object, physical: object, text: StrArg) -> SearchPut:
        """Store a doc under its logical path, replacing the one there; see ``SearchPut``.

        Args:
            logical: the doc's id, a path: a tuple of ``str`` and ``int``.
            physical: the pointer the doc carries back with every hit, a path.
            text: the text to find it by.
        """
        return SearchPut(self, logical, physical, text)

    def drop(self, logical: object) -> SearchDrop:
        """Remove the doc under a logical path and yield whether there was one; see ``SearchDrop``."""
        return SearchDrop(self, logical)

    def query(
        self, q: StrArg, *, limit: IntArg = DEFAULT_LIMIT, after: IntArg | NoneArg | Unset = UNSET
    ) -> SearchQuery:
        """A ranked page of the docs holding every word of ``q``; see ``SearchQuery``.

        Args:
            q: the words a person typed, each matched as a prefix.
            limit: the most hits on the page.
            after: the ``cursor`` of the page before; left out, or None, for
                the first page.
        """
        return SearchQuery(self, q, limit, after)

    def exists(self) -> Bool:
        """Whether a backend is bound under this index's name, as a ``Bool``.

        Notes:
            - Overrides the base check, which looks only at the untagged
              binding: an index's backend is always bound under its name.
        """
        from nu.forms.primitives import Bool

        return Bool(_IndexBound(self))


class _IndexBound(ScalarQuery):
    """Whether its ``IndexRef`` reads a bound backend rather than NULL.

    Args:
        ref: the ``IndexRef`` to read.

    Yields:
        True or False.
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (ref,) = children

        def thunk(rt: Runtime) -> bool:
            return not is_null(ref(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (ref,) = children

        async def athunk(rt: Runtime) -> bool:
            return not is_null(await ref(rt))

        return athunk
