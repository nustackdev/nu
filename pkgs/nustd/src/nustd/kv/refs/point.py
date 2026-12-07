"""PointRef: one stored key read with one point get, and nothing else.

Every other kv ref walks its views: a path of logical keys, each level opened
as the view its container declares. A point ref skips the views. It names a
key exactly as it is stored, data-layer segments included, and reads it with
a single ``get`` on the storage context. It never writes.

It is the fast read behind a pointer kept somewhere else, eg the physical
path a full text index holds for each doc: when the key is still there the read
is one storage round trip, whatever views sit above it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang.null import Null
from virtuals import Empty as StorageEmpty
from virtuals.container import is_marker
from virtuals.tkv.observer import logical_key

from .base import _dotted, _resolve_navigator, _resolve_storage_ctx, _VirtualsRefBase


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.domains.shape.dsl import Shape
    from nu.lang.runtime import Runtime
    from virtuals import Navigator


__all__ = ["PointRef"]


def _physical(value: object) -> tuple:
    """The physical path as a tuple; a ``str`` or anything not a sequence is refused."""
    if isinstance(value, (str, bytes)) or not isinstance(value, (tuple, list)):
        raise TypeError(f"a physical path is a tuple of stored segments, got {value!r}")
    return tuple(value)


class PointRef(_VirtualsRefBase):
    r"""A read-only ref to one stored key of a store: one point get, no views walked.

    Args:
        store: the store's root Shape, the tag its Navigator and its
            snapshot or transaction are bound under.
        physical: the key as stored below the store's root, data-layer
            segments included, eg ``("runs", "data", "r1", "status")``.
            A term may compute it. Empty names the store's root.

    Notes:
        - Reads through whatever snapshot or transaction is bound for the
          store, so it sees a transaction's own writes, and a bracket pass
          counts it as a read of the store.
        - The Navigator and the storage context are looked up with the
          logical path (the physical one without its data-layer segments),
          the way every kv ref routes.
        - Holds no ``set`` or ``erase``: it only reads.
        - A container stored at the key is not a value: it reads NULL, as a
          missing key does.

    Yields:
        The value stored at the key, or NULL when nothing is, or a container
        is.

    Example:
        nustd.kv.PointRef(State, ("runs", "data", "r1", "status"))
    """

    def __init__(self, store: type[Shape], physical: object = ()) -> None:
        super().__init__(physical, owner_shape=store)

    def _get(
        self,
        rt: Runtime,
        physical: object,
        through: Callable[[Navigator], object] | None = None,
    ) -> object:
        """The value at ``physical`` in this ref's store, or NULL: one point get.

        ``through`` gives the storage context to read in for the key's
        Navigator; None reads in the one bound for the store.
        """
        stored = _physical(physical)
        path = tuple((seg, None) for seg in logical_key(stored))
        store = self._root_shape
        nav = _resolve_navigator(rt, store, path)
        storage = _resolve_storage_ctx(rt, store, path) if through is None else through(nav)
        value = storage.get((*nav.site, *stored))  # type: ignore[attr-defined]
        if isinstance(value, StorageEmpty) or is_marker(value):
            return Null(_dotted(store, path))
        return value

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        physical = children[1]

        def thunk(rt: Runtime) -> object:
            return self._get(rt, physical(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        physical = children[1]

        async def athunk(rt: Runtime) -> object:
            return self._get(rt, await physical(rt))

        return athunk
