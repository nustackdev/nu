r"""Nu surface for Python's ``re`` module.

The module functions (``match``, ``fullmatch``, ``search``, ``findall``,
``finditer``, ``split``, ``sub``, ``subn``, ``escape``, ``compile``), the
``Pattern`` and ``Match`` forms, the flags and ``error``, named as in the
stdlib. Import it the way you would the stdlib::

    import nustd.re as re

    ok = re.fullmatch(r"[A-Za-z0-9_-]+", key).is_(None).not_()
    user = re.match(r"(\w+)@", address).group(1)

Patterns and strings may be terms. A pattern that does not compile raises
``re.error`` when the tree runs. ``finditer`` yields a list, not an iterator:
a tree carries values. A callable ``repl`` for ``sub`` is a value too
(``nu.Callable``); the stdlib calls it with each ``re.Match``.
"""

from __future__ import annotations

from re import (
    ASCII,
    DOTALL,
    IGNORECASE,
    MULTILINE,
    VERBOSE,
    A,
    I,
    M,
    S,
    X,
    error,
)

from nustd.re.args import MatchArg, PatternArg
from nustd.re.forms import Match, Pattern
from nustd.re.functions import (
    compile,
    escape,
    findall,
    finditer,
    fullmatch,
    match,
    search,
    split,
    sub,
    subn,
)


__all__ = [
    "ASCII",
    "DOTALL",
    "IGNORECASE",
    "MULTILINE",
    "VERBOSE",
    "A",
    "I",
    "M",
    "Match",
    "MatchArg",
    "Pattern",
    "PatternArg",
    "S",
    "X",
    "compile",
    "error",
    "escape",
    "findall",
    "finditer",
    "fullmatch",
    "match",
    "search",
    "split",
    "sub",
    "subn",
]
