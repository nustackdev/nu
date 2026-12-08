"""nustd.redis.server - a private Redis-protocol server, as a fabric.

- ``RedisServer`` - the resource. Setup reaps a server a crashed owner left
  behind, starts a fresh one and returns once it answers ``PING``. Cleanup
  stops it. The keeper the server runs under stops it too if the owner
  dies without cleanup.
- ``ServerRef`` - the fabric ref, with the fluent ``url()`` / ``ping()``.
- ``Url`` / ``Ping`` / ``SocketPathAt`` - the interactions, all reads.
- ``server(data_dir)`` - the preset ``Provide``.
- ``url_for(data_dir)`` / ``socket_path_for(data_dir)`` - the server's
  address as a term, known before it starts (``resources.socket_path_at``
  is the plain function under them, for host side code).
"""

from __future__ import annotations

from .interactions import Ping, SocketPathAt, Url
from .presets import server, socket_path_for, url_for
from .refs import ServerRef
from .resources import RedisInUse, RedisServer, RedisStartupError, socket_path_at


__all__ = [
    "Ping",
    "RedisInUse",
    "RedisServer",
    "RedisStartupError",
    "ServerRef",
    "SocketPathAt",
    "Url",
    "server",
    "socket_path_at",
    "socket_path_for",
    "url_for",
]
