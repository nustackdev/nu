"""nustd.redis.client - a named client to a Redis-protocol server, and its flat terms.

- ``RedisRef(name)`` - a named client; its terms are ``get``, ``exists``,
  ``ttl``, ``keys`` (reads) and ``set``, ``delete``, ``expire``,
  ``publish`` (changes that yield Redis's answer).
- ``connect(ref, url)`` - binds a ``RedisClient`` under the ref's name;
  ``local(ref, data_dir)`` - a private server (``nustd.redis.server``) and
  a client to it.
- ``RedisClient`` - the fabric, plain Python, sync and async twins.
- ``RedisGet`` ... ``RedisPublish`` - the interactions the ref's terms build.
- ``codec`` - keys are a ``str``, an ``int`` or a tuple (or list) of them,
  stored with an order-preserving codec, so ``keys(prefix)`` lists a tuple
  prefix in key order; values are msgpack.

There is no ``incr``: values are msgpack, not Redis integer strings, so
Redis's ``INCR`` cannot apply to them. Read, add and ``set`` instead.
"""

from __future__ import annotations

from . import codec
from .args import KeyArg
from .fabric import RedisClient
from .interactions import (
    RedisDelete,
    RedisExists,
    RedisExpire,
    RedisGet,
    RedisKeys,
    RedisPublish,
    RedisSet,
    RedisTtl,
)
from .presets import connect, local
from .refs import RedisRef


__all__ = [
    "KeyArg",
    "RedisClient",
    "RedisDelete",
    "RedisExists",
    "RedisExpire",
    "RedisGet",
    "RedisKeys",
    "RedisPublish",
    "RedisRef",
    "RedisSet",
    "RedisTtl",
    "codec",
    "connect",
    "local",
]
