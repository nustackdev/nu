"""What the backends share: path, limit and cursor checks, the words of a query, and async twins run in a thread."""

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Sequence

    from .protocol import Path, SearchPage, Segment


__all__ = [
    "DEFAULT_LIMIT",
    "ThreadedBackend",
    "check_after",
    "check_limit",
    "check_path",
    "check_text",
    "dump_path",
    "load_path",
    "words",
]


DEFAULT_LIMIT = 20
"""Hits on a page unless told otherwise."""

# A word is a run of letters and digits, the same split SQLite's unicode61
# tokenizer makes: anything else in a query only separates words.
_WORD = re.compile(r"[^\W_]+")


def check_path(path: object) -> Path:
    """The path as a tuple, checked to hold one or more ``str`` or ``int`` segments.

    Anything else raises ``TypeError``, an empty path ``ValueError``.
    """
    if isinstance(path, (str, bytes)) or not isinstance(path, (tuple, list)):
        raise TypeError(f"a path is a tuple of str and int segments, got {path!r}")
    for segment in path:
        if isinstance(segment, bool) or not isinstance(segment, (str, int)):
            raise TypeError(f"a path segment is a str or an int, got {segment!r} in {path!r}")
    if not path:
        raise ValueError("a path has at least one segment")
    return tuple(path)


def dump_path(path: Sequence[Segment]) -> str:
    """The path as one ``str``, stable: equal paths give equal strings, and ``1`` never meets ``"1"``."""
    return json.dumps(list(check_path(path)), ensure_ascii=False, separators=(",", ":"))


def load_path(stored: str) -> Path:
    """Read back what ``dump_path`` wrote."""
    return tuple(json.loads(stored))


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
    """The page's place in the ranking: None reads as 0, else an ``int`` of 0 or more."""
    if after is None:
        return 0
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

    def put(self, logical: Sequence[Segment], physical: Sequence[Segment], text: str) -> None:
        """Store the doc under ``logical``, replacing the one there."""
        raise NotImplementedError

    def drop(self, logical: Sequence[Segment]) -> bool:
        """Remove the doc under ``logical``; whether there was one."""
        raise NotImplementedError

    def query(self, q: str, *, limit: int = DEFAULT_LIMIT, after: int | None = None) -> SearchPage:
        """A ranked page of the docs holding every word of ``q``."""
        raise NotImplementedError

    async def aput(
        self, logical: Sequence[Segment], physical: Sequence[Segment], text: str
    ) -> None:
        """``put``, off the event loop."""
        await asyncio.to_thread(self.put, logical, physical, text)

    async def adrop(self, logical: Sequence[Segment]) -> bool:
        """``drop``, off the event loop."""
        return await asyncio.to_thread(self.drop, logical)

    async def aquery(
        self, q: str, *, limit: int = DEFAULT_LIMIT, after: int | None = None
    ) -> SearchPage:
        """``query``, off the event loop."""
        return await asyncio.to_thread(self.query, q, limit=limit, after=after)
