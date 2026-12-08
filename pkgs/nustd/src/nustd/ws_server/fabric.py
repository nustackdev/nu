"""``WebServer`` -- the uvicorn lifecycle and the registry of live connections.

Boots uvicorn behind a Starlette app with a ``/ws`` endpoint, any extra routes
the caller hands in, and a static mount, binds itself to the Context, and
stops uvicorn on the way out. It never sees
the program a connection runs: that is a child of the tree, one arm per live
connection, and the protocol on the wire is the session class's business.

The two halves it does own:

- the connection book, ``sid -> _Connection``, holding each live transport and
  whether the program for it has ended. The whole registry is this dict: it is
  process-local, it dies with the process, and the fold reads it directly.
- one ordered channel announcing every move of that book, which is what wakes
  the fold.

The port: a given one is bound as is, and a taken one is a short
``PortTaken`` before uvicorn starts. None takes the first free one from 8080.

uvicorn and starlette (the ``ws_server`` extra) are imported when a server
starts, not here, so the package imports without them: a reader of the
session id or the book's types pays nothing for the server it never runs.
"""

from __future__ import annotations

import asyncio
import errno
import importlib
import socket
import sys
import uuid
import warnings
import webbrowser
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from nu.context import Fabric


if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import BaseRoute
    from starlette.staticfiles import StaticFiles
    from starlette.websockets import WebSocket

    from nu.lang.runtime import Context


__all__ = ["DEFAULT_PORT", "PortTaken", "SessionProtocol", "WebServer"]


#: Where the search for a free port starts when none is given, and how far it goes.
DEFAULT_PORT = 8080
_SCAN = 100


class PortTaken(OSError):  # noqa: N818
    """The port asked for is in use, or none in the scanned range is free."""

    def __init__(self, message: str) -> None:
        super().__init__(errno.EADDRINUSE, message)

    def __str__(self) -> str:
        return self.strerror or ""


def _bindable(host: str, port: int) -> bool:
    """Whether uvicorn could bind ``host:port`` now, probed as it binds it."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE)
    family, kind, proto, _, address = infos[0]
    with socket.socket(family, kind, proto) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(address)
        except OSError as e:
            if e.errno in (errno.EADDRINUSE, errno.EACCES):
                return False
            raise
    return True


def _pick_port(host: str, port: int | None) -> int:
    """The port to serve on: ``port`` if free, else PortTaken; None, the first free from 8080."""
    if port is not None:
        if not _bindable(host, port):
            msg = f"Port {port} on {host} is taken. Pass another port, or none for a free one."
            raise PortTaken(msg)
        return port
    for candidate in range(DEFAULT_PORT, DEFAULT_PORT + _SCAN):
        if _bindable(host, candidate):
            return candidate
    msg = f"No free port on {host} in {DEFAULT_PORT}-{DEFAULT_PORT + _SCAN - 1}. Pass one."
    raise PortTaken(msg)


class SessionProtocol(Protocol):
    """All the server asks of a session: a read loop that ends with the socket.

    The session owns the wire format, so ``run_intake`` returning is what the
    server reads as "this connection is over". A class carrying ``_nu_bind_as``
    is bound under that type inside an arm, otherwise under itself.
    """

    async def run_intake(self) -> None: ...


async def _adrain(task: asyncio.Task) -> None:
    """Await a task we just cancelled, swallowing its outcome and nothing else.

    A plain ``asyncio.wait`` keeps a cancel of ours apart from the task's own,
    so being cancelled while waiting here still ends us.
    """
    await asyncio.wait({task})
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None and not isinstance(exc, Exception):
        raise exc  # uvicorn is on its way out either way; only a process-level exit goes on


def _require_backend() -> None:
    """Import the server's backend, or raise naming the extra that supplies it."""
    try:
        import starlette  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError as exc:
        msg = "nustd.ws_server needs its backend to serve: pip install nustd[ws_server]"
        raise ImportError(msg) from exc


def _bundled_static(package: str) -> Path | None:
    """Resolve the compiled web bundle shipped by ``package``.

    The wheel packages its vite output under ``build/``, so importing the
    package is how the directory is found at runtime. None when the wheel is
    not installed -- the backend still boots headless with only ``/ws``.
    """
    try:
        mod = importlib.import_module(package)
    except ImportError:
        return None
    paths = getattr(mod, "__path__", None)
    if not paths:
        warnings.warn(
            f"`import {package}` resolved to {mod.__file__!r} (a module, not the "
            "bundle package). SPA mount skipped; only /ws is exposed. Rename "
            f"the shadowing file or run from a directory that doesn't shadow "
            f"the `{package}` package.",
            stacklevel=2,
        )
        return None
    build = Path(next(iter(paths))) / "build"
    if not (build / "index.html").exists():
        return None
    return build


#: Vite names everything under ``assets/`` by content hash, so a cached copy is
#: never stale: a new build is a new name.
_IMMUTABLE = "public, max-age=31536000, immutable"
#: Everything else, index.html first, is revalidated on every load (a 304 off
#: the etag when nothing changed), so a new release shows without a hard reload.
_REVALIDATE = "no-cache"


@cache
def _spa_static() -> type[StaticFiles]:
    """The SPA mount class, built on first use so starlette loads with the server."""
    from starlette.exceptions import HTTPException as StarletteHTTPException
    from starlette.staticfiles import StaticFiles

    class _SPAStatic(StaticFiles):
        """StaticFiles that falls back to index.html on 404.

        Lets the browser hit deep URLs (/feed, /portfolio/...) directly: the SPA
        renders the right page from window.location. Hashed assets are cached for
        good; index.html and the unhashed files are revalidated every time.
        """

        async def get_response(self, path: str, scope: object) -> object:
            try:
                response = await super().get_response(path, scope)
            except StarletteHTTPException as e:
                if e.status_code != 404:
                    raise
                response = None
            if response is None or getattr(response, "status_code", 200) == 404:
                path = "index.html"
                response = await super().get_response(path, scope)
            hashed = path.startswith("assets/")
            response.headers["Cache-Control"] = _IMMUTABLE if hashed else _REVALIDATE
            return response

    return _SPAStatic


class _Connection:
    """One live ws connection: its transport, and whether its program has ended.

    Presence in the book is what the fold folds over; ``done`` is what a
    respawned arm reads to become a no-op.
    """

    __slots__ = ("done", "session")

    def __init__(self, session: SessionProtocol) -> None:
        self.session = session
        self.done = False


class _Subscription:
    """One subscriber's handle on the connection channel.

    ``bind`` / ``unbind`` / ``close`` is the whole reactive contract Nu's
    atoms drive, so a plain fan-out object is a first-class change source.
    Closing detaches this handle alone. Callbacks are compared by identity and
    a raising one is dropped -- the far end is usually a queue in a loop that
    may already be gone.
    """

    def __init__(self, channel: _Channel) -> None:
        self._channel = channel
        self._callbacks: list[Callable[[object], None]] = []
        self._closed = False

    def bind(self, cb: Callable[[object], None]) -> None:
        """Register ``cb`` to fire on every event this channel carries."""
        if self._closed:
            return
        if not any(cb is bound for bound in self._callbacks):
            self._callbacks.append(cb)

    def unbind(self, cb: Callable[[object], None]) -> None:
        """Drop a previously bound callback (idempotent, by identity)."""
        self._callbacks = [bound for bound in self._callbacks if bound is not cb]

    def close(self) -> None:
        """Detach from the channel; further ``bind`` calls no-op."""
        if self._closed:
            return
        self._closed = True
        self._callbacks = []
        self._channel._drop(self)

    def _fire(self, event: object) -> None:
        dead: list[Callable[[object], None]] = []
        for cb in tuple(self._callbacks):
            try:
                cb(event)
            except Exception:  # the far end is a dead loop or a dead process
                dead.append(cb)
        if dead:
            self._callbacks = [cb for cb in self._callbacks if not any(cb is gone for gone in dead)]


class _Channel:
    """Fan-out over the one moment the server announces: the book moved.

    Opening and closing ride the same ordered channel, so the two events for
    one sid reach every subscriber in the order they happened. Nothing is
    buffered and nothing is replayed: a subscriber reconciles against the
    book, which already holds whatever landed before it subscribed.
    """

    def __init__(self) -> None:
        self._subs: list[_Subscription] = []

    def subscribe(self) -> _Subscription:
        """A fresh handle, independent of every other subscriber's."""
        sub = _Subscription(self)
        self._subs.append(sub)
        return sub

    def emit(self, event: object) -> None:
        """Announce one sid to everyone currently subscribed."""
        for sub in tuple(self._subs):
            sub._fire(event)

    def _drop(self, sub: _Subscription) -> None:
        self._subs = [s for s in self._subs if s is not sub]


class WebServer(Fabric):
    """Boot a ws server for the body's duration; bind it; stop it on the way out.

    Owns the sockets and nothing else -- there is no ``app`` kwarg, the program
    a connection runs is a child of the tree.

    Args:
        session_cls: built once per accepted socket, with the ``WebSocket`` as
            its only argument. Its ``run_intake`` is what holds the connection
            open, and its ``_nu_bind_as`` is what an arm binds it under.
        static: the importable wheel that ships a compiled SPA under
            ``build/``. None mounts nothing and exposes ``/ws`` alone.
        routes: extra Starlette routes, mounted after ``/ws`` and before the
            SPA mount so they win over its index.html fallback. The server
            serves them as given and knows nothing about what they do.
        port: the port to bind; taken, ``asetup`` raises ``PortTaken``.
            None takes the first free one from 8080.
        log_level: uvicorn log level. Defaults to ``"warning"`` -- we print
            our own ready/stopped banner.
        banner: what the ready and stopped lines call this server.
        ready_timeout: how long ``asetup`` waits for uvicorn to come up.
        shutdown_timeout: how long ``acleanup`` waits for graceful exit
            before cancelling the task.

    Example:
        nu.With(
            nustd.ws_server.listen(session_cls=EchoSession, port=8080),
            body=program,
        )
    """

    # Uvicorn is booted on a task and readiness is awaited, so there is no
    # sync variant: a `Provide(WebServer, ...)` refuses to enter a sync tree.
    async_only = True

    def __init__(
        self,
        *,
        session_cls: Callable[[WebSocket], SessionProtocol],
        static: str | None = None,
        routes: Sequence[BaseRoute] = (),
        host: str = "127.0.0.1",
        port: int | None = None,
        log_level: str = "warning",
        banner: str = "ws server",
        open_browser: bool = True,
        ready_timeout: float = 10.0,
        shutdown_timeout: float = 5.0,
    ) -> None:
        self._session_cls = session_cls
        self._static = static
        self._routes = tuple(routes)
        self._host = host
        self._port = port
        self._log_level = log_level
        self._banner = banner
        self._open_browser = open_browser
        self._ready_timeout = ready_timeout
        self._shutdown_timeout = shutdown_timeout
        self._server: uvicorn.Server | None = None
        self._task: asyncio.Task | None = None
        self._connections: dict[str, _Connection] = {}
        self._channel = _Channel()

    # ---- lifecycle ----------------------------------------------------------

    async def asetup(self, ctx: Context) -> None:
        """Build the Starlette app, boot uvicorn, wait for ``started``.

        A boot failure surfaces here instead of hanging: if the serve task
        finishes before ``server.started`` flips, we re-raise its exception.
        The port is settled first, so a taken one is ``PortTaken`` and not
        uvicorn's traceback.
        """
        del ctx
        _require_backend()
        import uvicorn

        self._port = _pick_port(self._host, self._port)
        config = uvicorn.Config(
            self._build_app(),
            host=self._host,
            port=self._port,
            log_level=self._log_level,
            access_log=False,
            # Pinned rather than "auto", so the server is the same whatever
            # else happens to be installed (uvloop, httptools, wsproto).
            loop="asyncio",
            http="h11",
            ws="websockets-sansio",
            # The app has no startup or shutdown hooks. With the protocol on, a
            # server cancelled mid stop logs the lifespan task's cancel as an
            # error traceback; off, there is nothing to cancel.
            lifespan="off",
        )
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        deadline = asyncio.get_event_loop().time() + self._ready_timeout
        while not server.started and not task.done():
            if asyncio.get_event_loop().time() > deadline:
                # Try to shut down the half-booted server before propagating.
                server.should_exit = True
                task.cancel()
                await _adrain(task)
                msg = f"WebServer failed to start within {self._ready_timeout}s"
                raise TimeoutError(msg)
            await asyncio.sleep(0.05)
        if task.done():
            exc = task.exception()
            if exc is not None:
                raise exc
        self._server = server
        self._task = task
        self._print_ready()
        if self._open_browser:
            webbrowser.open(self._url())

    async def acleanup(self) -> None:
        """Signal ``should_exit``, await graceful stop, fall back to cancel."""
        server = self._server
        task = self._task
        if server is None or task is None:
            return
        server.should_exit = True
        if not task.done():
            # Not ``wait_for``: before 3.12 it hands the result back, and
            # drops the cancel, when the server stops in the same moment
            # this cleanup is cancelled.
            try:
                done, _ = await asyncio.wait({task}, timeout=self._shutdown_timeout)
            except BaseException:
                task.cancel()
                raise
            if not done:
                task.cancel()
                await _adrain(task)
            elif not task.cancelled():
                task.result()  # a server that crashed on the way out says so
        self._server = None
        self._task = None
        self._connections.clear()
        self._print_stopped()

    # ---- the connection book ------------------------------------------------

    def session(self, sid: str) -> SessionProtocol | None:
        """The live transport for ``sid``, or None once the client is gone."""
        conn = self._connections.get(sid)
        return None if conn is None else conn.session

    def live_ids(self) -> list[str]:
        """The sid of every connection currently open, in arrival order."""
        return list(self._connections)

    def is_done(self, sid: str) -> bool:
        """Whether the program for ``sid`` has already ended."""
        conn = self._connections.get(sid)
        return conn is not None and conn.done

    def mark_done(self, sid: str) -> None:
        """Record that the program for ``sid`` has ended. A closed sid is a miss."""
        conn = self._connections.get(sid)
        if conn is not None:
            conn.done = True

    def subscribe(self) -> _Subscription:
        """A handle firing one sid every time a connection opens or closes."""
        return self._channel.subscribe()

    # ---- the http surface ---------------------------------------------------

    def _build_app(self) -> Starlette:
        """The Starlette app: ``/ws``, the caller's routes, then the SPA mount."""
        from starlette.applications import Starlette
        from starlette.routing import Mount, WebSocketRoute

        async def ws_endpoint(ws: WebSocket) -> None:
            # A session lives exactly as long as this coroutine: uvicorn closes
            # the socket the moment the handler returns. So accept, register,
            # drain intake until the client goes away, unregister.
            await ws.accept()
            conn = _Connection(self._session_cls(ws))
            sid = uuid.uuid4().hex
            self._connections[sid] = conn
            self._channel.emit(sid)
            try:
                await conn.session.run_intake()
            finally:
                self._connections.pop(sid, None)
                self._channel.emit(sid)

        routes: list[BaseRoute] = [WebSocketRoute("/ws", ws_endpoint), *self._routes]
        if self._static is not None:
            static_dir = _bundled_static(self._static)
            if static_dir is not None and static_dir.exists():
                routes.append(
                    Mount("/", app=_spa_static()(directory=static_dir, html=True), name="static"),
                )
        return Starlette(routes=routes)

    # ---- banner -------------------------------------------------------------

    def _url(self) -> str:
        host = "localhost" if self._host in ("0.0.0.0", "127.0.0.1") else self._host  # noqa: S104
        return f"http://{host}:{self._port}"

    def _print_ready(self) -> None:
        print(f"{self._banner} running at {self._url()}", file=sys.stdout)  # noqa: T201
        print("Ctrl+C to stop", file=sys.stdout, flush=True)  # noqa: T201

    def _print_stopped(self) -> None:
        print(file=sys.stdout)  # noqa: T201
        print(f"{self._banner} stopped", file=sys.stdout, flush=True)  # noqa: T201

    def __repr__(self) -> str:
        return f"WebServer(host={self._host!r}, port={self._port!r})"
