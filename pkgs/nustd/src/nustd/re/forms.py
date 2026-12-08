"""``re.Pattern`` and ``re.Match`` as Forms: a compiled regex, and one match of it.

Their operations split the two ways the model intends:

- **attribute reads** (``p.pattern``, ``m.string``, ``m.lastgroup`` ...) reuse
  core ``GetAttr``.
- **method calls** (``p.search``, ``m.group`` ...) are host atoms over the
  unbound stdlib methods, in ``interactions``.

A ``match``/``fullmatch``/``search`` that finds nothing yields ``None``, as in
Python: test it with ``m.is_(None)``, or branch on it, ``nu.If(m, ..., ...)``.
"""

from __future__ import annotations

import re as _re
from typing import TYPE_CHECKING

from nu.lang import UNSET, Form, Surface, Unset
from nu.surfaces import ObjectSurface


if TYPE_CHECKING:
    from nu.forms import Dict, Int, List, Object, Str, Tuple
    from nu.lang import Arg, BytesArg, IntArg, StrArg


__all__ = ["Match", "Pattern"]


def _given(**options: object) -> dict[str, object]:
    return {k: v for k, v in options.items() if v is not UNSET}


class PatternSurface(Surface):
    """The methods of ``Pattern``, shared by the form and every ref that holds one."""

    def match(
        self, string: StrArg | BytesArg, pos: IntArg | Unset = UNSET, endpos: IntArg | Unset = UNSET
    ) -> Match:
        """A match at the start of ``string``, or None: ``p.match(string, pos, endpos)``."""
        from .interactions import PatternMatch

        return Match(PatternMatch(self, string, **_given(pos=pos, endpos=endpos)))

    def fullmatch(
        self, string: StrArg | BytesArg, pos: IntArg | Unset = UNSET, endpos: IntArg | Unset = UNSET
    ) -> Match:
        """A match of the whole of ``string``, or None: ``p.fullmatch(...)``."""
        from .interactions import PatternFullmatch

        return Match(PatternFullmatch(self, string, **_given(pos=pos, endpos=endpos)))

    def search(
        self, string: StrArg | BytesArg, pos: IntArg | Unset = UNSET, endpos: IntArg | Unset = UNSET
    ) -> Match:
        """The first match anywhere in ``string``, or None: ``p.search(...)``."""
        from .interactions import PatternSearch

        return Match(PatternSearch(self, string, **_given(pos=pos, endpos=endpos)))

    def findall(
        self, string: StrArg | BytesArg, pos: IntArg | Unset = UNSET, endpos: IntArg | Unset = UNSET
    ) -> List:
        """Every non-overlapping match, as strings or group tuples: ``p.findall(...)``."""
        from nu.forms import List

        from .interactions import PatternFindall

        return List(PatternFindall(self, string, **_given(pos=pos, endpos=endpos)))

    def finditer(self, string: StrArg | BytesArg) -> List:
        """Every non-overlapping match, as a list of ``Match`` (Python yields an iterator)."""
        from nu.forms import List

        from .interactions import PatternFinditer

        return List(PatternFinditer(self, string))

    def split(self, string: StrArg | BytesArg, maxsplit: IntArg | Unset = UNSET) -> List:
        """``string`` split by the matches: ``p.split(string, maxsplit)``."""
        from nu.forms import List

        from .interactions import PatternSplit

        return List(PatternSplit(self, string, **_given(maxsplit=maxsplit)))

    def sub(
        self,
        repl: StrArg | BytesArg | Arg[object],
        string: StrArg | BytesArg,
        count: IntArg | Unset = UNSET,
    ) -> Str:
        r"""``string`` with the matches replaced by ``repl``: ``p.sub(repl, string, count)``.

        ``repl`` is a template (``\1``, ``\g<name>``) or a callable value taking the ``re.Match``.
        """
        from nu.forms import Str

        from .interactions import PatternSub

        return Str(PatternSub(self, repl, string, **_given(count=count)))

    def subn(
        self,
        repl: StrArg | BytesArg | Arg[object],
        string: StrArg | BytesArg,
        count: IntArg | Unset = UNSET,
    ) -> Tuple:
        """As ``sub``, with the number of replacements: ``(new_string, n)``."""
        from nu.forms import Tuple

        from .interactions import PatternSubn

        return Tuple(PatternSubn(self, repl, string, **_given(count=count)))

    def pattern(self) -> Str:
        """The source the pattern was compiled from."""
        from nu.core import GetAttr
        from nu.forms import Str

        return Str(GetAttr(self, "pattern"))

    def flags(self) -> Int:
        """The flags it was compiled with."""
        from nu.core import GetAttr
        from nu.forms import Int

        return Int(GetAttr(self, "flags"))

    def groups(self) -> Int:
        """The number of capturing groups."""
        from nu.core import GetAttr
        from nu.forms import Int

        return Int(GetAttr(self, "groups"))

    def groupindex(self) -> Dict:
        """Named groups to their numbers."""
        from nu.core import GetAttr
        from nu.forms import Dict

        return Dict(GetAttr(self, "groupindex"))


class Pattern(PatternSurface, Form[_re.Pattern]):
    """``re.Pattern`` as a Form: a compiled regex. Build one with ``nustd.re.compile``."""


class MatchSurface(ObjectSurface):
    """The methods of ``Match``, shared by the form and every ref that holds one.

    An Object surface too: a search that finds nothing yields None, so
    ``m.is_(None)`` and the boolean ops are there.
    """

    def group(self, *groups: IntArg | StrArg) -> Object:
        """One group (a str, or None if it did not take part), or a tuple of several: ``m.group(...)``."""
        from nu.forms import Object

        from .interactions import MatchGroup

        return Object(MatchGroup(self, *groups))

    def __getitem__(self, group: IntArg | StrArg) -> Object:
        """``m[g]``, the same as ``m.group(g)``."""
        return self.group(group)

    def groups(self, default: object | Unset = UNSET) -> Tuple:
        """Every capturing group, ``default`` for one that did not take part: ``m.groups(default)``."""
        from nu.forms import Tuple

        from .interactions import MatchGroups

        return Tuple(MatchGroups(self, **_given(default=default)))

    def groupdict(self, default: object | Unset = UNSET) -> Dict:
        """Named groups to their values: ``m.groupdict(default)``."""
        from nu.forms import Dict

        from .interactions import MatchGroupdict

        return Dict(MatchGroupdict(self, **_given(default=default)))

    def start(self, group: IntArg | StrArg | Unset = UNSET) -> Int:
        """Where a group starts (the whole match when left out): ``m.start(group)``."""
        from nu.forms import Int

        from .interactions import MatchStart

        return Int(MatchStart(self) if group is UNSET else MatchStart(self, group))

    def end(self, group: IntArg | StrArg | Unset = UNSET) -> Int:
        """Where a group ends (the whole match when left out): ``m.end(group)``."""
        from nu.forms import Int

        from .interactions import MatchEnd

        return Int(MatchEnd(self) if group is UNSET else MatchEnd(self, group))

    def span(self, group: IntArg | StrArg | Unset = UNSET) -> Tuple:
        """``(start, end)`` of a group (the whole match when left out): ``m.span(group)``."""
        from nu.forms import Tuple

        from .interactions import MatchSpan

        return Tuple(MatchSpan(self) if group is UNSET else MatchSpan(self, group))

    def expand(self, template: StrArg | BytesArg) -> Str:
        """``template`` with its group references filled from this match: ``m.expand(template)``."""
        from nu.forms import Str

        from .interactions import MatchExpand

        return Str(MatchExpand(self, template))

    def string(self) -> Str:
        """The string the match was made on."""
        from nu.core import GetAttr
        from nu.forms import Str

        return Str(GetAttr(self, "string"))

    def lastgroup(self) -> Object:
        """The name of the last group that matched, or None."""
        from nu.core import GetAttr
        from nu.forms import Object

        return Object(GetAttr(self, "lastgroup"))

    def lastindex(self) -> Object:
        """The number of the last group that matched, or None."""
        from nu.core import GetAttr
        from nu.forms import Object

        return Object(GetAttr(self, "lastindex"))


class Match(MatchSurface, Form[_re.Match]):
    """``re.Match`` as a Form: one match. A search that finds nothing yields None in its place."""
