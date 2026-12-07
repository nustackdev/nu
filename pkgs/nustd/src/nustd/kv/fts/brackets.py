"""Index and Unindex: one leaf write, and the index kept in step with it once it commits."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from nu.domains.shape.interactions import Erase, SetCmd
from nu.lang import Bracket, Nu
from nu.lang.null import is_null
from nustd.fts.interactions import _backend, _index_node

from ..interactions.atomicity import _after_commit
from ..refs.base import (
    PrimitiveRef,
    _resolve_navigator,
    _sites_under,
)
from .docs import encode_path


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["Index", "Unindex"]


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


class Index(Bracket):
    """Runs a leaf ``set`` and puts the leaf into a full text index once it has committed.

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
                    lambda: backend.put(encode_path(logical), text, encode_path(physical)),  # type: ignore[arg-type]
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
                    lambda: backend.aput(encode_path(logical), text, encode_path(physical)),  # type: ignore[arg-type]
                )
                if now is not None:
                    await now  # type: ignore[misc]

        return athunk


class Unindex(Bracket):
    """Runs a leaf ``erase`` and drops the leaf from a full text index once it has committed.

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
            _after_commit(rt, ref._root_shape, lambda: backend.drop(encode_path(logical)))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        index = children[1]

        async def athunk(rt: Runtime) -> None:
            backend = _backend(await index(rt))
            ref, ref_nid, _ = _leaf(rt, nid)
            path = await ref._aresolve_path(rt, ref_nid)
            logical, _ = ref._sites(rt, path)
            ref._erase_at(rt, path)
            now = _after_commit(rt, ref._root_shape, lambda: backend.adrop(encode_path(logical)))
            if now is not None:
                await now  # type: ignore[misc]

        return athunk
