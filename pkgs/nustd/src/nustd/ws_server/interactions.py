"""Every term that reaches the connection book, and the bracket that opens one.

The four atoms take a ``ServerRef`` in slot 0 and read the ``WebServer`` it
resolves to; with no server bracket open the ref reads NULL and the
atom fails on it like any Python call would. ``SessionFor`` is the bracket an arm runs inside, holding that
connection's transport and its id (``nustd.ws_server.session.SessionId``).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import UNSET, Bracket, Command, ScalarQuery, Unset
from nu.lang.binding import Binding
from nu.lang.null import is_null

from .fabric import WebServer
from .session import SessionId


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from nu.lang import Nu, StrArg
    from nu.lang.runtime import Context, Runtime


__all__ = [
    "LiveSessions",
    "MarkSessionDone",
    "SessionDone",
    "SessionFor",
    "SessionGone",
    "SessionsChanged",
]


_SYNC_UNSUPPORTED = "nustd.ws_server is async-only; use nu.arun"


class SessionGone(LookupError):  # noqa: N818 - a state, not an error kind
    """``SessionFor`` found no live session for its id: the connection closed first.

    Raised only by that lookup, so ``sessions_fold`` can end such an arm
    quietly without swallowing a ``LookupError`` from anywhere else.
    """


class _ServerQuery(ScalarQuery):
    """A read off the ``WebServer`` a ``ServerRef`` in slot 0 resolves to."""

    _requires_async = Declared(value=True, name="requires_async")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk


class LiveSessions(_ServerQuery):
    """The session id of every connection the server currently holds open."""

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        server_thunk = children[0]

        async def athunk(rt: Runtime) -> object:
            server = await server_thunk(rt)
            return server.live_ids()

        return athunk


class SessionsChanged(_ServerQuery):
    """Subscribe to connections opening and closing, on one ordered channel.

    Both moments ride the same subscription, so the open and the close of one
    sid can never be seen out of order. Nothing else emits on it, so a write
    into the registry does not wake whoever is bound.
    """

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        server_thunk = children[0]

        async def athunk(rt: Runtime) -> object:
            server = await server_thunk(rt)
            return server.subscribe()

        return athunk


class SessionDone(_ServerQuery):
    """Whether the program of the connection at slot 1 has already ended.

    False for a sid the server does not hold: a closed socket has no arm
    left to guard.
    """

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        server_thunk, sid_thunk = children[0], children[1]

        async def athunk(rt: Runtime) -> object:
            server = await server_thunk(rt)
            sid = await sid_thunk(rt)
            return server.is_done(sid)

        return athunk


class MarkSessionDone(Command):
    """Record that the program of the connection at slot 1 has ended.

    A sid the server does not hold is a plain miss: nothing is created and
    nothing is announced. A NULL server or sid raises, as any write does.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            raise RuntimeError(_SYNC_UNSUPPORTED)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        server_thunk, sid_thunk = children[0], children[1]

        async def athunk(rt: Runtime) -> None:
            server = await server_thunk(rt)
            sid = await sid_thunk(rt)
            if is_null(server) or is_null(sid):
                msg = "cannot write with a NULL operand"
                raise ValueError(msg)
            server.mark_done(sid)

        return athunk


class SessionFor(Bracket):
    """Bind the ws transport and the id of the connection this arm belongs to.

    Looks the live session for ``sid`` up in the server's connection book and
    binds it under the session class's ``_nu_bind_as`` -- the abstract type
    the protocol's terms ask for -- falling back to the concrete class when
    there is none. ``sid`` itself goes in a frame of its own under
    ``SessionId``, so the body reads it as ``SessionId.sid``. Nothing is torn
    down: the server owns the session and the endpoint closes it.

    Args:
        body: the tree that runs with the session bound.
        sid: this arm's session id, any Nu yielding it (the ref the fold
            hands its lambda). Evaluated on entry.
    """

    def __init__(self, body: Nu | Unset = UNSET, *, sid: StrArg) -> None:
        self._binding = Binding.of(SessionId)
        super().__init__(body, sid)

    @asynccontextmanager
    async def _aopen(self, ctx: Context, sid: str) -> AsyncIterator[Context]:
        if is_null(sid):
            msg = "SessionFor got a NULL session id; it runs inside the fold"
            raise LookupError(msg)
        session = ctx.get(WebServer).session(sid)
        if session is None:
            # Transiently reachable: the browser can go away between the
            # fold's pass reading the book and this arm starting. The arm
            # raises SessionGone, ``sessions_fold`` ends it quietly, and the
            # next pass has no element to respawn.
            msg = f"no live ws session for {sid!r}"
            raise SessionGone(msg)
        cls = type(session)
        yield self._binding.push(ctx.bind(getattr(cls, "_nu_bind_as", None) or cls, session), sid)
