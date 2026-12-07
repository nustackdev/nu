"""A kv leaf as a full text doc: its paths to the fabric's bytes and back.

A doc's ``id`` is the leaf's logical path and its ``data`` the physical one,
both encoded with virtuals' binary key codec: canonical, so one path is one
id, and ``1`` never meets ``"1"``.
"""

from __future__ import annotations

from virtuals_binary_codec import BinaryKeyCodec


__all__ = ["decode_path", "encode_path"]


_CODEC = BinaryKeyCodec()


def encode_path(path: tuple) -> bytes:
    """A path as the fabric holds it."""
    return _CODEC.encode(tuple(path))


def decode_path(stored: bytes) -> tuple:
    """A path back from the fabric's bytes."""
    return tuple(_CODEC.decode(stored))
