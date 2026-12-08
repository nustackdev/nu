"""Presets of the server: the ``Provide`` that runs it, and its address as terms.

``server(data_dir)`` is the ``Provide`` a host puts at the top of its tree.
``url_for(data_dir)`` is the address that server will listen on, a term that
starts nothing, so whatever talks to it can be built in the same ``With``,
and a worker process can evaluate the same URL on its own::

    d = ".nu/redis"
    app = nu.With(
        nustd.redis.server.server(d),
        nustd.kv.sqlite_navigator_redis(".nu/kv.sqlite", redis_url=nustd.redis.server.url_for(d)),
        body=program,
    )

``With`` opens its brackets in order, so the server is answering before
anything that connects to it, and it is stopped after they have closed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.forms import Str
from nu.lang import UNSET, Unset
from nustd.pathlib import Path

from .interactions import SocketPathAt
from .resources import RedisServer


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import BoolArg, DictArg, FloatArg, NoneArg, Nu, StrArg
    from nustd.pathlib import PathLikeArg


__all__ = ["server", "socket_path_for", "url_for"]


def socket_path_for(data_dir: PathLikeArg) -> Str:
    """The unix socket path the server for ``data_dir`` listens on, as a term.

    Args:
        data_dir: the server's dir; a relative one is taken against the
            working directory of the process the tree runs in.

    Notes:
        - Starts and contacts nothing: the path is a hash of the absolute
          dir, ``/tmp/nu-redis-<hash>.sock``, the one the server derives.
        - ``nustd.redis.server.resources.socket_path_at`` is the plain function
          under it, for a host holding a plain path.

    Yields:
        The socket path, a str.

    Example:
        nustd.redis.server.socket_path_for(".nu/redis")
    """
    return Str(SocketPathAt(Path.of(data_dir).absolute()))


def url_for(data_dir: PathLikeArg, *, socket_path: StrArg | Unset = UNSET) -> Str:
    """The ``unix://`` URL a Redis client reaches the server for ``data_dir`` with, as a term.

    Args:
        data_dir: the server's dir; a relative one is taken against the
            working directory of the process the tree runs in.
        socket_path: the explicit socket the server was started with. Left
            out, the one derived from ``data_dir``.

    Yields:
        The URL, a str.

    Example:
        nustd.kv.sqlite_navigator_redis(".nu/kv.sqlite", redis_url=nustd.redis.server.url_for(".vk"))
    """
    sock = socket_path_for(data_dir) if socket_path is UNSET else socket_path
    return Str("unix://") + sock


def server(
    data_dir: PathLikeArg,
    *,
    socket_path: StrArg | Unset = UNSET,
    logfile: StrArg | NoneArg = "redis.log",
    config: DictArg[str, object] | Unset = UNSET,
    ready_timeout: FloatArg = 10.0,
    grace: FloatArg = 2.0,
    watchdog: BoolArg = True,
    tags: Sequence[object] = (),
    body: Nu | Unset = UNSET,
) -> Provide:
    """Brings up a private Redis-protocol server for ``data_dir`` for the body's duration.

    Args:
        data_dir: the directory the server owns: config, pid file, log. A
            relative one is taken against the working directory of the
            process the tree runs in, as ``url_for`` takes it.
        socket_path: an explicit unix socket path instead of the one derived
            from ``data_dir``. Pass the same one to ``url_for``. Left out,
            the derived one.
        logfile: the server log, relative to ``data_dir`` unless absolute.
            None discards it.
        config: extra server config directives applied over the defaults. Left out,
            none.
        ready_timeout: how long setup waits for the server to answer.
        grace: SIGTERM to SIGKILL escalation window, on stop and on reap.
        watchdog: have the server's keeper stop it if this process dies
            without cleanup.
        tags: tags for the binding, so two servers can be told apart.
        body: the tree that runs with the server up. Left out, the bracket
            takes one from ``With``.

    Notes:
        - Every value but ``tags`` may be a term, read when the bracket opens.
        - No persistence, no TCP port: a unix socket only.
        - A server a crashed owner left in the same dir is reaped first.

    Yields:
        A ``Provide`` bracket binding the ``RedisServer``.

    Example:
        nu.With(nustd.redis.server.server(".vk"), body=program)
    """
    kwargs: dict[str, object] = {
        "data_dir": Path.of(data_dir).absolute(),
        "logfile": logfile,
        "ready_timeout": ready_timeout,
        "grace": grace,
        "watchdog": watchdog,
    }
    if socket_path is not UNSET:
        kwargs["socket_path"] = socket_path
    if config is not UNSET:
        kwargs["config"] = config
    return Provide(RedisServer, kwargs=kwargs, tags=tuple(tags), body=body)
