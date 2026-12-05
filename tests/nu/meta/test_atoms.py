"""The meta verbs as bare atoms: ``MTransform``, ``MCompile``, ``MValidate``.

``MConstruct`` and ``MEval`` have their own files. These are the three verbs
between them, each written without the surface methods, the way a tree built
by hand reads.
"""

from __future__ import annotations

import pytest

import nu
from nu.engine import Law, Program
from nu.engine.validation import ValidationError
from nu.meta import MCompile, MEval, MTransform, MValidate


class Seed(nu.Shape):
    """Values a test seeds the Context with, read by the tree as computed arguments."""

    given = nu.ObjectRef.slot()


def _seeded(values: dict) -> nu.Context:
    return nu.Context().bind(dict, dict(values), Seed)


def plus_one(term: nu.Nu) -> nu.Nu:
    return nu.Int(term) + 1


def doubled(term: nu.Nu) -> nu.Nu:
    return nu.Int(term) * 2


NO_ADDS = Law(
    "no_adds",
    scope=lambda program, path: type(program.terms[program.id_of[path]]).__name__ == "Add",
    holds=lambda program, path: False,
    message="no adds",
)


# --- MTransform ---------------------------------------------------------


def test_mtransform_applies_in_order() -> None:
    term, _ = nu.run(MTransform(nu.Literal(nu.Int(20)), (plus_one, doubled)))
    assert nu.run(term)[0] == 42


async def test_mtransform_async() -> None:
    term, _ = await nu.arun(MTransform(nu.Literal(nu.Int(20)), (doubled, plus_one)))
    assert nu.run(term)[0] == 41


def test_mtransform_matches_tree_compose() -> None:
    body = nu.Int(20)
    term, _ = nu.run(MTransform(nu.Literal(body), (plus_one, doubled)))
    assert nu.tree.equal(term, nu.tree.compose(plus_one, doubled)(body))


def test_mtransform_packs_plain_transforms_as_one_literal() -> None:
    tree = MTransform(nu.Literal(nu.Int(1)), [plus_one, doubled])
    packed = nu.tree.children(tree)[1]
    assert isinstance(packed, nu.Literal)
    assert nu.run(packed)[0] == (plus_one, doubled)


def test_mtransform_takes_a_nu_yielding_the_transforms() -> None:
    ctx = _seeded({"given": [plus_one]})
    term, _ = nu.run(MTransform(nu.Literal(nu.Int(1)), Seed.given), ctx)
    assert nu.run(term)[0] == 2


def test_mtransform_with_no_transforms_yields_the_term() -> None:
    body = nu.Int(1)
    term, _ = nu.run(MTransform(nu.Literal(body), ()))
    assert term is body


def test_mtransform_leaves_the_input_alone() -> None:
    body = nu.Int(1) + 2
    nu.run(MTransform(nu.Literal(body), (plus_one,)))
    assert nu.run(body)[0] == 3


def test_mtransform_refuses_a_non_nu_result() -> None:
    with pytest.raises(TypeError, match="returned str"):
        nu.run(MTransform(nu.Literal(nu.Int(1)), (lambda term: "x",)))


def test_mtransform_refuses_a_non_term_input() -> None:
    with pytest.raises(TypeError, match="not a Nu term"):
        nu.run(MTransform(nu.Literal(5), (plus_one,)))


def test_mtransform_refuses_a_non_list_of_transforms() -> None:
    ctx = _seeded({"given": plus_one})
    with pytest.raises(TypeError, match="list or tuple"):
        nu.run(MTransform(nu.Literal(nu.Int(1)), Seed.given), ctx)


def test_mtransform_refuses_a_non_callable() -> None:
    with pytest.raises(TypeError, match="not a Nu -> Nu callable"):
        nu.run(MTransform(nu.Literal(nu.Int(1)), (5,)))


# --- MCompile -----------------------------------------------------------


def test_mcompile_yields_a_program_under_the_running_schema() -> None:
    program, _ = nu.run(MCompile(nu.Literal(nu.Int(6) * 7)))
    assert isinstance(program, Program)
    assert program._schema is nu.lang.SCHEMA
    assert nu.eval(program)[0] == 42


async def test_mcompile_async() -> None:
    program, _ = await nu.arun(MCompile(nu.Literal(nu.Int(1))))
    assert isinstance(program, Program)


def test_mcompile_does_not_validate() -> None:
    # Compiling is not judging: a lawless tree compiles, MEval refuses it.
    lawless = nu.Race(nu.Literal(1), nu.Literal(2))
    program, _ = nu.run(MCompile(nu.Literal(lawless)))
    assert isinstance(program, Program)
    with pytest.raises(ValidationError):
        nu.run(MEval(MCompile(nu.Literal(lawless))))


def test_mcompile_refuses_a_non_term() -> None:
    with pytest.raises(TypeError, match="not a Nu term"):
        nu.run(MCompile(nu.Literal(5)))


# --- MValidate ----------------------------------------------------------


def test_mvalidate_yields_the_same_program() -> None:
    compiled = nu.compile(nu.Int(6) * 7)
    program, _ = nu.run(MValidate(nu.Literal(compiled), (NO_ADDS,)))
    assert program is compiled


async def test_mvalidate_async() -> None:
    compiled = nu.compile(nu.Int(6) * 7)
    program, _ = await nu.arun(MValidate(nu.Literal(compiled), (NO_ADDS,)))
    assert program is compiled


def test_mvalidate_raises_on_an_error_level_violation() -> None:
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(MValidate(MCompile(nu.Literal(nu.Int(1) + 2)), (NO_ADDS,)))


def test_mvalidate_lets_a_warning_through() -> None:
    from nu.engine import Severity

    warn = Law(
        "warn_adds",
        scope=NO_ADDS.scope,
        holds=NO_ADDS.holds,
        message="adds",
        severity=Severity.WARNING,
    )
    program, _ = nu.run(MValidate(MCompile(nu.Literal(nu.Int(1) + 2)), (warn,)))
    assert isinstance(program, Program)


def test_mvalidate_with_no_laws_passes() -> None:
    program, _ = nu.run(MValidate(MCompile(nu.Literal(nu.Int(1) + 2)), ()))
    assert isinstance(program, Program)


def test_mvalidate_takes_a_nu_yielding_the_laws() -> None:
    ctx = _seeded({"given": [NO_ADDS]})
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(MValidate(MCompile(nu.Literal(nu.Int(1) + 2)), Seed.given), ctx)


def test_mvalidate_refuses_a_non_program() -> None:
    with pytest.raises(TypeError, match="not a Program"):
        nu.run(MValidate(nu.Literal(nu.Int(1)), (NO_ADDS,)))


def test_mvalidate_refuses_a_non_law() -> None:
    with pytest.raises(TypeError, match="is not a Law"):
        nu.run(MValidate(MCompile(nu.Literal(nu.Int(1))), ("nope",)))
