"""Argument aliases for ``nustd.redis``: a key, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.redis.client.KeyArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from nu.lang import Arg, IntArg, StrArg


__all__ = ["KeyArg"]

# A one-part key is a bare str or int; a longer one a tuple, or a list as
# terms often yield it.
KeyArg: TypeAlias = "StrArg | IntArg | Arg[tuple[str | int, ...]] | Arg[list[str | int]]"
