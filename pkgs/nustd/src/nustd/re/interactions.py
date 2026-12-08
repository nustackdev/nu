"""re interactions - one host binding per stdlib call.

Core has no regex, so every call is a new atom bound straight to the stdlib:
the module functions (``re.match`` ...), the unbound ``Pattern`` methods
(``Pattern.match(p, ...)``) and the unbound ``Match`` methods
(``Match.group(m, ...)``). Attribute reads (``m.string``, ``p.pattern``)
are not here: the forms reuse core ``GetAttr``. Keyword options ride as
keyword children, so a computed flag or count works like a constant.

All are pure: the same pattern and string give the same result.
"""

from __future__ import annotations

import re

from nu.factory import host


__all__ = [
    "MatchEnd",
    "MatchExpand",
    "MatchGroup",
    "MatchGroupdict",
    "MatchGroups",
    "MatchSpan",
    "MatchStart",
    "PatternFindall",
    "PatternFinditer",
    "PatternFullmatch",
    "PatternMatch",
    "PatternSearch",
    "PatternSplit",
    "PatternSub",
    "PatternSubn",
    "ReCompile",
    "ReEscape",
    "ReFindall",
    "ReFinditer",
    "ReFullmatch",
    "ReMatch",
    "ReSearch",
    "ReSplit",
    "ReSub",
    "ReSubn",
]


def _finditer(pattern: object, string: object, flags: int = 0) -> list[re.Match]:
    return list(re.finditer(pattern, string, flags))  # type: ignore[arg-type]


def _pattern_finditer(pattern: re.Pattern, string: object, *args: int) -> list[re.Match]:
    return list(pattern.finditer(string, *args))  # type: ignore[arg-type]


# --- module functions ---------------------------------------------------------

ReCompile = host(re.compile, name="ReCompile")
ReMatch = host(re.match, name="ReMatch")
ReFullmatch = host(re.fullmatch, name="ReFullmatch")
ReSearch = host(re.search, name="ReSearch")
ReFindall = host(re.findall, name="ReFindall")
ReFinditer = host(_finditer, name="ReFinditer")
ReSplit = host(re.split, name="ReSplit")
ReSub = host(re.sub, name="ReSub")
ReSubn = host(re.subn, name="ReSubn")
ReEscape = host(re.escape, name="ReEscape")

# --- Pattern methods ----------------------------------------------------------

PatternMatch = host(re.Pattern.match, name="PatternMatch")
PatternFullmatch = host(re.Pattern.fullmatch, name="PatternFullmatch")
PatternSearch = host(re.Pattern.search, name="PatternSearch")
PatternFindall = host(re.Pattern.findall, name="PatternFindall")
PatternFinditer = host(_pattern_finditer, name="PatternFinditer")
PatternSplit = host(re.Pattern.split, name="PatternSplit")
PatternSub = host(re.Pattern.sub, name="PatternSub")
PatternSubn = host(re.Pattern.subn, name="PatternSubn")

# --- Match methods ------------------------------------------------------------

MatchGroup = host(re.Match.group, name="MatchGroup")
MatchGroups = host(re.Match.groups, name="MatchGroups")
MatchGroupdict = host(re.Match.groupdict, name="MatchGroupdict")
MatchStart = host(re.Match.start, name="MatchStart")
MatchEnd = host(re.Match.end, name="MatchEnd")
MatchSpan = host(re.Match.span, name="MatchSpan")
MatchExpand = host(re.Match.expand, name="MatchExpand")
