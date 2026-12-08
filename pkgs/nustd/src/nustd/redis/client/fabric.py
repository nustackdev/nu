"""``RedisClient``: the fabric that holds the connections to one Redis-protocol server.

Plain Python at the fabric's edge: every method takes plain values, encodes
keys and values with ``nustd.redis.client.codec`` and talks bytes to the server. The
sync methods use a ``redis.Redis``, the ``a``-prefixed twins a
``redis.asyncio.Redis``; both come from the one URL and pool their own
connections.

``redis`` is imported at setup, so importing this module needs nothing
installed beyond nu.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from nu.context import Fabric
from nu.lang import UNSET

from .codec import decode_key, decode_value, encode_key, encode_value, match_pattern


if TYPE_CHECKING:
    from collections.abc import Iterable

    import redis
    import redis.asyncio

    from nu.lang.runtime import Context


__all__ = ["RedisClient"]


# Keys a SCAN asks for per round trip: a hint to the server, not a limit.
_SCAN_COUNT = 1000


def _decoded(raws: Iterable[bytes]) -> list[object]:
    """The keys ``raws`` encode, in key order; keys the codec did not write are skipped."""
    from virtuals_binary_codec import DecodeError

    out = []
    for raw in sorted(set(raws)):
        with contextlib.suppress(DecodeError):
            out.append(decode_key(raw))
    return out


class RedisClient(Fabric):
    """A client to one Redis-protocol server, open for a bracket's span.

    Bound under a name by ``nustd.redis.client.connect`` (or ``local``) and reached
    through ``RedisRef(name)``, whose terms call the methods below.

    Args:
        url: the server's URL: ``redis://host:port/db``, ``rediss://...`` or
            ``unix:///path.sock`` (what ``nustd.redis.server.url_for`` builds).

    Notes:
        - Setup builds both clients and contacts nothing; the first command
          connects. Cleanup closes both.
        - Bytes in and out: keys through the ordered key codec, values
          through msgpack, channels as plain strings.
    """

    def __init__(self, *, url: str) -> None:
        self.url = url
        self._sync: redis.Redis | None = None
        self._async: redis.asyncio.Redis | None = None

    # --- lifecycle -------------------------------------------------------

    def setup(self, ctx: Context | None) -> None:
        """Build the sync and async clients; nothing connects until used."""
        try:
            import redis
            import redis.asyncio
        except ImportError as exc:
            msg = "nustd.redis needs the redis client: pip install nustd[redis]"
            raise ImportError(msg) from exc
        self._sync = redis.Redis.from_url(self.url)
        self._async = redis.asyncio.Redis.from_url(self.url)

    def cleanup(self) -> None:
        """Close the sync client; the async one was never used under a sync run."""
        client, self._sync = self._sync, None
        self._async = None
        if client is not None:
            client.close()

    async def acleanup(self) -> None:
        """Close both clients."""
        aclient, self._async = self._async, None
        try:
            if aclient is not None:
                await aclient.aclose()
        finally:
            self.cleanup()

    @property
    def sync(self) -> redis.Redis:
        """The sync ``redis.Redis``; raises outside the bracket."""
        if self._sync is None:
            msg = "the RedisClient is not open: use it inside its bracket"
            raise RuntimeError(msg)
        return self._sync

    @property
    def aio(self) -> redis.asyncio.Redis:
        """The async ``redis.asyncio.Redis``; raises outside the bracket."""
        if self._async is None:
            msg = "the RedisClient is not open: use it inside its bracket"
            raise RuntimeError(msg)
        return self._async

    # --- reads -----------------------------------------------------------

    def get(self, key: object, default: object = None) -> object:
        """The value under ``key``, or ``default`` when it is missing."""
        raw = self.sync.get(encode_key(key))
        return default if raw is None else decode_value(raw)

    async def aget(self, key: object, default: object = None) -> object:
        """Async ``get``."""
        raw = await self.aio.get(encode_key(key))
        return default if raw is None else decode_value(raw)

    def exists(self, key: object) -> bool:
        """Whether ``key`` holds a value."""
        return bool(self.sync.exists(encode_key(key)))

    async def aexists(self, key: object) -> bool:
        """Async ``exists``."""
        return bool(await self.aio.exists(encode_key(key)))

    def ttl(self, key: object) -> int:
        """Seconds until ``key`` expires: -1 when it never does, -2 when it is missing."""
        return int(self.sync.ttl(encode_key(key)))

    async def attl(self, key: object) -> int:
        """Async ``ttl``."""
        return int(await self.aio.ttl(encode_key(key)))

    def keys(self, prefix: object = UNSET) -> list[object]:
        """Every key, or every key under a tuple prefix, in key order."""
        pattern = b"*" if prefix is UNSET else match_pattern(prefix)
        return _decoded(self.sync.scan_iter(match=pattern, count=_SCAN_COUNT))

    async def akeys(self, prefix: object = UNSET) -> list[object]:
        """Async ``keys``."""
        pattern = b"*" if prefix is UNSET else match_pattern(prefix)
        return _decoded([raw async for raw in self.aio.scan_iter(match=pattern, count=_SCAN_COUNT)])

    # --- writes ----------------------------------------------------------

    def set(self, key: object, value: object, ex: int | None = None, nx: bool = False) -> bool:
        """Store ``value`` under ``key``; False when ``nx`` found the key taken."""
        return bool(self.sync.set(encode_key(key), encode_value(value), ex=ex, nx=nx))

    async def aset(
        self, key: object, value: object, ex: int | None = None, nx: bool = False
    ) -> bool:
        """Async ``set``."""
        return bool(await self.aio.set(encode_key(key), encode_value(value), ex=ex, nx=nx))

    def delete(self, *keys: object) -> int:
        """Remove ``keys``; the number that were there."""
        if not keys:
            return 0
        return int(self.sync.delete(*(encode_key(k) for k in keys)))

    async def adelete(self, *keys: object) -> int:
        """Async ``delete``."""
        if not keys:
            return 0
        return int(await self.aio.delete(*(encode_key(k) for k in keys)))

    def expire(self, key: object, seconds: int) -> bool:
        """Expire ``key`` in ``seconds``; False when it is missing."""
        return bool(self.sync.expire(encode_key(key), seconds))

    async def aexpire(self, key: object, seconds: int) -> bool:
        """Async ``expire``."""
        return bool(await self.aio.expire(encode_key(key), seconds))

    def publish(self, channel: str, message: object) -> int:
        """Publish ``message`` on ``channel``; the number of subscribers that got it."""
        return int(self.sync.publish(channel, encode_value(message)))

    async def apublish(self, channel: str, message: object) -> int:
        """Async ``publish``."""
        return int(await self.aio.publish(channel, encode_value(message)))
