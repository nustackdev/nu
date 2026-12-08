"""nustd.redis - a private Redis-protocol server and a client to it, as fabrics.

Two halves, each its own module:

- ``nustd.redis.server``: the host brings up the ``valkey-server`` binary
  bundled in the ``valkeylite`` wheel, private to one data dir, on a unix
  socket, so there is a Redis-protocol server without anyone installing one.
  Cross-process kv change notifications ride it
  (``nustd.kv.sqlite_navigator_redis`` and friends).
- ``nustd.redis.client``: a named ``RedisClient`` reached through
  ``RedisRef(name)``, whose terms get, set, list and publish against any
  Redis-protocol server; keys go through an order-preserving codec, values
  through msgpack.

Import the half you need::

    from nustd.redis import client, server

    d = ".nu/redis"
    Cache = client.RedisRef("cache")
    app = nu.With(
        server.server(d),
        client.connect(Cache, server.url_for(d)),
        body=Cache.set(("user", 42), {"name": "Ada"}, ex=60) >> Cache.keys(("user",)),
    )

Importing either pulls nothing beyond the stdlib and nu; ``valkeylite`` is
reached for only when a server starts, ``redis`` when a client opens and
``msgpack`` and the key codec on first use.
"""

from __future__ import annotations

from . import client, server


__all__ = ["client", "server"]
