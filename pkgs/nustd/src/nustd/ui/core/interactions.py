"""Wire interactions -- ops that flow over a Session on a Ref.

Each class's name in snake_case becomes its op string in the protocol Frame
(see protocol.py). Refs decide which interactions they expose by returning
the corresponding class from their methods (e.g. ButtonRef.on_click ->
Changed, HeadingRef.set -> Write).

- Send    -- the base of every outbound interaction with a payload
- Write   -- server -> client, replace a Ref's value
- Append  -- server -> client, append to a sequence-typed Ref
- Remove  -- server -> client, drop a Ref's node and everything under it
- Clear   -- server -> client, drop the whole tree: a tab starting over
- Init    -- server -> client, bring a Ref's node into being as declared,
             with every slot its Shape declares under it
- Hide    -- server -> client, take a Ref's node off screen, subtree and all
- Display -- server -> client, put a hidden node back on screen
- Reset   -- server -> client, put an input (or every input in a Form) back
             to the value its slot declared
- Changed -- subscribe to client-side notifications on a Ref, all of them
             or only one event's
- ReadField -- round-trip read of one named field of a Ref's browser state

A component with changes of its own (a table's one-row update, say) adds
them as ``Send`` subclasses next to its Ref, each its own op, rather than as
a sub-op inside a generic payload.

All of them target the abstract ``Session`` from core.session -- the host
plugs in its concrete transport (nudle over ws; others in future).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import UNSET, Command, ScalarQuery
from nu.lang.null import is_null

from .base import check_creates
from .chains import boot_chains
from .events import EVENT
from .protocol import OP_INIT, OP_REMOVE, Frame, _op_of
from .session import Session


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import Unset
    from nu.lang.args import StrArg
    from nu.lang.runtime import Runtime

    from .base import Ref
    from .chains import Chain
    from .session import Subscription


__all__ = [
    "EVENT",
    "Append",
    "Changed",
    "Clear",
    "Display",
    "Focus",
    "Hide",
    "Init",
    "ReadField",
    "Remove",
    "Reset",
    "Send",
    "Write",
]


class Send(Command):
    """Send a frame on a Ref: its chain, and a payload built from the arguments.

    The base every outbound interaction with a payload stands on. It resolves
    the Ref's chain (so the browser can bring every node on the way into
    being), evaluates the arguments in order, refuses NULL, and ships one
    frame whose op is the subclass's name in snake_case (``SetRow`` ships
    ``set_row``). The browser hands it to the node's handler of that name.

    A component with changes of its own declares them as subclasses rather
    than as a sub-op inside some generic payload: name the fields in
    ``_payload_fields`` and the payload is the mapping of those names to the
    arguments, eg ``class SetRow(Send): _payload_fields = ("key", "row")`` for
    ``SetRow(table, key, row)`` -> ``{"key": ..., "row": ...}``. Override
    ``_frame_payload`` for any other shape, and ``_frame_op`` for a class
    that ships more than one op (a Card's three chrome strings).
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")

    #: The payload's field names, one per argument after the Ref.
    _payload_fields: tuple[str, ...] = ()

    def __init__(self, ref: Ref, *args: object) -> None:
        # A send carries the chain, so it may be what creates the node; a
        # bare child names no kind to create it as.
        check_creates(ref, _op_of(self))
        super().__init__(ref, *args)

    def _frame_op(self) -> object:
        """What the frame ships as its op: this interaction, named by its class."""
        return self

    def _frame_payload(self, values: list[object]) -> object:
        if len(values) != len(self._payload_fields):
            raise TypeError(
                f"{type(self).__name__} takes {len(self._payload_fields)} arguments, got {len(values)}"
            )
        return dict(zip(self._payload_fields, values, strict=True))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref: Ref = self._children[0]
        value_thunks = children[1:]
        name = type(self).__name__

        async def athunk(rt: Runtime) -> None:
            session = rt.ctx.get(Session)
            ref_nid = rt.program.children[nid][0]
            # One walk: the chain carries the segments the plain path is made
            # of, plus the type and props the browser needs to create the node.
            chain = await ref._aresolve_chain(rt, ref_nid)
            path = tuple(seg for seg, _, _ in chain)
            values = [await t(rt) for t in value_thunks]
            if any(is_null(v) for v in values):
                raise ValueError(f"{name}: cannot send NULL")
            await session.send(
                Frame(self._frame_op(), ref=path, payload=self._frame_payload(values), chain=chain)
            )

        return athunk


class Write(Send):
    """Send a `write` frame on a Ref -- replace the value. A NULL value raises."""

    def _frame_payload(self, values: list[object]) -> object:
        return values[0]


class Append(Send):
    """Send an `append` frame on a Ref -- push onto a sequence.

    Multi-arg form for charts: `chart.append(x, y)` ships `[x, y]` as
    payload. Single-arg form ships the value directly.
    """

    def _frame_payload(self, values: list[object]) -> object:
        return values[0] if len(values) == 1 else values


class Remove(Command):
    """Send a `remove` frame on a Ref -- drop its node and its whole subtree.

    The plain path and no chain: a remove is addressed at a node that is
    already there, so there is nothing to bring into being on the way down.
    A path the browser does not have is a no-op there, which is what the
    first run of anything that wipes before it draws relies on.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref: Ref = self._children[0]

        async def athunk(rt: Runtime) -> None:
            session = rt.ctx.get(Session)
            ref_nid = rt.program.children[nid][0]
            path = await ref._aresolve_address(rt, ref_nid)
            await session.send(Frame(self, ref=path))

        return athunk


class Clear(Command):
    """Send a ``remove`` frame on the root: the tab's whole tree goes.

    Down the bound Session's socket and no other, so it wipes the tab that
    runs it, never a sibling's. What ``nustd.ui.boot`` starts with: a
    reconnect gets a fresh session with none of the old one's nodes, and
    whatever the browser still drew from before would otherwise stay.

    ``_mutates`` is declared and empty: the root is not something any Ref
    names, and a mutation with no address is a local change rather than an
    effect.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> None:
            await rt.ctx.get(Session).send(Frame(OP_REMOVE))

        return athunk


class _ChainCommand(Command):
    """A payload-free frame on a Ref that carries the Ref's chain. Abstract.

    The chain lets the browser bring the node (and every node on the way
    down) into being before it applies the op, so the op works on a node
    nothing has written yet. The op is the class name in snake_case.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")

    def _frames(self, chain: Chain) -> list[Frame]:
        return [Frame(self, ref=[seg for seg, _, _ in chain], chain=chain)]

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref: Ref = self._children[0]

        async def athunk(rt: Runtime) -> None:
            session = rt.ctx.get(Session)
            ref_nid = rt.program.children[nid][0]
            chain = await ref._aresolve_chain(rt, ref_nid)
            for frame in self._frames(chain):
                await session.send(frame)

        return athunk


class Init(_ChainCommand):
    """Bring a Ref's node on screen as declared: its chain's props, no value.

    One ``init`` frame per node, for any Ref a program builds
    (``nustd.ui.boot`` is a run of these), so a heading or a card whose look
    and content are all props shows without a write that would restate
    them. A Ref carrying a Shape brings every slot that Shape declares too,
    depth first in declaration order. An init never touches what the
    browser already holds (a value, a hidden flag), so a second one changes
    nothing.
    """

    def __init__(self, ref: Ref) -> None:
        check_creates(ref, "init")
        super().__init__(ref)

    def _frames(self, chain: Chain) -> list[Frame]:
        section_cls = getattr(self._children[0], "_section_cls", None)
        chains = [chain, *(boot_chains(chain, section_cls) if section_cls else ())]
        return [Frame(OP_INIT, ref=[seg for seg, _, _ in c], chain=c) for c in chains]


class Hide(_ChainCommand):
    """Take a Ref's node off screen, and everything under it, keeping it all.

    The node stays in the browser's tree with its value and its children, so
    ``Display`` brings it back as it was, and writes that land while it is
    hidden show then. Hidden is the node's own flag: a child of a hidden node
    is off screen with it whatever its own flag says, and displaying the
    child alone does not show it. A node hidden before anything wrote it is
    created hidden. ``Remove`` drops the node instead; one that comes back
    after a remove is visible.
    """


class Display(_ChainCommand):
    """Put a node ``Hide`` took off screen back on, subtree and all.

    Clears the node's own hidden flag only: a descendant hidden on its own
    stays hidden, and a node under a hidden ancestor stays off screen until
    that ancestor is displayed. On a node that is not hidden it does nothing
    but bring the node into being if it is not there yet.
    """


class Reset(_ChainCommand):
    """Put an input back to the value its slot declared, or every input in a Form.

    The browser keeps each node's declared props from when it was created,
    so a reset needs nothing from the server but the address. It sends no
    change notify: the program asked for it, so the program knows. A node
    that is no input and holds none takes it as a no-op.
    """


class Focus(_ChainCommand):
    """Move the keyboard focus to an input.

    The browser focuses the input's control (a picker's trigger, the first
    option of a group) once per ``focus`` frame, and a frame that lands
    before the node is drawn focuses it as it appears. A Form focuses its
    first failing input by itself after a blocked submit or ``set_errors``.
    """


class Changed(ScalarQuery):
    """Subscribe to client-side change notifications on a Ref.

    Resolves to a `Subscription` handle that ReactEvery and friends drive.
    No outbound frame is sent when this evaluates. The first callback bound
    sends a ``watch`` for the event, the last one gone an ``unwatch``; while
    watched, the client pushes `notify` frames and the session dispatches
    them to the subscription's callbacks.

    Resolves the Ref's wire path but never evals the Ref child: subscribing
    must not trigger a read. Consumers drive the returned Subscription via
    its `bind` / `unbind` / `close` interface.

    A Ref that sends several kinds of notify names each in the payload's
    ``event`` field, and ``event`` here takes only that kind: the rest never
    reach the callbacks. Left out, every notify on the Ref arrives. The
    session hears which event is asked for (``subscribe(path, event=...)``)
    and watches that one only; the filter here stays, since another
    subscriber on the same Ref may watch more, and every notify on a path
    reaches every subscription on it.

    Args:
        ref: The Ref whose notifications to take.
        event: Only the notifies whose ``event`` field is this. Not given,
            every notify.
    """

    _requires_async = Declared(value=True, name="requires_async")

    def __init__(self, ref: Ref, event: StrArg | Unset = UNSET) -> None:
        if event is UNSET:
            super().__init__(ref)
        else:
            super().__init__(ref, event)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> Subscription:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref: Ref = self._children[0]
        event_thunk = children[1] if len(children) > 1 else None

        async def athunk(rt: Runtime) -> Subscription:
            session = rt.ctx.get(Session)
            ref_nid = rt.program.children[nid][0]
            path = await ref._aresolve_address(rt, ref_nid)
            event = None if event_thunk is None else str(await event_thunk(rt))
            sub = session.subscribe(path, event=event)
            if event is None:
                return sub
            return _Only(sub, event)

        return athunk


class ReadField(ScalarQuery):
    """Round-trip read of one named field of a Ref's browser state.

    What a Ref's named readers are built on (``tree.expanded()`` is
    ``ReadField(tree, "expanded")``): the read frame carries ``{field}`` and
    the browser answers with that field, where the Ref itself (the main read)
    sends no field. Resolves the Ref's wire path but never evals the Ref
    child, so reading a field is one round trip and not two. The answer goes
    through the Ref's ``_lift_field`` when it has one, else comes back as
    the browser sent it.

    Args:
        ref: The Ref whose field to read.
        field: The field's name, as the browser's node declares it.
    """

    _requires_async = Declared(value=True, name="requires_async")

    def __init__(self, ref: Ref, field: StrArg) -> None:
        super().__init__(ref, field)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            raise RuntimeError("nustd.ui is async-only; use nu.arun")

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref: Ref = self._children[0]
        field_thunk = children[1]
        lift = getattr(ref, "_lift_field", None)

        async def athunk(rt: Runtime) -> object:
            session = rt.ctx.get(Session)
            ref_nid = rt.program.children[nid][0]
            path = await ref._aresolve_address(rt, ref_nid)
            field = str(await field_thunk(rt))
            raw = await session.aread(path, field)
            return raw if lift is None else lift(field, raw)

        return athunk


class _Only:
    """A subscription passing on only the notifies of one event.

    Wraps each bound callback in a check on the payload's ``event`` field and
    binds the wrapper on the session's subscription, which carries the same
    event: the watch it holds is that event's, counted there.
    The check never raises: a session drops a callback that raises as a dead
    far end. Callbacks are matched by identity, never hashed, for the same
    reason the session's own subscription does it.
    """

    __slots__ = ("_bound", "_event", "_sub")

    def __init__(self, sub: Subscription, event: str) -> None:
        self._sub = sub
        self._event = event
        self._bound: list[tuple[Callable[[object], None], Callable[[object], None]]] = []

    def bind(self, cb: Callable[[object], None]) -> None:
        if any(bound is cb for bound, _ in self._bound):
            return
        event = self._event

        def only(payload: object) -> None:
            if isinstance(payload, dict) and payload.get(EVENT) == event:
                cb(payload)

        self._bound.append((cb, only))
        self._sub.bind(only)

    def unbind(self, cb: Callable[[object], None]) -> None:
        for bound, only in self._bound:
            if bound is cb:
                self._sub.unbind(only)
        self._bound = [(bound, only) for bound, only in self._bound if bound is not cb]

    def close(self) -> None:
        self._bound = []
        self._sub.close()
