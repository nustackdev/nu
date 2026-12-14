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
                                  changes on all immediate children.
- ``OnDescendantsChange``: ``view.on_descendants_change(*pattern)``.
                                  Subscribe to descendants matching a pattern.
                                  Slots 1.. are the pattern segments.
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

Keys. Every source hands its receivers the key the backend delivers: the
full stored path of the write, the same for every source. Each takes
``emit=``, a function over that key (a ``CallableArg``: a callable held as
data, run by its host, here the watch), to hand on something else instead:
the child, ``emit=lambda k: k[-1]``, or a capture, ``emit=lambda k: k[-2]``.
Like any argument it may be a term yielding the callable (a ``let`` or a ref
holding one): the term is a tree child, evaluated once when the watch opens,
in the runtime it opens in, and a value that is not callable is refused
there with a ``TypeError``. A plain callable is no tree child at all, and a
source without ``emit`` subscribes as is; neither costs anything extra. The
callable runs synchronously on the thread the backend dispatches on, once per
notification, with the real key tuple, so it must be pure and fast: no
store reads, no effects. An ``emit`` that raises drops that one
notification and reports the error to the exception handler of the event
loop the watch opened on; the subscription stays open and the backend
never sees the error.

NULL: no special handling. A subscription on an address nothing was written to
yet works; it is the fabric's job.

Sync path. Building a real subscription requires calling into an Observer,
which is a lifecycle-managed resource that lives inside an async runtime.
The sync ``_compile`` paths raise ``RuntimeError`` to make the boundary
loud rather than silently returning stale options.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from nu.core.reactive.protocol import ObserverProtocol
from nu.lang import UNSET, Nu, ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.core.reactive.protocol import Subscription
    from nu.lang import CallableArg, Unset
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


def _resolve_observer(rt: Runtime, scope: type | None) -> ObserverProtocol:
    """Resolve the Observer from ctx under ``scope``, the shape tag of the watched Ref."""
    tags = (scope,) if scope is not None else ()
    # Context falls back from a tagged lookup to the untagged binding, so a
    # tagged shape still finds an observer that was bound plainly.
    return rt.ctx.get(ObserverProtocol, *tags)


def _emit_of(emit: CallableArg | Unset) -> tuple[Callable | Unset, tuple[Nu, ...]]:
    """Split ``emit`` into the plain callable kept as a field and the children to add.

    A term becomes one extra tree child, evaluated when the watch opens; a
    plain callable (or UNSET) adds none. A plain value that is not callable
    is a misuse of the signature and is refused at build.
    """
    if isinstance(emit, Nu):
        return UNSET, (emit,)
    if emit is not UNSET and not callable(emit):
        msg = (
            f"emit takes a callable over the key, or a term yielding one, not {type(emit).__name__}"
        )
        raise TypeError(msg)
    return emit, ()


def _emit_thunk(
    node: ScalarQuery, children: tuple[Callable, ...]
) -> tuple[Callable | None, tuple[Callable, ...]]:
    """The emit term's thunk (None for a plain or absent emit) and the other children."""
    if node._emit_term:
        return children[-1], children[:-1]
    return None, children


async def _aemit(
    rt: Runtime, emit: Callable | Unset, thunk: Callable | None, owner: str
) -> Callable | Unset:
    """The callable the watch hands keys through: the plain one, or the term's value."""
    if thunk is None:
        return emit
    value = await thunk(rt)
    if not callable(value):
        msg = f"{owner}: emit must yield a callable over the key, got {type(value).__name__}"
        raise TypeError(msg)
    return value


class _Emitted:
    """A ``Subscription`` handing its receivers ``emit(key)`` in place of the key.

    ``emit`` is the caller's function (a term's value once the watch opened),
    run on the key on whatever thread the backend dispatches from. An error
    it raises drops that notification and goes to ``loop``'s exception
    handler, never to the backend: a backend may evict a receiver that
    raises, and one bad key must not end the watch.
    """

    def __init__(
        self,
        sub: Subscription,
        emit: Callable[[object], object],
        loop: asyncio.AbstractEventLoop,
        owner: str,
    ) -> None:
        self._sub = sub
        self._emit = emit
        self._loop = loop
        self._owner = owner
        self._bound: dict[Callable, Callable] = {}

    def _report(self, key: object, exc: Exception) -> None:
        context = {"message": f"{self._owner}: emit raised on key {key!r}", "exception": exc}
        loop = self._loop
        # The loop may be gone by the time a late write lands; then there is
        # no one left to tell.
        if not loop.is_closed():
            loop.call_soon_threadsafe(loop.call_exception_handler, context)

    def bind(self, receiver: Callable[[object], None]) -> None:
        """Bind ``receiver``; it hears ``emit(key)`` for every key the backend delivers."""
        if receiver in self._bound:
            return
        emit = self._emit

        def emitted(key: object) -> None:
            try:
                value = emit(key)
            except Exception as exc:  # reported, never raised into the backend
                self._report(key, exc)
                return
            receiver(value)

        self._sub.bind(emitted)
        self._bound[receiver] = emitted

    def unbind(self, receiver: Callable[[object], None]) -> None:
        """Unbind ``receiver``; one never bound is refused by the backend as is."""
        self._sub.unbind(self._bound.pop(receiver, receiver))

    def close(self) -> None:
        """Close the subscription underneath."""
        self._bound.clear()
        self._sub.close()


def _open(
    rt: Runtime, scope: type | None, options: object, emit: Callable | Unset, owner: str
) -> Subscription:
    """Subscribe ``options``; with ``emit``, wrap the handle so receivers get its value."""
    sub = _resolve_observer(rt, scope).subscribe(options)
    if emit is UNSET:
        return sub
    return _Emitted(sub, emit, asyncio.get_running_loop(), owner)


class OnChange(ScalarQuery):
    """Opens a subscription to any change on a Ref's view.

    Args:
        ref: a collection- or view-tier Ref. Must yield an observable view,
            i.e. one that answers ``on_change()``.
        emit: what receivers get in place of the stored path: a function
            of the key, pure and fast (no store reads), or a term yielding
            one. Left out, the full path.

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
        - Receivers get the full stored path of the write, or ``emit(key)``
          when ``emit`` is given (see the module docstring).
        - Each evaluation opens a fresh subscription; whoever binds a receiver
          is responsible for closing it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(users.on_change(), body))
    """

    def __init__(self, ref: object, *, emit: CallableArg | Unset = UNSET) -> None:
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, children = _emit_thunk(self, children)
        view_thunk = children[0]
        scope = _scope_of(self._children[0])
        emit = self._emit

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = view.on_change()
            fn = await _aemit(rt, emit, emit_thunk, "OnChange")
            return _open(rt, scope, options, fn, "OnChange")

        return athunk


class OnChildChange(ScalarQuery):
    """Opens a subscription to changes on one named child of a Ref's view.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_child_change(address)``.
        address: the child to watch, as a key or index the view understands.
        emit: what receivers get in place of the stored path: a function
            of the key, pure and fast (no store reads), or a term yielding
            one. Left out, the full path.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - Covers the child's whole subtree: its own row, and for a compound
          child (a dict or shape value, stored as a subtree) any write under
          it, however deep. The watch needs no knowledge of what is stored
          there. Moving the child within an ordered dict writes the view's
          order rows, not the child, and does not fire it.
        - Receivers get the full stored path of the write, or ``emit(key)``
          when ``emit`` is given (see the module docstring).
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactOnce(users.on_child_change("alice"), body))
    """

    def __init__(self, ref: object, address: object, *, emit: CallableArg | Unset = UNSET) -> None:
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, address, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, children = _emit_thunk(self, children)
        view_thunk, address_thunk = children[0], children[1]
        scope = _scope_of(self._children[0])
        emit = self._emit

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            address = await address_thunk(rt)
            options = view.on_child_change(address)
            fn = await _aemit(rt, emit, emit_thunk, "OnChildChange")
            return _open(rt, scope, options, fn, "OnChildChange")

        return athunk


class OnChildrenChange(ScalarQuery):
    """Opens a subscription to changes on any immediate child of a Ref's view.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_children_change()``.
        emit: what receivers get in place of the stored path: a function
            of the key, pure and fast (no store reads), or a term yielding
            one. Left out, the full path.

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
        - Receivers get the full stored path of the write; ``emit=lambda k:
          k[-1]`` hands on the child's key instead, the key ``view.keys()``
          reads.
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(users.on_children_change(), body))
    """

    def __init__(self, ref: object, *, emit: CallableArg | Unset = UNSET) -> None:
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, children = _emit_thunk(self, children)
        view_thunk = children[0]
        scope = _scope_of(self._children[0])
        emit = self._emit

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = view.on_children_change()
            fn = await _aemit(rt, emit, emit_thunk, "OnChildrenChange")
            return _open(rt, scope, options, fn, "OnChildrenChange")

        return athunk


class OnDescendantsChange(ScalarQuery):
    """Opens a subscription to descendants of a Ref's view matching a pattern.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_descendants_change(p0, p1, ...)``.
        *pattern: the path segments to match descendants against, in order.
            Their meaning (wildcards and all) belongs to the backend.
        emit: what receivers get in place of the stored path: a function
            of the key, pure and fast (no store reads), or a term yielding
            one. Left out, the full path.

    Notes:
        - Async only. The sync path raises ``RuntimeError``; use ``nu.arun``.
        - At least one pattern segment is required, and the check happens at
          evaluation, not at construction: an empty pattern raises
          ``ValueError`` from the running thunk.
        - Segments are evaluated in order, after the view.
        - Receivers get the full stored path of the write, or ``emit(key)``
          when ``emit`` is given: ``on_descendants_change("*", "email",
          emit=lambda k: k[-2])`` hands on what the ``*`` matched.
        - The atom resolves the ``ObserverProtocol`` from ctx under the Ref's
          root shape, then passes the view's opaque options through to
          ``subscribe`` unread.
        - Each evaluation opens a fresh subscription; the binder closes it.

    Yields:
        The ``Subscription`` handle from ``observer.subscribe(options)``.

    Example:
        nu.arun(nu.ReactEvery(users.on_descendants_change("*", "email"), body))
    """

    def __init__(self, ref: object, *pattern: object, emit: CallableArg | Unset = UNSET) -> None:
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, *pattern, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, children = _emit_thunk(self, children)
        view_thunk = children[0]
        pattern_thunks = children[1:]
        emit = self._emit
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
            fn = await _aemit(rt, emit, emit_thunk, "OnDescendantsChange")
            return _open(rt, scope, options, fn, "OnDescendantsChange")

        return athunk


class _ItemChange(ScalarQuery):
    """Opens a subscription to one piece of a view's own state, named by ``_WATCH``.

    A view keeps some state of its own next to its entries (a length, an
    order). A watch on it fires when that state changes, not on every entry
    write.
    """

    _WATCH: str

    def __init__(self, ref: object, *, emit: CallableArg | Unset = UNSET) -> None:
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, children = _emit_thunk(self, children)
        view_thunk = children[0]
        scope = _scope_of(self._children[0])
        watch = self._WATCH
        emit, owner = self._emit, type(self).__name__

        async def athunk(rt: Runtime) -> object:
            view = await view_thunk(rt)
            options = getattr(view, watch)()
            fn = await _aemit(rt, emit, emit_thunk, owner)
            return _open(rt, scope, options, fn, owner)

        return athunk


class OnLenChange(_ItemChange):
    """Opens a subscription to changes of a Ref's length.

    Args:
        ref: a structured Ref. Must yield a view that answers
            ``on_len_change()`` (a view keeping its length as state: list,
            set, kh57 dict).
        emit: what receivers get in place of the stored path: a function
            of the key, or a term yielding one (see the module docstring).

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
        emit: what receivers get in place of the stored path: a function
            of the key, or a term yielding one (see the module docstring).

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
        emit: what receivers get in place of the stored path: a function
            of the key, or a term yielding one (see the module docstring).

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

    def __init__(self, ref: object, *, emit: CallableArg | Unset = UNSET) -> None:
        # Slot 0 holds the leaf Ref directly; its own compiled thunk is not
        # driven: we read path knowledge off the Ref instance and its child
        # nid.
        self._emit, extra = _emit_of(emit)
        self._emit_term = bool(extra)
        super().__init__(ref, *extra)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        del nid, children

        def thunk(rt: Runtime) -> object:
            del rt
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        emit_thunk, _ = _emit_thunk(self, children)
        ref = self._children[0]
        scope = _scope_of(ref)
        emit = self._emit

        async def athunk(rt: Runtime) -> object:
            ref_nid = rt.program.children[nid][0]
            parent = await ref._afetch_parent(rt, ref_nid)
            address = await ref._aaddress(rt, ref_nid)
            options = parent.on_child_change(address)
            fn = await _aemit(rt, emit, emit_thunk, "OnPrimitiveChange")
            return _open(rt, scope, options, fn, "OnPrimitiveChange")

        return athunk
