"""``listen`` -- the server bracket, ready to drop in a ``nu.With`` spec slot."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import UNSET, Unset

from .fabric import SessionProtocol, WebServer


if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from starlette.routing import BaseRoute
    from starlette.websockets import WebSocket

    from nu.lang import BoolArg, FloatArg, IntArg, NoneArg, Nu, StrArg


__all__ = ["listen"]


def listen(
    *,
    session_cls: Callable[[WebSocket], SessionProtocol],
    static: StrArg | NoneArg | Unset = UNSET,
    routes: Sequence[BaseRoute] | Nu = (),
    host: StrArg = "127.0.0.1",
    port: IntArg | NoneArg | Unset = UNSET,
    log_level: StrArg = "warning",
    banner: StrArg = "ws server",
    open_browser: BoolArg = True,
    ready_timeout: FloatArg = 10.0,
    shutdown_timeout: FloatArg = 5.0,
) -> Provide:
    """The bare server bracket: ``Provide(WebServer, kwargs={...})``, no body.

    For hand-assembled trees. Stack it with ``sessions_fold`` to get one live
    arm per connection. Bodyless, so it belongs in a ``nu.With`` spec slot and
    nowhere else -- run standalone it compiles that empty slot to a literal and
    yields None.

    Args:
        session_cls: built once per accepted socket, with the ``WebSocket`` as
            its only argument. Owns the wire format end to end.
        static: the wheel shipping the compiled SPA. Left out, or None,
            serves ``/ws`` alone, for a headless run or a separate vite dev
            server.
        routes: extra Starlette routes, served after ``/ws`` and before the
            SPA mount, or a term yielding them. Opaque to the server.
        host: uvicorn bind host.
        port: the port to bind; taken, the server raises ``PortTaken``
            on the way up. Left out, or None, takes the first free one from
            8080.
        log_level: uvicorn log level. Default silences uvicorn's info chatter
            so only our own ready/stopped banner is printed.
        banner: what the ready and stopped lines call this server.
        open_browser: open the bound URL in the default browser once ready.
        ready_timeout: how long ``asetup`` waits for uvicorn to come up.
        shutdown_timeout: how long ``acleanup`` waits for graceful exit
            before cancelling the task.

    Notes:
        - Every value but ``session_cls`` may be a term: the bracket reads
          them when it opens, so a host or port computed at run time flows
          straight in.

    Example:
        nu.With(
            nustd.ws_server.listen(session_cls=EchoSession, port=8080),
            body=program,
        )
    """
    kwargs: dict[str, object] = {
        "session_cls": session_cls,
        "routes": routes,
        "host": host,
        "log_level": log_level,
        "banner": banner,
        "open_browser": open_browser,
        "ready_timeout": ready_timeout,
        "shutdown_timeout": shutdown_timeout,
    }
    if static is not UNSET:
        kwargs["static"] = static
    if port is not UNSET:
        kwargs["port"] = port
    return Provide(WebServer, kwargs=kwargs)
