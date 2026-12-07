"""What the backends share: id, limit and cursor checks, the words of a query, and async twins run in a thread."""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from .protocol import FtsPage


__all__ = [
    "DEFAULT_LIMIT",
    "ThreadedBackend",
    "check_after",
    "check_bytes",
    "check_id",
    "check_limit",
    "check_text",
    "words",
]


DEFAULT_LIMIT = 20
"""Hits on a page unless told otherwise."""

# A word is a run of letters and digits, the same split SQLite's unicode61
# tokenizer makes: anything else in a query only separates words.
_WORD = re.compile(r"[^\W_]+")


def check_bytes(value: object, what: str) -> bytes:
    """The value as ``bytes``, checked to be bytes-like; ``what`` names it in the error."""
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(f"a doc's {what} is bytes, got {type(value).__name__}")
    return bytes(value)


def check_id(id: object) -> bytes:
    """The id as ``bytes``, checked to be bytes-like and not empty."""
    key = check_bytes(id, "id")
    if not key:
        raise ValueError("a doc's id is not empty")
    return key


def check_text(text: object) -> str:
    """The text, checked to be a ``str``."""
    if not isinstance(text, str):
        raise TypeError(f"a doc's text is a str, got {type(text).__name__}")
    return text


def check_limit(limit: object) -> int:
    """The limit, checked to be an ``int`` of 1 or more."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError(f"limit is an int, 1 or more, got {limit!r}")
    return limit


def check_after(after: object) -> int:
    """The page's place in the ranking, checked to be an ``int`` of 0 or more."""
    if isinstance(after, bool) or not isinstance(after, int) or after < 0:
        msg = f"after is a page's cursor, an int of 0 or more, got {after!r}"
        raise ValueError(msg)
    return after


def words(q: object) -> list[str]:
    """The words of a query, in order; whatever is not a letter or a digit only separates them."""
    if not isinstance(q, str):
        raise TypeError(f"a query is a str, got {type(q).__name__}")
    return _WORD.findall(q)


class ThreadedBackend:
    """A backend with blocking sync calls, and async twins that run them in a thread.

    A subclass provides ``open``, ``close``, ``put``, ``drop`` and ``query``;
    the async twins live here.
    """

    def open(self) -> None:
        """Open the index."""
        raise NotImplementedError

    def close(self) -> None:
        """Close the index."""
        raise NotImplementedError

    def put(self, id: bytes, text: str, data: bytes = b"") -> None:
        """Store the doc under ``id``, replacing the one there."""
        raise NotImplementedError

    def drop(self, id: bytes) -> bool:
        """Remove the doc under ``id``; whether there was one."""
        raise NotImplementedError

    def query(self, q: str, *, limit: int = DEFAULT_LIMIT, after: int = 0) -> FtsPage:
        """A ranked page of the docs holding every word of ``q``."""
        raise NotImplementedError

    async def aput(self, id: bytes, text: str, data: bytes = b"") -> None:
        """``put``, off the event loop."""
        await asyncio.to_thread(self.put, id, text, data)

    async def adrop(self, id: bytes) -> bool:
        """``drop``, off the event loop."""
        return await asyncio.to_thread(self.drop, id)

    async def aquery(self, q: str, *, limit: int = DEFAULT_LIMIT, after: int = 0) -> FtsPage:
        """``query``, off the event loop."""
        return await asyncio.to_thread(self.query, q, limit=limit, after=after)
