"""IndexQuery: a ranked page from the index, every hit checked against the store before it is shown."""

from __future__ import annotations

import dataclasses
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from nu.lang import ScalarQuery
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET
from nustd.fts._base import DEFAULT_LIMIT, check_limit
from nustd.fts.interactions import _backend, _index_node

from ..refs.point import PointRef
from .docs import decode_path


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from nu.domains.shape.dsl import Shape
    from nu.lang import IntArg, StrArg
    from nu.lang.runtime import Runtime
    from nu.lang.sentinels import Unset
    from nustd.fts import FtsBackend, FtsHit
    from virtuals import Navigator


__all__ = ["IndexQuery"]


@contextmanager
def _fresh(rt: Runtime) -> Iterator[Callable[[Navigator], object]]:
    """Snapshots of the store opened on first use from now on, one per storage, all closed on exit.

    A hit is read back in a snapshot opened after its page was taken, never
    in one opened before: a doc is put only once its write has committed,
    so the snapshot holds every leaf the page names unless it is gone.
    """
    snaps: dict[int, object] = {}

    def through(nav: Navigator) -> object:
        key = id(nav.storage)
        if key not in snaps:
            snaps[key] = nav.storage.begin_snapshot()
        return snaps[key]

    try:
        yield through
    finally:
        for snap in snaps.values():
            snap.close()  # type: ignore[attr-defined]


def _live(
    point: PointRef, rt: Runtime, physical: tuple, through: Callable[[Navigator], object]
) -> bool:
    """Whether a hit's leaf is still there: one point get at its physical path."""
    return not is_null(point._get(rt, physical, through))


@dataclasses.dataclass
class _Sorted:
    """What one query found so far: the live hits, and the docs found gone."""

    hits: list[dict[str, object]] = dataclasses.field(default_factory=list)
    gone: list[bytes] = dataclasses.field(default_factory=list)

    def take(self, rt: Runtime, point: PointRef, page: tuple[FtsHit, ...]) -> None:
        """Check a page's hits, each in a snapshot opened after the page was taken."""
        with _fresh(rt) as through:
            for hit in page:
                physical = decode_path(hit.data)
                if _live(point, rt, physical, through):
                    logical = decode_path(hit.id)
                    self.hits.append(
                        {"logical": logical, "physical": physical, "snippet": hit.snippet}
                    )
                else:
                    self.gone.append(hit.id)

    def page(self, cursor: int | None) -> dict[str, object]:
        """The page as yielded, its cursor lowered by the hits dropped before it."""
        after = None if cursor is None else cursor - len(self.gone)
        return {"hits": self.hits, "cursor": after}


class IndexQuery(ScalarQuery):
    r"""A ranked page of the leaves in a store whose text holds every word of a query, each checked to be there.

    Takes a page from the index and reads every hit back from the store
    before it is shown: one point get at its physical path, and a doc whose
    leaf is not there is dropped. Pages
    are taken until ``limit`` live hits are in or the index has no more.

    Args:
        index: the index to query, an ``IndexRef``.
        store: the store the docs live in, its root Shape.
        q: the words a person typed, each matched as a prefix; see
            ``nustd.fts.FtsQuery``.
        limit: the most hits on the page, 1 or more.
        after: the ``cursor`` of the page before. Left out, the first page.

    Notes:
        - Hits are read back in snapshots of the store it opens itself,
          after each page is taken, never in the caller's snapshot or
          transaction: a doc is put once its write commits, so a fresh
          snapshot holds the leaf of every doc that is not gone. A write
          or erase the caller has not committed yet is not seen.
        - Drops run once the page is built, so the pages taken
          from the index stay in step; the cursor yielded is lowered by
          the hits dropped before it.
        - Drops are idempotent upkeep of the index, not part of the answer:
          running the query twice gives the same page.
        - What is checked is that the leaf is there, not what it says.
        - The cursor is the next page's place in the ranking. Another
          process's put or drop between two pages shifts the ranking, so a
          page may repeat a hit or miss one.
        - Raises when no backend is bound for the index.

    Yields:
        A dict: ``hits``, a list of ``{logical, physical, snippet}``, best
        first, and ``cursor``, an ``int``, None on the last page.

    Example:
        nustd.kv.IndexQuery(Search, State, "groc", limit=10)
    """

    def __init__(
        self,
        index: object,
        store: type[Shape],
        q: StrArg,
        limit: IntArg = DEFAULT_LIMIT,
        after: IntArg | Unset = UNSET,
    ) -> None:
        rest = () if after is UNSET else (after,)
        super().__init__(_index_node(index), PointRef(store), q, limit, *rest)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, _, q, limit, *rest = children
        point = cast("PointRef", self._children[1])

        def thunk(rt: Runtime) -> dict[str, object]:
            backend: FtsBackend = _backend(index(rt))
            text, want = q(rt), check_limit(limit(rt))
            cursor: int | None = rest[0](rt) if rest else 0
            found = _Sorted()
            while True:
                page = backend.query(text, limit=want - len(found.hits), after=cursor)  # type: ignore[arg-type]
                found.take(rt, point, page.hits)
                cursor = page.cursor
                if len(found.hits) >= want or cursor is None:
                    break
            for gone in found.gone:
                backend.drop(gone)
            return found.page(cursor)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, _, q, limit, *rest = children
        point = cast("PointRef", self._children[1])

        async def athunk(rt: Runtime) -> dict[str, object]:
            backend: FtsBackend = _backend(await index(rt))
            text, want = await q(rt), check_limit(await limit(rt))
            cursor: int | None = await rest[0](rt) if rest else 0
            found = _Sorted()
            while True:
                page = await backend.aquery(text, limit=want - len(found.hits), after=cursor)  # type: ignore[arg-type]
                found.take(rt, point, page.hits)
                cursor = page.cursor
                if len(found.hits) >= want or cursor is None:
                    break
            for gone in found.gone:
                await backend.adrop(gone)
            return found.page(cursor)

        return athunk
