"""``nustd.re``: Python's ``re`` as terms, literal and computed alike."""

from __future__ import annotations

import pickle
import re as pyre

import pytest

import nu
import nustd.re as re


def run(term: nu.Nu) -> object:
    return nu.run(term)[0]


def test_fullmatch_answers_like_python():
    assert run(re.fullmatch(r"[a-z]+", "abc").is_(None)) is False
    assert run(re.fullmatch(r"[a-z]+", "abc1")) is None


def test_match_search_and_groups():
    m = re.match(r"(?P<user>\w+)@(\w+)", "ada@nu here")
    assert run(m.group(0)) == "ada@nu"
    assert run(m.group(1, 2)) == ("ada", "nu")
    assert run(m["user"]) == "ada"
    assert run(m.groups()) == ("ada", "nu")
    assert run(m.groupdict()) == {"user": "ada"}
    assert run(m.span()) == (0, 6)
    assert run(m.start(2)) == 4
    assert run(m.end("user")) == 3
    assert run(m.expand(r"\2:\1")) == "nu:ada"
    assert run(re.search(r"\d+", "a12b").group()) == "12"
    assert run(re.match(r"\d", "a1")) is None


def test_findall_finditer_split_sub_escape():
    assert run(re.findall(r"\d+", "a1b22c333")) == ["1", "22", "333"]
    assert [m.group() for m in run(re.finditer(r"\d+", "a1b22"))] == ["1", "22"]
    assert run(re.split(r"[,;]", "a,b;c", maxsplit=1)) == ["a", "b;c"]
    assert run(re.sub(r"(\w)(\w)", r"\2\1", "abcd", count=1)) == "bacd"
    assert run(re.subn(r"\d", "#", "a1b2")) == ("a#b#", 2)
    assert run(re.escape("a.b*c")) == pyre.escape("a.b*c")


def test_flags_and_compiled_patterns():
    assert run(re.match("ABC", "abc", flags=re.IGNORECASE).group()) == "abc"
    p = re.compile(r"(\d+)-(\d+)", flags=re.ASCII)
    assert run(p.pattern()) == r"(\d+)-(\d+)"
    assert run(p.groups()) == 2
    assert run(p.search("x 10-20").groups()) == ("10", "20")
    assert run(p.findall("1-2 3-4")) == [("1", "2"), ("3", "4")]
    assert run(p.sub(r"\2-\1", "1-2")) == "2-1"
    assert run(p.fullmatch("1-2", pos=0).is_(None)) is False
    assert [m.group() for m in run(re.compile(r"\w+").finditer("a b"))] == ["a", "b"]


def test_pattern_and_string_may_be_terms():
    pattern = nu.Str("[a-z]") + "+"
    word = nu.Str("ab") + "c"
    assert run(re.fullmatch(pattern, word).group()) == "abc"
    assert run(re.match(re.compile(pattern), word).group()) == "abc"


def test_a_bad_pattern_raises_when_the_tree_runs():
    term = re.compile("(")
    with pytest.raises(re.error):
        run(term)


def test_a_callable_repl_is_a_value():
    upper = nu.Literal(lambda m: m.group().upper())
    assert run(re.sub(r"[a-z]+", upper, "ab 12 cd")) == "AB 12 CD"


def test_a_branch_on_a_match():
    found = re.search(r"\d+", nu.Str("no digits"))
    assert run(nu.If(found.is_(None), "none", "some")) == "none"


def test_terms_pickle():
    term = re.fullmatch(r"[a-z]+", "abc").group()
    assert run(pickle.loads(pickle.dumps(term))) == "abc"  # noqa: S301 - our own bytes
