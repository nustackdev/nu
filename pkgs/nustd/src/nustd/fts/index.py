"""IndexRef: a named full text index, the Ref every fts term reaches its backend through."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef
from nu.lang.null import Null
from nu.lang.sentinels import UNSET

from ._base import DEFAULT_LIMIT
from .fabric import FtsFabric
from .interactions import FtsDrop, FtsPut, FtsQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import BytesArg, IntArg, StrArg
    from nu.lang.runtime import Runtime
    from nu.lang.sentinels import Unset


__all__ = ["IndexRef"]


class IndexRef(FabricRef):
    """A named full text index: the ``FtsFabric`` bound under its name, and the terms that reach it.

    The name is the tag a backend binds under, so several indexes live in
    one tree without meeting. Every term holds this ref itself, so one
    ``IndexRef`` held in a module serves any number of terms and trees.

    Args:
        name: the index's name, evaluated each time the ref is read.

    Notes:
        - Reading it is a lookup and nothing else: the bound ``FtsFabric``,
          or NULL when nothing is bound under the name. Every fts atom takes
          it in slot 0 and does the work itself.
        - ``exists()`` asks whether a backend is bound under the name.
        - The index knows nothing about where the text came from: a doc's
          id and data are bytes for the caller, never read here.

    Yields:
        The bound ``FtsFabric``, or NULL when nothing is bound for the name.

    Example:
        Notes = nustd.fts.IndexRef("notes")

        app = nu.With(
            nustd.fts.sqlite(Notes, ".store/notes.db"),
            body=nu.Seq(
                Notes.put(b"note-3", "Groceries for the week"),
                Notes.query("groc"),
            ),
        )
    """

    fabric = FtsFabric

    def __init__(self, name: StrArg) -> None:
        # Children: [fabric, name].
        super().__init__(UNSET, name)

    @property
    def name(self) -> object:
        """The index's name, the tag its backend binds under: the name child."""
        return self._children[1]

    def _binding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        kids = rt.program.children[nid]
        return rt.eval(kids[0]), rt.eval(kids[1])

    async def _abinding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        kids = rt.program.children[nid]
        return await rt.aeval(kids[0]), await rt.aeval(kids[1])

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children

        def thunk(rt: Runtime) -> object:
            f, name = fabric(rt), name_of(rt)
            return rt.ctx.get(f, name) if rt.ctx.has(f, name) else Null(name)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children

        async def athunk(rt: Runtime) -> object:
            f, name = await fabric(rt), await name_of(rt)
            return rt.ctx.get(f, name) if rt.ctx.has(f, name) else Null(name)

        return athunk

    # --- terms --------------------------------------------------------------

    def put(self, id: BytesArg, text: StrArg, data: BytesArg | Unset = UNSET) -> FtsPut:
        """Store a doc under its id, replacing the one there; see ``FtsPut``.

        Args:
            id: the doc's id.
            text: the text to find it by.
            data: what the doc carries back with every hit. Left out, empty.
        """
        return FtsPut(self, id, text, data)

    def drop(self, id: BytesArg) -> FtsDrop:
        """Remove the doc under an id and yield whether there was one; see ``FtsDrop``."""
        return FtsDrop(self, id)

    def query(
        self, q: StrArg, *, limit: IntArg = DEFAULT_LIMIT, after: IntArg | Unset = UNSET
    ) -> FtsQuery:
        """A ranked page of the docs holding every word of ``q``; see ``FtsQuery``.

        Args:
            q: the words a person typed, each matched as a prefix.
            limit: the most hits on the page.
            after: the ``cursor`` of the page before. Left out, the first page.
        """
        return FtsQuery(self, q, limit, after)
