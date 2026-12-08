"""Argument aliases for ``nustd.re``: a pattern, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.re.PatternArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    import re

    from nu.lang import Arg, BytesArg, StrArg


__all__ = ["MatchArg", "PatternArg"]

PatternArg: TypeAlias = "StrArg | BytesArg | Arg[re.Pattern[str]] | Arg[re.Pattern[bytes]]"
MatchArg: TypeAlias = "Arg[re.Match[str]] | Arg[re.Match[bytes]]"
