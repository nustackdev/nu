"""Where kv meets the search fabric: index a leaf as it is written, find it again, check it is there.

The search fabric knows nothing about kv and kv knows nothing about search;
this module is the only code that holds both. A doc in the index is a kv leaf
named by two paths, both below the store's root: ``logical``, the path a
reader writes, is the doc's id, and ``physical``, the key the value is stored
at with every data-layer segment a composite view keeps its children under,
is the pointer a hit is read back through.

- ``Index`` and ``Unindex`` run one leaf ``set`` or ``erase`` and keep the
  index in step with it once the write has committed. Both yield what the
  write yields.
- ``IndexQuery`` takes a page from the index and checks every hit against
  the store before it is shown: one point get at the physical path, a walk
  of the views by the logical path when that misses, a dropped doc when the
  walk finds nothing either.
- ``RefPaths`` yields a ref's two paths.

Index writes are not part of the kv transaction: they wait for its commit
and are let go when it aborts, so the index never holds a write the store
has not committed, nor loses a doc to an erase that rolled back. A parent
erased whole never tells its leaves; ``IndexQuery`` drops their docs when it
meets them.
"""

from __future__ import annotations

import dataclasses
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from nu.domains.shape.interactions import Erase, SetCmd
from nu.lang import Bracket, Nu, ScalarQuery
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET, Unset
from nustd.search._base import DEFAULT_LIMIT, check_limit
from nustd.search.interactions import _backend, _index_node, _optional
from virtuals.view import AddressNotFoundError, Faceted, ViewBase

from ..refs.base import (
    PrimitiveRef,
    _resolve_navigator,
    _sites_under,
    _VirtualsRefBase,
)
from ..refs.point import PointRef
from .atomicity import _after_commit


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from nu.domains.shape.dsl import Shape
    from nu.lang import IntArg, StrArg
    from nu.lang.runtime import Runtime
    from nustd.search import SearchBackend, SearchHit
    from virtuals import Navigator


__all__ = ["Index", "IndexQuery", "RefPaths", "Unindex"]


# --- shared -----------------------------------------------------------------


def _leaf_write(body: object, kind: type[Nu], what: str, verb: str) -> Nu:
    """The body, checked to be a ``kind`` on a kv leaf ref, the ref in slot 0."""
    if not isinstance(body, kind) or not isinstance(body._children[0], PrimitiveRef):
        msg = f"{what} wraps one {verb} on a kv leaf ref (eg State.title.{verb}(...)), got {body!r}"
        raise TypeError(msg)
    return body


def _leaf(rt: Runtime, nid: int) -> tuple[PrimitiveRef, int, int]:
    """The leaf ref the bracket's write names, the ref's nid and the write's."""
    body_nid = rt.program.children[nid][0]
    ref_nid = rt.program.children[body_nid][0]
    return cast("PrimitiveRef", rt.program.terms[ref_nid]), ref_nid, body_nid


def _stored(value: object) -> object:
    """The value a set is about to store; NULL is refused, as the set refuses it."""
    if is_null(value):
        raise ValueError("cannot store NULL")
    return value


def _written(rt: Runtime, ref: PrimitiveRef, path: tuple) -> tuple[tuple, tuple, object]:
    """``(logical, physical, value)`` of the leaf as it stands now, in the same transaction."""
    parent = ref._fetch_parent_view(rt, path)
    logical, physical = _sites_under(
        _resolve_navigator(rt, ref._root_shape, path), parent, path[-1][0]
    )
    return logical, physical, ref._read_from(parent, path)


# --- write side -------------------------------------------------------------


class Index(Bracket):
    """Runs a leaf ``set`` and puts the leaf into a search index once it has committed.

    After the write it reads the leaf back, in the same transaction the set
    wrote through, and holds ``(logical, physical, text)`` for the index:
    the leaf's paths and the value it now holds. The put waits for the
    commit of the Transaction the leaf writes through, and is let go when
    that aborts or is retried.

    Args:
        body: the write, a ``set`` on a kv leaf ref holding a ``str``.
        index: the index to put into, an ``IndexRef``.

    Notes:
        - Runs the set itself, the way the set runs it, with the leaf's path
          resolved once: a key that mints or reads the clock names one leaf,
          the one written and the one indexed.
        - Transparent: yields what the set yields, nothing added.
        - Wraps one leaf ``set`` and nothing else. A whole item set through
          its parent (``items[key].set(fields)``) has no leaf ref in slot 0
          and is refused, as is a read or a stream on a leaf: write a
          searchable field through its own ref.
        - With no Transaction in scope the put runs right after the write.
        - A body that raises puts nothing.
        - Raises when no backend is bound for the index.

    Yields:
        The set's own value, unchanged.

    Example:
        nustd.kv.Index(Notes.title.set("Groceries"), Search)
    """

    def __init__(self, body: object, index: object) -> None:
        super().__init__(_leaf_write(body, SetCmd, "Index", "set"), _index_node(index))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index = children[1]

        def thunk(rt: Runtime) -> None:
            backend = _backend(index(rt))
            ref, ref_nid, body_nid = _leaf(rt, nid)
            value = ref._lower(_stored(rt.eval(rt.program.children[body_nid][1])))
            path = ref._resolve_path(rt, ref_nid)
            ref._write_at(rt, value, path)
            logical, physical, text = _written(rt, ref, path)
            if not is_null(text):
                _after_commit(
                    rt,
                    ref._root_shape,
                    lambda: backend.put(logical, physical, text),  # type: ignore[arg-type]
                )

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index = children[1]

        async def athunk(rt: Runtime) -> None:
            backend = _backend(await index(rt))
            ref, ref_nid, body_nid = _leaf(rt, nid)
            value = await ref._alower(_stored(await rt.aeval(rt.program.children[body_nid][1])))
            path = await ref._aresolve_path(rt, ref_nid)
            ref._write_at(rt, value, path)
            logical, physical, text = _written(rt, ref, path)
            if not is_null(text):
                now = _after_commit(
                    rt,
                    ref._root_shape,
                    lambda: backend.aput(logical, physical, text),  # type: ignore[arg-type]
                )
                if now is not None:
                    await now  # type: ignore[misc]

        return athunk


class Unindex(Bracket):
    """Runs a leaf ``erase`` and drops the leaf from a search index once it has committed.

    The leaf's logical path is resolved before the erase, while it is still
    stored. The drop waits for the commit of the Transaction the leaf
    writes through, and is let go when that aborts or is retried, so a
    rolled back erase keeps its doc.

    Args:
        body: the erase, an ``erase`` on a kv leaf ref.
        index: the index to drop from, an ``IndexRef``.

    Notes:
        - Runs the erase itself, with the leaf's path resolved once, as
          ``Index`` runs its set.
        - Transparent: yields what the erase yields, nothing added.
        - Wraps one leaf ``erase`` and nothing else. A parent erased whole
          never reaches its leaves; ``IndexQuery`` drops their docs when it
          next meets them.
        - With no Transaction in scope the drop runs right after the erase.
        - Dropping a doc the index does not hold is a no-op.
        - A body that raises drops nothing.
        - Raises when no backend is bound for the index.

    Yields:
        The erase's own value, unchanged.

    Example:
        nustd.kv.Unindex(Notes.title.erase(), Search)
    """

    def __init__(self, body: object, index: object) -> None:
        super().__init__(_leaf_write(body, Erase, "Unindex", "erase"), _index_node(index))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index = children[1]

        def thunk(rt: Runtime) -> None:
            backend = _backend(index(rt))
            ref, ref_nid, _ = _leaf(rt, nid)
            path = ref._resolve_path(rt, ref_nid)
            logical, _ = ref._sites(rt, path)
            ref._erase_at(rt, path)
            _after_commit(rt, ref._root_shape, lambda: backend.drop(logical))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index = children[1]

        async def athunk(rt: Runtime) -> None:
            backend = _backend(await index(rt))
            ref, ref_nid, _ = _leaf(rt, nid)
            path = await ref._aresolve_path(rt, ref_nid)
            logical, _ = ref._sites(rt, path)
            ref._erase_at(rt, path)
            now = _after_commit(rt, ref._root_shape, lambda: backend.adrop(logical))
            if now is not None:
                await now  # type: ignore[misc]

        return athunk


# --- paths ------------------------------------------------------------------


class RefPaths(ScalarQuery):
    r"""A kv ref's two paths below its store's root: the one a reader writes and the one it is stored at.

    Args:
        ref: a kv ref, a leaf or a container.

    Notes:
        - Pure navigation: nothing is read and the ref need not be stored.
        - The paths are equal unless a composite view (a log, ordered or
          indexed dict) sits above the ref: those keep their children under
          a data-layer segment that only the physical path holds.

    Yields:
        ``{"logical": tuple, "physical": tuple}``.

    Example:
        nustd.kv.RefPaths(History.runs["r1"].status)
        # {"logical": ("runs", "r1", "status"),
        #  "physical": ("runs", "data", "r1", "status")}
    """

    def __init__(self, ref: object) -> None:
        if not isinstance(ref, _VirtualsRefBase) or isinstance(ref, PointRef):
            raise TypeError(f"RefPaths takes a kv ref, got {ref!r}")
        super().__init__(ref)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("_VirtualsRefBase", self._children[0])

        def thunk(rt: Runtime) -> dict[str, tuple]:
            logical, physical = ref._paths(rt, rt.program.children[nid][0])
            return {"logical": logical, "physical": physical}

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("_VirtualsRefBase", self._children[0])

        async def athunk(rt: Runtime) -> dict[str, tuple]:
            logical, physical = await ref._apaths(rt, rt.program.children[nid][0])
            return {"logical": logical, "physical": physical}

        return athunk


# --- read side --------------------------------------------------------------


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


def _walk(
    rt: Runtime, store: type[Shape], logical: tuple, through: Callable[[Navigator], object]
) -> tuple | None:
    """Where the leaf at ``logical`` is stored now, by walking the views; None when it is gone.

    Each level opens as the view its container's stored structure names, so
    no declared shape is needed: about one read per level, the slow path
    behind a stale physical pointer.
    """
    nav: Navigator = _resolve_navigator(rt, store, tuple((seg, None) for seg in logical))
    view: object = nav.root(through(nav))
    for seg in logical[:-1]:
        lazy = view.lazy if isinstance(view, Faceted) else view  # type: ignore[attr-defined]
        try:
            view = lazy[seg]  # type: ignore[index]
        except (AddressNotFoundError, KeyError, IndexError):
            return None
        if not isinstance(view, ViewBase):
            return None
    _, physical = _sites_under(nav, view, logical[-1])
    return physical


def _checked(
    rt: Runtime, point: PointRef, hit: SearchHit, through: Callable[[Navigator], object]
) -> tuple[SearchHit | None, object]:
    """The hit as the store has it now, None when it is gone, and the text the leaf holds."""
    value = point._get(rt, hit.physical, through)
    if not is_null(value):
        return hit, value
    physical = _walk(rt, point._root_shape, hit.logical, through)  # type: ignore[arg-type]
    if physical is None or physical == hit.physical:
        return None, value
    value = point._get(rt, physical, through)
    if is_null(value) or not isinstance(value, str):
        return None, value
    return dataclasses.replace(hit, physical=physical), value


@dataclasses.dataclass
class _Sorted:
    """What one query found so far: the live hits, and the index's upkeep."""

    hits: list[SearchHit] = dataclasses.field(default_factory=list)
    gone: list[tuple] = dataclasses.field(default_factory=list)
    moved: list[tuple[SearchHit, str]] = dataclasses.field(default_factory=list)

    def take(self, rt: Runtime, point: PointRef, page: tuple[SearchHit, ...]) -> None:
        """Check a page's hits, each in a snapshot opened after the page was taken."""
        with _fresh(rt) as through:
            for hit in page:
                live, value = _checked(rt, point, hit, through)
                if live is None:
                    self.gone.append(hit.logical)
                    continue
                if live.physical != hit.physical:
                    self.moved.append((live, cast("str", value)))
                self.hits.append(live)

    def page(self, cursor: int | None) -> dict[str, object]:
        """The page as yielded, its cursor lowered by the hits dropped before it."""
        after = None if cursor is None else cursor - len(self.gone)
        return {"hits": [hit.to_dict() for hit in self.hits], "cursor": after}


class IndexQuery(ScalarQuery):
    r"""A ranked page of the leaves in a store whose text holds every word of a query, each checked to be there.

    Takes a page from the index and reads every hit back from the store
    before it is shown. The hit's physical path is read with one point get.
    When nothing is there, the views are walked once by its logical path:
    a leaf found there has moved, and its doc is put again at the new
    path; nothing found means it is gone, and its doc is dropped. Pages
    are taken until ``limit`` live hits are in or the index has no more.

    Args:
        index: the index to query, an ``IndexRef``.
        store: the store the docs live in, its root Shape.
        q: the words a person typed, each matched as a prefix; see
            ``nustd.search.SearchQuery``.
        limit: the most hits on the page, 1 or more.
        after: the ``cursor`` of the page before. Left out for the first
            page; a cursor reading None or NULL when it runs (the last
            page's, fed back) also reads as the first page.

    Notes:
        - Hits are read back in snapshots of the store it opens itself,
          after each page is taken, never in the caller's snapshot or
          transaction: a doc is put once its write commits, so a fresh
          snapshot holds the leaf of every doc that is not gone. A write
          or erase the caller has not committed yet is not seen.
        - Drops and puts run once the page is built, so the pages taken
          from the index stay in step; the cursor yielded is lowered by
          the hits dropped before it.
        - Repairs are idempotent upkeep of the index, not part of the answer:
          running the query twice gives the same page.
        - What is checked is that the leaf is there, not what it says. A
          leaf found moved has its doc put again with the text it holds.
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
        after: IntArg | Unset | None = UNSET,
    ) -> None:
        fixed = (_index_node(index), PointRef(store), q, limit)
        super().__init__(*fixed, *(() if after is UNSET else (after,)))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, _, q, limit, *rest = children
        after = rest[0] if rest else None
        point = cast("PointRef", self._children[1])

        def thunk(rt: Runtime) -> dict[str, object]:
            backend: SearchBackend = _backend(index(rt))
            text, want = q(rt), check_limit(limit(rt))
            cursor = None if after is None else _optional(after(rt))
            found = _Sorted()
            while True:
                page = backend.query(text, limit=want - len(found.hits), after=cursor)  # type: ignore[arg-type]
                found.take(rt, point, page.hits)
                cursor = page.cursor
                if len(found.hits) >= want or cursor is None:
                    break
            for logical in found.gone:
                backend.drop(logical)
            for hit, value in found.moved:
                backend.put(hit.logical, hit.physical, value)
            return found.page(cursor)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index, _, q, limit, *rest = children
        after = rest[0] if rest else None
        point = cast("PointRef", self._children[1])

        async def athunk(rt: Runtime) -> dict[str, object]:
            backend: SearchBackend = _backend(await index(rt))
            text, want = await q(rt), check_limit(await limit(rt))
            cursor = None if after is None else _optional(await after(rt))
            found = _Sorted()
            while True:
                page = await backend.aquery(text, limit=want - len(found.hits), after=cursor)  # type: ignore[arg-type]
                found.take(rt, point, page.hits)
                cursor = page.cursor
                if len(found.hits) >= want or cursor is None:
                    break
            for logical in found.gone:
                await backend.adrop(logical)
            for hit, value in found.moved:
                await backend.aput(hit.logical, hit.physical, value)
            return found.page(cursor)

        return athunk
