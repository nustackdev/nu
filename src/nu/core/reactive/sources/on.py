"""Reactive change subscriptions: the single-view sources.

Seven queries, one place. Every reactive subscription in Nu (generic Form
observation, tree-aware shape observation, and substrate-leaf observation)
lives here so callers reach for one namespace regardless of what they hold.

- ``OnChange``:            ``view.on_change()``. Subscribe to any change
                                  on the slot-0 Ref's view (collection- and
                                  view-tier Refs; the Ref must yield an
                                  observable view).
- ``OnChildChange``:       ``view.on_child_change(address)``. Subscribe
                                  to one child of the slot-0 Ref's view and
                                  its whole subtree. Slot 1 is the address.
- ``OnChildrenChange``:    ``view.on_children_change()``. Subscribe to
                                  child entry rows being put or deleted.
                                  Notifies with the child.
- ``OnDescendantsChange``: ``view.on_descendants_change(*pattern)``.
                                  Subscribe to descendants matching a pattern.
                                  Slots 1.. are the pattern segments.
                                  Notifies with what the ``*`` matched.
- ``OnLenChange``:         ``view.on_len_change()``. Subscribe to the
                                  view's length (lists, sets, kh57 dicts).
- ``OnOrderChange``:       ``view.on_order_change()``. Subscribe to an
                                  ordered dict's order.
- ``OnPrimitiveChange``:   leaf variant. A leaf Ref yields a scalar
                                  value, not a view, so it subscribes on its
                                  *parent* view's child-change channel keyed by
                                  the leaf's own address. Slot 0 is the leaf
                                  Ref; the query calls ``ref._afetch_parent``
                                  and ``ref._aaddress`` at runtime, so the
                                  substrate needs to implement those (any
                                  ``StructuredRef`` substrate that provides
                                  navigation already does).

View methods return an opaque ``options`` value, a pure filter descriptor with
no observer coupling. Each query resolves the ``ObserverProtocol`` from ctx
under the root Shape of the Ref it was built from (the same tag that Ref's
Navigator and storage resolve under) and calls ``observer.subscribe(options)``.

Keys. ``OnChildrenChange`` and ``OnDescendantsChange`` watch the children of
a view, so their receivers get which child, not the stored path of the write:
the segments the pattern's ``*`` matched, bare when there is one. A children
watch is the pattern ``("*",)``, so ``view.on_children_change()`` and
``view.on_descendants_change("*", "removed_at")`` both notify with the child
key, the same key ``view.keys()`` reads. The other sources pass on the key
the backend delivers, as is.

NULL: no special handling. A subscription on an address nothing was written to
yet works; it is the fabric's job.

Sync path. Building a real subscription requires calling into an Observer,
which is a lifecycle-managed resource that lives inside an async runtime.
The sync ``_compile`` paths raise ``RuntimeError`` to make the boundary
loud rather than silently returning stale options.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.core.reactive.protocol import ObserverProtocol
from nu.lang import ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.core.reactive.protocol import Subscription
    from nu.lang.runtime import Runtime


__all__ = [
    "OnChange",
    "OnChildChange",
    "OnChildrenChange",
    "OnDescendantsChange",
    "OnLenChange",
    "OnOrderChange",
    "OnPrimitiveChange",
]


_SYNC_UNSUPPORTED = (
    "Reactive subscription queries require an async runtime "
    "(the process-scope Observer is async-lifecycle managed). "
    "Use nu.arun(...) instead of nu.run(...)."
)


def _scope_of(child: object) -> type | None:
    """The root Shape a Ref chain is rooted at; None for anything that is not one."""
    from nu.domains.shape.base import StructuredRef

    return child._root_shape if isinstance(child, StructuredRef) else None


_WILDCARD = "*"


class _Captured:
    """A ``Subscription`` handing its receivers what its pattern's ``*`` matched.

    The backend delivers the stored path of the write. A pattern watch
    matches keys of exactly its length below the view, so the last
    ``len(pattern)`` segments line up with the pattern, and the ones under a
    ``*`` are the captures: bare when there is one, a tuple otherwise.
    """

    def __init__(self, sub: Subscription, pattern: tuple) -> None:
        self._sub = sub
        self._pattern = pattern
        self._bound: dict[Callable, Callable] = {}

    def _captures(self, key: object) -> object:
        if not isinstance(key, (tuple, list)):
            return key
        pattern = self._pattern
        tail = key[len(key) - len(pattern) :]
        got = tuple(seg for seg, p in zip(tail, pattern, strict=True) if p == _WILDCARD)
        return got[0] if len(got) == 1 else got

    def bind(self, receiver: Callable[[object], None]) -> None:
        """Bind ``receiver``; it hears the captures of every matching write."""
        if receiver in self._bound:
            return

        def captured(key: object) -> None:
            receiver(self._captures(key))

        self._sub.bind(captured)
        self._bound[receiver] = captured

    def unbind(self, receiver: Callable[[object], None]) -> None:
        """Unbind ``receiver``; one never bound is refused by the backend as is."""
        self._sub.unbind(self._bound.pop(receiver, receiver))

    def close(self) -> None:
        """Close the subscription underneath."""
        self._bound.clear()
        self._sub.close()


def _resolve_observer(rt: Runtime, scope: type | None) -> ObserverProtocol:
    """Resolve the Observer from ctx under ``scope``, the shape tag of the watched Ref."""
    tags = (scope,) if scope is not None else ()
    # Context falls back from a tagged lookup to the untagged binding, so a
    # tagged shape still finds an observer that was bound plainly.
    return rt.ctx.get(ObserverProtocol, *tags)


class OnChange(ScalarQuery):
    """Opens a subscription to any change on a Ref's view.

    Args:
        ref: a collection- or view-tier Ref. Must yield an observable view,
            i.e. one that answers ``on_change()``.

    Notes:
        - Async only. The sync path raises ``RuntimeError`` rather than
          returning options without an observer behind them; use ``nu.arun``.
        - ``view.on_change()`` returns opaque filter options, nothing
          observer-bound. The atom resolves the ``ObserverProtocol`` from ctx
          under the Ref's root shape and hands the options to ``subscribe``
          unread - Nu never inspects a backend's filter dialect.
        - Subscribing reads no value off the view, so nothing here recomputes
          on change. The handle only delivers notifications to receivers bound
          on it; ``ReactOnce`` / ``ReactWhile`` / ``ReactEvery`` /
          ``ReactLatest`` are what bind them and run a body.
        - Fires on any mutation reaching that view, with no distinction of
          which mutation it was.
        - Each evaluation opens a fresh subscription; whoever binds a receiver
          is responsible for closing it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(users.on_change(), body))
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid
        view_thunk = children[0]
        scope = _scope_of(self._children[0])

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = view.on_change()
            observer = _resolve_observer(rt, scope)
            return observer.subscribe(options)

        return athunk


class OnChildChange(ScalarQuery):
    """Opens a subscription to changes on one named child of a Ref's view.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_child_change(address)``.
        address: the child to watch, as a key or index the view understands.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - Covers the child's whole subtree: its own row, and for a compound
          child (a dict or shape value, stored as a subtree) any write under
          it, however deep. The watch needs no knowledge of what is stored
          there. Moving the child within an ordered dict writes the view's
          order rows, not the child, and does not fire it.
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactOnce(users.on_child_change("alice"), body))
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid
        view_thunk, address_thunk = children[0], children[1]
        scope = _scope_of(self._children[0])

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            address = await address_thunk(rt)
            options = view.on_child_change(address)
            observer = _resolve_observer(rt, scope)
            return observer.subscribe(options)

        return athunk


class OnChildrenChange(ScalarQuery):
    """Opens a subscription to changes on any immediate child of a Ref's view.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_children_change()``.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - Fires when a child's entry row is put or deleted: a child added,
          removed, or a primitive child's value replaced. A write to a field
          under a compound child (a dict or shape value, stored as a
          subtree) does not fire it. Watch one child's subtree with
          ``OnChildChange``, a field across children with
          ``OnDescendantsChange``.
        - The view's own bookkeeping rows (a list's length, an ordered
          dict's order) are not children and do not fire it.
        - Receivers get the child's key as stored (for a dict, its key), not
          the stored path of the write: the same key ``view.keys()`` reads
          and ``OnDescendantsChange("*", ...)`` notifies with, so a flow
          keyed by it runs once per child whichever of them fired.
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        A ``Subscription`` over ``observer.subscribe(options)`` notifying
        with the child's key.

    Example:
        nu.arun(nu.ReactEvery(users.on_children_change(), body))
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid
        view_thunk = children[0]
        scope = _scope_of(self._children[0])

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = view.on_children_change()
            observer = _resolve_observer(rt, scope)
            return _Captured(observer.subscribe(options), (_WILDCARD,))

        return athunk


class OnDescendantsChange(ScalarQuery):
    """Opens a subscription to descendants of a Ref's view matching a pattern.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_descendants_change(p0, p1, ...)``.
        *pattern: the path segments to match descendants against, in order.
            Their meaning (wildcards and all) belongs to the backend.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - At least one pattern segment is required, and the check happens at
          evaluation, not at construction: an empty pattern raises
          ``ValueError`` from the running thunk.
        - Segments are evaluated in order, after the view.
        - Receivers get what the pattern's ``*`` segments matched, not the
          stored path of the write: bare when there is one ``*`` (so
          ``("*", "removed_at")`` notifies with the child's key, like
          ``OnChildrenChange``), a tuple in pattern order when there are
          more, an empty tuple when there is none. The literal segments are
          the caller's own, so nothing is lost.
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        A ``Subscription`` over ``observer.subscribe(options)`` notifying
        with what the ``*`` segments matched.

    Example:
        nu.arun(nu.ReactEvery(users.on_descendants_change("*", "email"), body))
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid
        view_thunk = children[0]
        pattern_thunks = children[1:]
        scope = _scope_of(self._children[0])

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            if not pattern_thunks:
                raise ValueError("Pattern cannot be empty for on_descendants_change")
            pattern = []
            for pt in pattern_thunks:
                p = await pt(rt)
                pattern.append(p)
            options = view.on_descendants_change(pattern[0], *pattern[1:])
            observer = _resolve_observer(rt, scope)
            return _Captured(observer.subscribe(options), tuple(pattern))

        return athunk


class _ItemChange(ScalarQuery):
    """Opens a subscription to one piece of a view's own state, named by ``_WATCH``.

    A view keeps some state of its own next to its entries (a length, an
    order). A watch on it fires when that state changes, not on every entry
    write.
    """

    _WATCH: str

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid
        view_thunk = children[0]
        scope = _scope_of(self._children[0])
        watch = self._WATCH

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = getattr(view, watch)()
            observer = _resolve_observer(rt, scope)
            return observer.subscribe(options)

        return athunk


class OnLenChange(_ItemChange):
    """Opens a subscription to changes of a Ref's length.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_len_change()`` (a view keeping its length as state: list,
            set, kh57 dict).

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - Fires when the length changes, not when an entry is replaced in
          place.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(tags.on_len_change(), body))
    """

    _WATCH = "on_len_change"


class OnOrderChange(_ItemChange):
    """Opens a subscription to changes of an ordered Ref's order.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_order_change()`` (an ordered dict view).

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - Fires when the order changes: a key added, removed or moved. A
          value replaced in place does not fire it.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(todos.on_order_change(), body))
    """

    _WATCH = "on_order_change"


class OnPrimitiveChange(ScalarQuery):
    """Opens a subscription to changes at a leaf Ref, through its parent view.

    A leaf Ref yields a scalar, not a view, so there is no ``on_change()`` to
    call on it. This atom goes one level up instead: it asks the leaf for its
    parent view and its own address, and subscribes on the parent's
    child-change channel keyed by that address. Every substrate whose Refs
    implement ``_afetch_parent`` and ``_aaddress`` - all structured refs -
    gets leaf reactivity from this one path, with nothing to override per
    substrate.

    Args:
        ref: the leaf Ref to watch.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - The leaf's own thunk is never driven. Path knowledge is read off the
          Ref instance and its child nid, so subscribing does not read the
          leaf's value and records no dependency on it.
        - Notifications ride the parent's child-change channel, so the atom
          sees whatever that channel reports for the address, including the
          leaf appearing or being deleted.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactOnce(user["email"].on_change(), body))
    """

    def __init__(self, ref: object) -> None:
        # Slot 0 holds the leaf Ref directly; its own compiled thunk is not
        # driven: we read path knowledge off the Ref instance and its child
        # nid.
        super().__init__(ref)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]
        scope = _scope_of(ref)

        async def athunk(rt: Runtime) -> object:
            ref_nid = rt.program.children[nid][0]
            parent = await ref._afetch_parent(rt, ref_nid)
            address = await ref._aaddress(rt, ref_nid)
            options = parent.on_child_change(address)
            observer = _resolve_observer(rt, scope)
            return observer.subscribe(options)

        return athunk
