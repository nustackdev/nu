"""Presets of the client: bind one to a url, or run a private server and a client to it.

``connect(ref, url)`` binds a ``RedisClient`` under a ``RedisRef``'s name;
``local(ref, data_dir)`` is a private server and a client to it, in one::

    from nustd.redis import client

    Cache = client.RedisRef("cache")
    app = client.local(Cache, ".nu/redis", body=Cache.get("token"))
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide, With
from nu.lang import UNSET, Unset
from nustd.redis.server.presets import server, url_for

from .fabric import RedisClient
from .refs import client_name


if TYPE_CHECKING:
    from nu.lang import Nu, StrArg
    from nustd.pathlib import PathLikeArg

    from .refs import RedisRef


__all__ = ["connect", "local"]


def connect(client: RedisRef | StrArg, url: StrArg, *, body: Nu | Unset = UNSET) -> Provide:
    """Binds a ``RedisClient`` to the server at ``url`` under a client's name.

    Args:
        client: the client the binding answers to, its ``RedisRef`` or its
            name.
        url: the server's URL: ``redis://host:port/db``, ``rediss://...`` or
            ``unix:///path.sock``. May be a term, as ``url_for`` builds.
        body: the tree that runs with the client open. Left out, the
            bracket takes one from ``With``.

    Notes:
        - Opening the bracket contacts nothing; the first command connects.

    Yields:
        A ``Provide`` bracket binding the ``RedisClient`` under the name.

    Example:
        nustd.redis.client.connect(Cache, "redis://localhost:6379/0", body=Cache.get("token"))
    """
    return Provide(RedisClient, kwargs={"url": url}, tag=client_name(client), body=body)


def local(client: RedisRef | StrArg, data_dir: PathLikeArg, *, body: Nu | Unset = UNSET) -> With:
    """A private server for ``data_dir`` and a client to it, for the body's duration.

    Args:
        client: the client the binding answers to, its ``RedisRef`` or its
            name.
        data_dir: the server's dir, as ``server`` takes it.
        body: the tree that runs with both open. Left out, the bracket takes
            one from ``With``.

    Notes:
        - ``With(server(data_dir), connect(client, url_for(data_dir)))``: the
          server is answering before the client is bound, and stopped after
          it is closed. The server is bound untagged, as ``server`` binds it.

    Yields:
        A ``With`` bracket binding the ``RedisServer`` and the ``RedisClient``.

    Example:
        nustd.redis.client.local(Cache, ".nu/redis", body=Cache.set("token", "abc"))
    """
    return With(server(data_dir), connect(client, url_for(data_dir)), body=body)
