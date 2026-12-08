"""The interactions of the ``nustd.redis`` fabric.

Two reads over one ``RedisServer``: ``Url`` and ``Ping``. One pure step
with no server: ``SocketPathAt``, the address a dir's server listens on. Starting and
stopping are not interactions. The server's whole lifecycle is its ``Provide``
bracket, because everything that
talks to it (a kv stack's publisher and observer) is bound inside that bracket
and a server stopped mid-body would pull the floor out from under them.

The server address is a **child**, never a field, so it can come from any Ref
or query.

============  ===========  ===========
atom          slots        sort
============  ===========  ===========
Url           (server,)    ScalarQuery
Ping          (server,)    ScalarQuery
SocketPathAt  (data_dir,)  ScalarQuery
============  ===========  ===========
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import UNSET, Nu, ScalarQuery, Unset
from nu.lang.null import is_null

from .refs import ServerRef
from .resources import RedisServer, socket_path_at


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["Ping", "SocketPathAt", "Url"]


def _server_node(server: Nu | Unset) -> Nu:
    """The server slot: whatever was passed, or the untagged ``ServerRef``."""
    return ServerRef() if server is UNSET else server


def _require_server(value: object) -> RedisServer:
    """Unwrap the server slot's value, refusing NULL with a usable message."""
    if is_null(value) or value is None:
        msg = "no RedisServer is bound on the Context; wrap the tree in nustd.redis.server.server(...)"
        raise RuntimeError(msg)
    if not isinstance(value, RedisServer):
        msg = f"the server slot yielded {type(value).__name__}, not a RedisServer"
        raise TypeError(msg)
    return value


class Url(ScalarQuery):
    """The ``unix://`` URL a Redis client reaches the bound server with.

    Args:
        server: the node yielding the ``RedisServer``. Defaults to the
            untagged ``ServerRef``.

    Notes:
        - The same string ``nustd.redis.server.url_for(data_dir)`` yields without a
          server, which is what a kv preset built beside the server needs.
          This read is for the tree that wants it from the bound server itself.
        - A pure read; the server is not contacted.

    Yields:
        The URL, a str.

    Example:
        With(nustd.redis.server.server(".vk"), body=Print(STDOUT, Url()))
    """

    def __init__(self, server: Nu | Unset = UNSET) -> None:
        super().__init__(_server_node(server))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the sync url thunk."""

        def thunk(rt: Runtime) -> object:
            return _require_server(children[0](rt)).url

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the async url thunk."""

        async def athunk(rt: Runtime) -> object:
            return _require_server(await children[0](rt)).url

        return athunk


class Ping(ScalarQuery):
    """Whether the bound server answers a ``PING`` right now.

    Args:
        server: the node yielding the ``RedisServer``. Defaults to the
            untagged ``ServerRef``.

    Notes:
        - A real round trip over the unix socket, not a process check, so a
          wedged server reads False.
        - Never raises for a dead server; that is what False is for.

    Yields:
        True or False.

    Example:
        With(nustd.redis.server.server(".vk"), body=Ping())
    """

    def __init__(self, server: Nu | Unset = UNSET) -> None:
        super().__init__(_server_node(server))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the sync ping thunk."""

        def thunk(rt: Runtime) -> object:
            return _require_server(children[0](rt)).ping()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the async ping thunk."""

        async def athunk(rt: Runtime) -> object:
            return await _require_server(await children[0](rt)).aping()

        return athunk


class SocketPathAt(ScalarQuery):
    """The unix socket path the server for an absolute data dir listens on.

    Args:
        data_dir: the node yielding the dir, absolute already: a relative one
            would be taken against the host's working directory, not the
            process the tree runs in. ``nustd.redis.server.socket_path_for`` makes
            it absolute first.

    Notes:
        - Pure: a hash of the normalized path, the same one the server
          derives, so no server is contacted or needed.

    Yields:
        The socket path, a str.

    Example:
        SocketPathAt(nustd.pathlib.Path.of(".vk").absolute())
    """

    def __init__(self, data_dir: object) -> None:
        super().__init__(data_dir)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the sync socket path thunk."""

        def thunk(rt: Runtime) -> object:
            return socket_path_at(children[0](rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        """Build the async socket path thunk."""

        async def athunk(rt: Runtime) -> object:
            return socket_path_at(await children[0](rt))

        return athunk
