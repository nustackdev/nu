"""Module-level functions for ``nustd.re``, named and shaped like Python's ``re`` ones.

Each builds its atom and returns the Form of what the stdlib returns:
``compile`` a ``Pattern``, ``match``/``fullmatch``/``search`` a ``Match`` (or
None), ``findall``/``finditer``/``split`` a ``List``, ``sub``/``escape`` a
``Str``, ``subn`` a ``Tuple``. Options left out are not passed, so the stdlib
default applies; a bad pattern raises ``re.error`` when the tree runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import UNSET, Unset

from .forms import Match, Pattern, _given


if TYPE_CHECKING:
    from nu.forms import List, Str, Tuple
    from nu.lang import Arg, BytesArg, IntArg, StrArg

    from .args import PatternArg


__all__ = [
    "compile",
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


def compile(pattern: PatternArg, flags: IntArg | Unset = UNSET) -> Pattern:
    """A compiled pattern: ``re.compile(pattern, flags)``."""
    from .interactions import ReCompile

    return Pattern(ReCompile(pattern, **_given(flags=flags)))


def match(pattern: PatternArg, string: StrArg | BytesArg, flags: IntArg | Unset = UNSET) -> Match:
    r"""A match at the start of ``string``, or None: ``re.match``.

    Example:
        >>> nu.run(nustd.re.match(r"(\w+)@", "ada@nu").group(1))[0]
        'ada'
    """
    from .interactions import ReMatch

    return Match(ReMatch(pattern, string, **_given(flags=flags)))


def fullmatch(
    pattern: PatternArg, string: StrArg | BytesArg, flags: IntArg | Unset = UNSET
) -> Match:
    """A match of the whole of ``string``, or None: ``re.fullmatch``.

    Example:
        >>> nu.run(nustd.re.fullmatch(r"[a-z]+", "abc").is_(None))[0]
        False
    """
    from .interactions import ReFullmatch

    return Match(ReFullmatch(pattern, string, **_given(flags=flags)))


def search(pattern: PatternArg, string: StrArg | BytesArg, flags: IntArg | Unset = UNSET) -> Match:
    """The first match anywhere in ``string``, or None: ``re.search``."""
    from .interactions import ReSearch

    return Match(ReSearch(pattern, string, **_given(flags=flags)))


def findall(pattern: PatternArg, string: StrArg | BytesArg, flags: IntArg | Unset = UNSET) -> List:
    """Every non-overlapping match, as strings or group tuples: ``re.findall``."""
    from nu.forms import List

    from .interactions import ReFindall

    return List(ReFindall(pattern, string, **_given(flags=flags)))


def finditer(pattern: PatternArg, string: StrArg | BytesArg, flags: IntArg | Unset = UNSET) -> List:
    """Every non-overlapping match, as a list of ``Match`` (Python yields an iterator)."""
    from nu.forms import List

    from .interactions import ReFinditer

    return List(ReFinditer(pattern, string, **_given(flags=flags)))


def split(
    pattern: PatternArg,
    string: StrArg | BytesArg,
    maxsplit: IntArg | Unset = UNSET,
    flags: IntArg | Unset = UNSET,
) -> List:
    """``string`` split by the matches: ``re.split``."""
    from nu.forms import List

    from .interactions import ReSplit

    return List(ReSplit(pattern, string, **_given(maxsplit=maxsplit, flags=flags)))


def sub(
    pattern: PatternArg,
    repl: StrArg | BytesArg | Arg[object],
    string: StrArg | BytesArg,
    count: IntArg | Unset = UNSET,
    flags: IntArg | Unset = UNSET,
) -> Str:
    r"""``string`` with the matches replaced by ``repl``: ``re.sub``.

    ``repl`` is a template (``\1``, ``\g<name>``) or a callable value taking the ``re.Match``.
    """
    from nu.forms import Str

    from .interactions import ReSub

    return Str(ReSub(pattern, repl, string, **_given(count=count, flags=flags)))


def subn(
    pattern: PatternArg,
    repl: StrArg | BytesArg | Arg[object],
    string: StrArg | BytesArg,
    count: IntArg | Unset = UNSET,
    flags: IntArg | Unset = UNSET,
) -> Tuple:
    """As ``sub``, with the number of replacements: ``(new_string, n)``."""
    from nu.forms import Tuple

    from .interactions import ReSubn

    return Tuple(ReSubn(pattern, repl, string, **_given(count=count, flags=flags)))


def escape(pattern: StrArg | BytesArg) -> Str:
    """``pattern`` with every regex special character escaped: ``re.escape``."""
    from nu.forms import Str

    from .interactions import ReEscape

    return Str(ReEscape(pattern))
