"""How ``nustd.redis`` turns keys and values into the bytes Redis stores.

Keys go through ``virtuals_binary_codec.BinaryKeyCodec``, the order-preserving
codec of tuples of ``str`` and ``int``. Values go through msgpack. One module,
so the client's every read and write agrees on both.

- **Keys.** A key is a ``str``, an ``int`` or a tuple (or list) of them.
  A lone ``str`` or ``int`` is stored as a 1-tuple and read back as the bare
  value, so ``"a"`` round trips as ``"a"`` and ``("user", 42)`` as
  ``("user", 42)``. A list is the same key as the tuple with its items, since
  terms often yield lists. ``bool``, ``float``, ``None``, ``bytes``, nested
  tuples and the empty tuple are refused with ``TypeError`` or the codec's
  ``EncodeError``.
- **Order.** Encoded keys sort as the tuples do, ints numerically, so a
  sorted listing is a listing in key order.
- **Prefixes.** The encoding of a tuple is a byte prefix of the encoding of
  every longer tuple that starts with it, so ``SCAN MATCH`` over the encoded
  prefix (glob specials escaped) plus ``*`` lists a tuple prefix's keys. A
  prefix matches whole components: ``("us",)`` does not match ``("user",)``.
- **Values.** msgpack, binary safe (``use_bin_type``), so ``bytes`` stay
  ``bytes`` and ``str`` stays ``str``. A tuple comes back a list.

``msgpack`` and ``virtuals_binary_codec`` load on first use, so importing
``nustd.redis`` needs neither.
"""

from __future__ import annotations

import functools
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from virtuals_binary_codec import BinaryKeyCodec


__all__ = [
    "decode_key",
    "decode_value",
    "encode_key",
    "encode_value",
    "match_pattern",
    "normalize_key",
]


_EXTRA = "pip install nustd[redis]"
_GLOB_SPECIALS = frozenset(b"*?[]\\")


@functools.cache
def _keys() -> BinaryKeyCodec:
    try:
        from virtuals_binary_codec import BinaryKeyCodec
    except ImportError as exc:
        msg = f"nustd.redis keys need virtuals-binary-codec: {_EXTRA}"
        raise ImportError(msg) from exc
    return BinaryKeyCodec()


def _msgpack():  # noqa: ANN202 - the module
    try:
        import msgpack
    except ImportError as exc:
        msg = f"nustd.redis values need msgpack: {_EXTRA}"
        raise ImportError(msg) from exc
    return msgpack


def normalize_key(key: object) -> tuple[str | int, ...]:
    """The tuple a key is stored as: a ``str`` or ``int`` alone is a 1-tuple, a list a tuple.

    Raises:
        TypeError: for anything else at the top, or a ``bool`` component,
            which the codec would store as an int.
    """
    if isinstance(key, bool):
        msg = f"a redis key is a str, an int or a tuple of them, got a bool: {key!r}"
        raise TypeError(msg)
    if isinstance(key, (str, int)):
        return (key,)
    if isinstance(key, (tuple, list)):
        for part in key:
            if isinstance(part, bool):
                msg = f"a redis key component is a str or an int, got a bool in {key!r}"
                raise TypeError(msg)
        return tuple(key)
    msg = f"a redis key is a str, an int or a tuple of them, got {type(key).__name__}: {key!r}"
    raise TypeError(msg)


def encode_key(key: object) -> bytes:
    """The bytes Redis stores ``key`` under; order preserving.

    Raises:
        TypeError: a key of the wrong shape, see ``normalize_key``.
        virtuals_binary_codec.EncodeError: a component the codec refuses
            (a float, None, a nested tuple, an empty key, an int out of
            64-bit range).
    """
    return _keys().encode(normalize_key(key))


def decode_key(raw: bytes) -> tuple[str | int, ...] | str | int:
    """The key ``raw`` encodes: a 1-tuple comes back as its one element."""
    key = _keys().decode(raw)
    return key[0] if len(key) == 1 else key


def match_pattern(prefix: object) -> bytes:
    r"""The ``SCAN MATCH`` glob for every key whose tuple starts with ``prefix``.

    The encoded prefix with Redis glob specials (``*?[]\``) escaped, then
    ``*``. Includes the key equal to the prefix itself.
    """
    out = bytearray()
    for byte in encode_key(prefix):
        if byte in _GLOB_SPECIALS:
            out.append(0x5C)  # backslash
        out.append(byte)
    out += b"*"
    return bytes(out)


def encode_value(value: object) -> bytes:
    """The msgpack bytes of ``value``."""
    return _msgpack().packb(value, use_bin_type=True)


def decode_value(raw: bytes) -> object:
    """The value msgpack bytes hold; a tuple stored comes back a list."""
    return _msgpack().unpackb(raw, raw=False)
