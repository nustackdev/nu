"""Branches on a literal ``bool`` or ``None`` fold away while ``build_index`` walks the tree."""

from __future__ import annotations

import nu
from nu.core.flows.noop import Noop


def _big() -> nu.Nu:
    return nu.Sequential(*(nu.print(i) for i in range(20)))


def test_ifdo_on_false_compiles_to_a_noop():
    program = nu.compile(nu.IfDo(False, _big()))
    assert len(program.terms) == 1
    assert type(program.terms[0]) is Noop


def test_ifdo_on_true_compiles_to_its_then_alone():
    folded = nu.compile(nu.IfDo(True, _big()))
    alone = nu.compile(_big())
    assert len(folded.terms) == len(alone.terms)


def test_ifdo_on_false_takes_its_else():
    assert nu.run(nu.Str(nu.If(False, "then", "else")))[0] == "else"
    program = nu.compile(nu.IfDo(False, _big(), nu.print("else")))
    assert len(program.terms) < len(nu.compile(_big()).terms)


def test_none_is_falsy():
    assert nu.run(nu.If(None, "then", "else"))[0] == "else"
    assert len(nu.compile(nu.If(None, _big(), "else")).terms) == 1


def test_nested_literal_branches_fold_through():
    term = nu.If(False, _big(), nu.If(True, "b", _big()))
    program = nu.compile(term)
    assert len(program.terms) == 1
    assert nu.run(term)[0] == "b"


def test_a_factory_literal_is_a_runtime_value_and_stays():
    cond = nu.Literal(factory=lambda: False)
    program = nu.compile(nu.IfDo(cond, _big()))
    assert len(program.terms) > len(nu.compile(_big()).terms)


def test_a_non_bool_literal_keeps_runtime_truthiness():
    # Only bool and None fold; any other literal is tested when the term runs.
    program = nu.compile(nu.If(1, "then", _big()))
    assert len(program.terms) > len(nu.compile(_big()).terms)
    assert nu.run(nu.If(1, "then", "else"))[0] == "then"


def test_a_term_condition_stays():
    flag = nu.Bool(nu.Literal(factory=lambda: True))
    assert nu.run(nu.If(flag.not_(), "then", "else"))[0] == "else"
    assert len(nu.compile(nu.IfDo(flag, _big())).terms) > len(nu.compile(_big()).terms)
