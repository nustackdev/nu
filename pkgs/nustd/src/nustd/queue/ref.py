"""JQueueRef: janus-backed queue ref in the mem fabric.

A leaf ref: occupies a slot in a Shape, holds metadata (capacity,
item_type), and on first fetch vivifies a ``janus.Queue`` at the slot's
path in the backing dict. Subsequent fetches return the same live queue.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Generic, TypeVar

import janus
from typing_extensions import Self

from nu.domains.shape import Slot
from nu.lang import UNSET, Literal, Nu, Unset
from nu.mem.refs import RefBase

from .form import JQueueSurface


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.domains.shape import Shape
    from nu.lang import IntArg, StrArg
    from nu.lang.runtime import Runtime


__all__ = ["JQueueRef"]


T = TypeVar("T")


class JQueueRef(RefBase[janus.Queue[T]], JQueueSurface[T], Generic[T]):
    """A slot holding a live janus queue, bridging the loop and the threads.

    Reading it hands back the queue object itself rather than any stored
    data, which is what makes one side able to ``put`` from a thread while
    the other ``get``s on the event loop. The queue is created the first time
    the slot is read and kept there, so every later read in the same backing
    dict is the same queue.

    Args:
        address: this level's key, a literal or a Nu term yielding one.

    Notes:
        - Capacity and item type come from the slot declaration; no capacity
          means unbounded, and the item type is metadata that nothing checks
          against what is actually put in.
        - The queue lives in the backing dict like any other value, so it is
          not JSON-shaped and does not survive being serialised.
        - Vivification needs a real dict at the parent path; a non-dict there
          raises TypeError rather than yielding a sentinel.
        - Because reading vivifies, a plain read is enough to create the
          queue before any producer starts.

    Yields:
        The live ``janus.Queue`` at this slot, created on first read.

    Example:
        >>> class Buf(nu.Shape):
        ...     queue = nustd.queue.JQueueRef.slot(capacity=2, item_type=int)
        >>> ctx = nu.Context().bind(dict, {}, Buf)
        >>> _ = nu.run(Buf.queue.put(1), ctx)
        >>> nu.run(Buf.queue.get(), ctx)[0]
        1
    """

    def __init__(
        self,
        address: StrArg | IntArg,
        *,
        parent_ref: RefBase | None = None,
        owner_shape: type[Shape] | None = None,
        capacity: IntArg | Unset = UNSET,
        item_type: type[T] = object,  # type: ignore[assignment]
        **kwargs: object,
    ) -> None:
        super().__init__(address, parent_ref=parent_ref, owner_shape=owner_shape, **kwargs)
        # Capacity is a value the queue works with: a child after the address,
        # so it can be computed. Appended here, past the ref base's own init,
        # so it is lifted by hand. Left out, it is 0: unbounded.
        held = 0 if capacity is UNSET else capacity
        self._children = (*self._children, held if isinstance(held, Nu) else Literal(held))
        self._item_type: type = item_type
        """The Python type the queue is meant to carry."""

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the sync read thunk that vivifies and yields the queue."""
        address, capacity = children[1], children[2]

        def thunk(rt: Runtime) -> janus.Queue[T]:
            parent = self._fetch_parent(rt, nid)
            if not isinstance(parent, dict):
                msg = f"JQueueRef parent must be a dict, got {type(parent).__name__}"
                raise TypeError(msg)
            addr = address(rt)
            q = parent.get(addr)
            if q is None:
                q = janus.Queue(maxsize=capacity(rt) or 0)
                parent[addr] = q
            return q

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the async read thunk that vivifies and yields the queue."""
        address, capacity = children[1], children[2]

        async def athunk(rt: Runtime) -> janus.Queue[T]:
            parent = self._parent_container(rt, await self._aresolve_path(rt, nid))
            if not isinstance(parent, dict):
                msg = f"JQueueRef parent must be a dict, got {type(parent).__name__}"
                raise TypeError(msg)
            addr = await address(rt)
            q = parent.get(addr)
            if q is None:
                q = janus.Queue(maxsize=(await capacity(rt)) or 0)
                parent[addr] = q
            return q

        return athunk

    @classmethod
    def slot(
        cls,
        *,
        capacity: IntArg | Unset = UNSET,
        item_type: type = object,
    ) -> Self:
        """Declare a queue slot in a Shape class body.

        Args:
            capacity: how many items may wait before ``put`` blocks, or a
                term yielding it, evaluated when the queue is first created.
                Unbounded when absent.
            item_type: the Python type the queue is meant to carry.

        Notes:
            - Both are recorded on the slot and applied when the queue is
              first created; changing them afterwards has no effect on a
              queue already vivified in a backing dict.

        Example:
            class Buf(nu.Shape):
                queue = nustd.queue.JQueueRef.slot(capacity=16, item_type=int)
        """
        return Slot(cls, capacity=capacity, item_type=item_type)  # type: ignore[return-value]
