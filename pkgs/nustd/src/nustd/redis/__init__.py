"""nustd.redis - a private Redis-protocol server and a client to it, as fabrics.

Two halves. The server: the host brings up the ``valkey-server`` binary
bundled in the ``valkeylite`` wheel, private to one data dir, on a unix
socket, so there is a Redis-protocol server without anyone installing one.
Cross-process kv change notifications ride it
(``nustd.kv.sqlite_navigator_redis`` and friends). The client: a named
``RedisClient`` reached through ``RedisRef(name)``, whose terms get, set,
list and publish against any Redis-protocol server.

Server:

- ``RedisServer`` - the resource. Setup reaps a server a crashed owner left
  behind, starts a fresh one and returns once it answers ``PING``. Cleanup
  stops it. The keeper the server runs under stops it too if the owner
  dies without cleanup.
- ``ServerRef`` - the fabric ref, with the fluent ``url()`` / ``ping()``.
- ``Url`` / ``Ping`` - the interactions, both reads.
- ``server(data_dir)`` - the preset ``Provide``.
- ``url_for(data_dir)`` / ``socket_path_for(data_dir)`` - the server's
  address as a term, known before it starts (``resources.socket_path_at``
  is the plain function under them, for host side code)::

    d = ".nu/redis"
    app = nu.With(
        nustd.redis.server(d),
        nustd.kv.sqlite_navigator_redis(".nu/kv.sqlite", redis_url=nustd.redis.url_for(d)),
        body=program,
    )

Client:

- ``RedisRef(name)`` - a named client; its terms are ``get``, ``exists``,
  ``ttl``, ``keys`` (reads) and ``set``, ``delete``, ``expire``,
  ``publish`` (changes that yield Redis's answer).
- ``connect(ref, url)`` - binds a ``RedisClient`` under the ref's name;
  ``local(ref, data_dir)`` - a private server and a client to it.
- ``RedisClient`` - the fabric, plain Python, sync and async twins.
- ``RedisGet`` ... ``RedisPublish`` - the interactions the ref's terms build.
- ``codec`` - keys are a ``str``, an ``int`` or a tuple (or list) of them,
  stored with an order-preserving codec, so ``keys(prefix)`` lists a tuple
  prefix in key order; values are msgpack::

    Cache = nustd.redis.RedisRef("cache")
    app = nustd.redis.local(
        Cache,
        ".nu/redis",
        body=Cache.set(("user", 42), {"name": "Ada"}, ex=60)
        >> Cache.keys(("user",)),
    )

There is no ``incr``: values are msgpack, not Redis integer strings, so
Redis's ``INCR`` cannot apply to them. Read, add and ``set`` instead, or
keep a counter in a store that has one.

Importing this module pulls nothing beyond the stdlib and nu; ``valkeylite``
is reached for only when a server starts, ``redis`` when a client opens and
``msgpack`` and the key codec on first use, so a worker that only needs the
URL does not need the extra installed.
"""

from __future__ import annotations

from . import codec, presets
from .args import KeyArg
from .client import (
    RedisDelete,
    RedisExists,
    RedisExpire,
    RedisGet,
    RedisKeys,
    RedisPublish,
    RedisSet,
    RedisTtl,
)
from .fabric import RedisClient
from .interactions import Ping, SocketPathAt, Url
from .presets import connect, local, server, socket_path_for, url_for
from .refs import RedisRef, ServerRef
from .resources import RedisInUse, RedisServer, RedisStartupError


__all__ = [
    "KeyArg",
    "Ping",
    "RedisClient",
    "RedisDelete",
    "RedisExists",
    "RedisExpire",
    "RedisGet",
    "RedisInUse",
    "RedisKeys",
    "RedisPublish",
    "RedisRef",
    "RedisServer",
    "RedisSet",
    "RedisStartupError",
    "RedisTtl",
    "ServerRef",
    "SocketPathAt",
    "Url",
    "codec",
    "connect",
    "local",
    "presets",
    "server",
    "socket_path_for",
    "url_for",
]
