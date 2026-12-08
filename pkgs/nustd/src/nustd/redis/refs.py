"""The refs of ``nustd.redis``: ``ServerRef`` for the server, ``RedisRef`` for a client.

``ServerRef`` is a plain ``FabricRef``: the address is the fabric type, so
the read is the untagged binding, same as an untagged pool ref. It also
carries the server's fluent surface: ``ServerRef().url()`` and
``Url(ServerRef())`` build the same term.

``RedisRef(name)`` reads the ``RedisClient`` bound under a name, so several
clients live in one tree without meeting, and builds the client's terms.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from nu.context import FabricRef
from nu.lang import UNSET, Nu, Unset
from nu.lang.null import Null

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
from .resources import RedisServer


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.forms.primitives import Bool
    from nu.lang import BoolArg, IntArg, StrArg
    from nu.lang.runtime import Runtime

    from .args import KeyArg
    from .interactions import Ping, Url


__all__ = ["RedisRef", "ServerRef", "client_name"]


def client_name(client: object) -> str | Nu:
    """A client's name: a ``RedisRef``'s name term, a non-empty ``str``, or a term computing it.

    A term is returned as given, never looked into; its value is checked when it
    is evaluated.
    """
    if isinstance(client, RedisRef):
        return client.name
    if isinstance(client, Nu):
        return client
    if isinstance(client, str) and client:
        return client
    raise TypeError(f"a redis client is a RedisRef or its name, a non-empty str, got {client!r}")


class ServerRef(FabricRef):
    """The ``RedisServer`` bound on the Context.

    Notes:
        - Reading it is a lookup and nothing else; the server is not
          contacted.
        - The methods are a convenience over the constructors, each returning
          the same term the matching ``Url(...)`` / ``Ping(...)`` call would.

    Yields:
        The bound ``RedisServer``. NULL when nothing is bound.

    Example:
        With(nustd.redis.server(".vk"), body=ServerRef().ping())
    """

    fabric = RedisServer

    # The interactions import this module, so the imports below are lazy.

    def url(self) -> Url:
        """A ``Url`` read on this server: the ``unix://`` URL clients connect with."""
        from .interactions import Url

        return Url(self)

    def ping(self) -> Ping:
        """A ``Ping`` read on this server: does it answer right now."""
        from .interactions import Ping

        return Ping(self)


class RedisRef(FabricRef):
    """A named Redis client: the ``RedisClient`` bound under its name, and the terms that reach it.

    The name is the tag ``connect`` (or ``local``) binds the client under, so
    several clients live in one tree without meeting. Every term holds this
    ref itself, so one ``RedisRef`` held in a module serves any number of
    terms and trees.

    Args:
        name: the client's name, any non-empty ``str``, or a term yielding
            one, evaluated each time the ref is read.

    Notes:
        - Reading it is a lookup and nothing else: the bound ``RedisClient``,
          or NULL when nothing is bound under the name. A term run against
          an unbound name raises ``RuntimeError`` naming it.
        - Keys are a ``str``, an ``int`` or a tuple (or list) of them,
          stored order preserving; values anything msgpack encodes. See
          ``nustd.redis.codec``.
        - ``exists()`` with no key asks whether a client is bound, as on
          every ``FabricRef``; ``exists(key)`` asks the server about a key.
        - Every argument may be a term. An option left out is cut, so the
          server's own default holds.

    Yields:
        The bound ``RedisClient``, or NULL when nothing is bound for the name.

    Example:
        Cache = nustd.redis.RedisRef("cache")

        app = nu.With(
            nustd.redis.local(Cache, ".nu/redis"),
            body=Cache.set(("user", 42), {"name": "Ada"}) >> Cache.get(("user", 42)),
        )
    """

    fabric = RedisClient

    def __init__(self, name: StrArg) -> None:
        # Children: [fabric, name]. A plain name is checked here, a computed
        # one each time it is evaluated.
        super().__init__(UNSET, client_name(name))

    @property
    def name(self) -> Nu:
        """The client's name, the tag it binds under: the name child, a term."""
        return self._children[1]

    def _binding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        kids = rt.program.children[nid]
        return rt.eval(kids[0]), rt.eval(kids[1])

    async def _abinding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        kids = rt.program.children[nid]
        return await rt.aeval(kids[0]), await rt.aeval(kids[1])

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children[0], children[1]

        def thunk(rt: Runtime) -> object:
            f = fabric(rt)
            name = cast("str", client_name(name_of(rt)))
            if rt.ctx.has(f, name):
                return rt.ctx.get(f, name)
            return Null(name)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, name_of = children[0], children[1]

        async def athunk(rt: Runtime) -> object:
            f = await fabric(rt)
            name = cast("str", client_name(await name_of(rt)))
            if rt.ctx.has(f, name):
                return rt.ctx.get(f, name)
            return Null(name)

        return athunk

    # --- reads --------------------------------------------------------------

    def get(self, key: KeyArg, default: object = UNSET) -> RedisGet:
        """The value under ``key``, or ``default`` (None when left out) when missing; see ``RedisGet``."""
        return RedisGet(self, key, default)

    def exists(self, key: KeyArg | Unset = UNSET) -> Bool | RedisExists:  # type: ignore[override]
        """Whether ``key`` holds a value; left out, whether a client is bound. See ``RedisExists``."""
        if key is UNSET:
            return super().exists()
        return RedisExists(self, key)

    def ttl(self, key: KeyArg) -> RedisTtl:
        """Seconds until ``key`` expires, -1 never, -2 missing; see ``RedisTtl``."""
        return RedisTtl(self, key)

    def keys(self, prefix: KeyArg | Unset = UNSET) -> RedisKeys:
        """Every key, or every key under a tuple prefix, in key order; see ``RedisKeys``."""
        return RedisKeys(self, prefix)

    # --- writes -------------------------------------------------------------

    def set(
        self,
        key: KeyArg,
        value: object,
        *,
        ex: IntArg | Unset = UNSET,
        nx: BoolArg | Unset = UNSET,
    ) -> RedisSet:
        """Store ``value`` under ``key``, yielding whether it was written; see ``RedisSet``."""
        return RedisSet(self, key, value, ex, nx)

    def delete(self, *keys: KeyArg) -> RedisDelete:
        """Remove ``keys``, yielding how many were there; see ``RedisDelete``."""
        return RedisDelete(self, *keys)

    def expire(self, key: KeyArg, seconds: IntArg) -> RedisExpire:
        """Expire ``key`` in ``seconds``, yielding whether it exists; see ``RedisExpire``."""
        return RedisExpire(self, key, seconds)

    def publish(self, channel: StrArg, message: object) -> RedisPublish:
        """Publish ``message`` on ``channel``, yielding how many got it; see ``RedisPublish``."""
        return RedisPublish(self, channel, message)
