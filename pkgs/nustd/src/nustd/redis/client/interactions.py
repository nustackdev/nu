"""The client interactions of ``nustd.redis``: each runs one ``RedisClient`` method.

Every one takes the client slot, a ``RedisRef``, as child 0 and the call's
arguments after it, each a term or a literal. A read is a ``ScalarQuery``. A
change is a ``ScalarAction`` that declares it mutates the client slot, so the
effect analysis orders it before the reads after it, and yields what Redis
answers (whether a ``set`` wrote, how many keys a ``delete`` removed, how many
subscribers a ``publish`` reached).

An option left out is not a child at all, so the fabric's own default holds;
the node's ``kw`` field names the trailing children that go in as keywords.

A sync run calls the sync client, an async run the async one.

=============  =====================================  ============
atom           slots                                  sort
=============  =====================================  ============
RedisGet       (client, key[, default])               ScalarQuery
RedisExists    (client, key)                          ScalarQuery
RedisTtl       (client, key)                          ScalarQuery
RedisKeys      (client[, prefix])                     ScalarQuery
RedisSet       (client, key, value[, ex][, nx])       ScalarAction
RedisDelete    (client, *keys)                        ScalarAction
RedisExpire    (client, key, seconds)                 ScalarAction
RedisPublish   (client, channel, message)             ScalarAction
=============  =====================================  ============
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.engine.structure import Declared
from nu.lang import UNSET, Nu, ScalarAction, ScalarQuery
from nu.lang.null import is_null

from .fabric import RedisClient


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "RedisDelete",
    "RedisExists",
    "RedisExpire",
    "RedisGet",
    "RedisKeys",
    "RedisPublish",
    "RedisSet",
    "RedisTtl",
]


def _client_node(client: object) -> Nu:
    """The client slot, a term such as a ``RedisRef``; anything else is refused."""
    if not isinstance(client, Nu):
        msg = (
            f"the client slot is a term, such as a RedisRef, got {client!r}: "
            "build redis terms from the ref, as ref.get(key)"
        )
        raise TypeError(msg)
    return client


def _client_of(value: object) -> RedisClient:
    """The open client behind the slot's value; NULL means nothing was bound."""
    if is_null(value) or value is None:
        name = value.hint if is_null(value) else ""
        msg = (
            f"no redis client {name!r} is bound on the Context; "
            f"wrap the tree in nustd.redis.client.connect({name!r}, url) or nustd.redis.client.local({name!r}, data_dir)"
        )
        raise RuntimeError(msg)
    if not isinstance(value, RedisClient):
        msg = f"the client slot yielded {type(value).__name__}, not a RedisClient"
        raise TypeError(msg)
    return value


def _options(**options: object) -> tuple[tuple[object, ...], tuple[str, ...]]:
    """The children and keyword names of the options given, in order; UNSET ones cut."""
    given = {k: v for k, v in options.items() if v is not UNSET}
    return tuple(given.values()), tuple(given)


class _ClientCall:
    """Compiles to ``client.<method>(*args, **kw)``, ``a<method>`` on the async path.

    Children: the client slot, the positional arguments, then one child per
    name in ``kw``.
    """

    method: ClassVar[str]
    kw: tuple[str, ...] = ()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        client, *rest = children
        n_pos = len(rest) - len(self.kw)
        pos, kws = rest[:n_pos], tuple(zip(self.kw, rest[n_pos:], strict=True))
        method = self.method

        def thunk(rt: Runtime) -> object:
            c = _client_of(client(rt))
            args = [a(rt) for a in pos]
            kwargs = {k: v(rt) for k, v in kws}
            return getattr(c, method)(*args, **kwargs)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        client, *rest = children
        n_pos = len(rest) - len(self.kw)
        pos, kws = rest[:n_pos], tuple(zip(self.kw, rest[n_pos:], strict=True))
        method = "a" + self.method

        async def athunk(rt: Runtime) -> object:
            c = _client_of(await client(rt))
            args = [await a(rt) for a in pos]
            kwargs = {k: await v(rt) for k, v in kws}
            return await getattr(c, method)(*args, **kwargs)

        return athunk


class _ClientRead(_ClientCall, ScalarQuery):
    """A read through the client: the server is asked, nothing changes."""


class _ClientWrite(_ClientCall, ScalarAction):
    """A change through the client: a write to the client slot that yields Redis's answer."""

    _mutates = Declared(value=frozenset({0}), name="mutates")


# --- reads ------------------------------------------------------------------


class RedisGet(_ClientRead):
    """The value stored under a key, or a default when the key is missing.

    Args:
        client: the client slot, a ``RedisRef``.
        key: a ``str``, an ``int``, or a tuple or list of them.
        default: what a missing key yields. Left out, None.

    Yields:
        The value as msgpack decodes it (a tuple stored comes back a list).

    Example:
        Cache.get(("user", 42), default={})
    """

    method = "get"

    def __init__(self, client: object, key: object, default: object = UNSET) -> None:
        values, self.kw = _options(default=default)
        super().__init__(_client_node(client), key, *values)


class RedisExists(_ClientRead):
    """Whether a key holds a value.

    Args:
        client: the client slot, a ``RedisRef``.
        key: the key.

    Yields:
        True or False.

    Example:
        Cache.exists("token")
    """

    method = "exists"

    def __init__(self, client: object, key: object) -> None:
        super().__init__(_client_node(client), key)


class RedisTtl(_ClientRead):
    """Seconds until a key expires, Redis's ``TTL``.

    Args:
        client: the client slot, a ``RedisRef``.
        key: the key.

    Yields:
        An int: the seconds left, -1 for a key that never expires, -2 for a
        missing key.

    Example:
        Cache.ttl("token")
    """

    method = "ttl"

    def __init__(self, client: object, key: object) -> None:
        super().__init__(_client_node(client), key)


class RedisKeys(_ClientRead):
    """The keys stored, all of them or those under a prefix, in key order.

    Args:
        client: the client slot, a ``RedisRef``.
        prefix: a key whose components every listed key starts with, whole
            components only: ``"user"`` lists ``"user"`` and ``("user", 42)``,
            not ``"username"``. Left out, every key.

    Notes:
        - A ``SCAN``, not ``KEYS``: the server is never blocked, and a key
          written or removed while it runs may or may not be listed.
        - Keys the key codec did not write are skipped.

    Yields:
        A list of keys, each decoded as ``get`` takes it: a bare ``str`` or
        ``int`` for a one-part key, a tuple otherwise.

    Example:
        Cache.keys(("user",))
    """

    method = "keys"

    def __init__(self, client: object, prefix: object = UNSET) -> None:
        values, self.kw = _options(prefix=prefix)
        super().__init__(_client_node(client), *values)


# --- writes -----------------------------------------------------------------


class RedisSet(_ClientWrite):
    """Stores a value under a key, Redis's ``SET``.

    Args:
        client: the client slot, a ``RedisRef``.
        key: the key.
        value: anything msgpack encodes: None, bool, int, float, str,
            bytes, lists and dicts of them.
        ex: seconds until the key expires. Left out, never.
        nx: only write when the key is missing. Left out, False.

    Yields:
        True when the value was written; False when ``nx`` found the key
        already there.

    Example:
        Cache.set("token", "abc", ex=60)
    """

    method = "set"

    def __init__(
        self,
        client: object,
        key: object,
        value: object,
        ex: object = UNSET,
        nx: object = UNSET,
    ) -> None:
        values, self.kw = _options(ex=ex, nx=nx)
        super().__init__(_client_node(client), key, value, *values)


class RedisDelete(_ClientWrite):
    """Removes keys, Redis's ``DEL``.

    Args:
        client: the client slot, a ``RedisRef``.
        *keys: the keys; none removes nothing.

    Yields:
        How many of them were there.

    Example:
        Cache.delete("token", ("user", 42))
    """

    method = "delete"

    def __init__(self, client: object, *keys: object) -> None:
        super().__init__(_client_node(client), *keys)


class RedisExpire(_ClientWrite):
    """Sets a key to expire in some seconds, Redis's ``EXPIRE``.

    Args:
        client: the client slot, a ``RedisRef``.
        key: the key.
        seconds: how long it lives from now.

    Yields:
        True, or False when the key is missing.

    Example:
        Cache.expire("token", 30)
    """

    method = "expire"

    def __init__(self, client: object, key: object, seconds: object) -> None:
        super().__init__(_client_node(client), key, seconds)


class RedisPublish(_ClientWrite):
    """Publishes a message on a channel, Redis's ``PUBLISH``.

    Args:
        client: the client slot, a ``RedisRef``.
        channel: the channel, a plain ``str``: not a key, so not encoded.
        message: anything msgpack encodes; subscribers get its msgpack bytes.

    Yields:
        How many subscribers received it.

    Example:
        Bus.publish("events", {"kind": "saved", "id": 7})
    """

    method = "publish"

    def __init__(self, client: object, channel: object, message: object) -> None:
        super().__init__(_client_node(client), channel, message)
