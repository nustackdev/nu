"""``nu.Reject``, ``nu.Ensure`` and ``nu.Require``: checks as terms."""

from __future__ import annotations

import pickle

import pytest

import nu


# --- Reject -------------------------------------------------------------------


def test_reject_raises_the_joined_message_when_the_condition_holds():
    with pytest.raises(ValueError, match=r"^two is 2$"):
        nu.run(nu.Reject(nu.Int(nu.Add(1, 1)) == 2, "two is ", nu.Add(1, 1), exc_cls=ValueError))


def test_reject_does_nothing_on_a_false_or_null_condition():
    nu.run(nu.Reject(nu.Int(nu.Add(1, 1)) == 3, "never"))
    nu.run(nu.Reject(nu.Literal(factory=lambda: None), "never"))


def test_reject_on_a_literal_false_folds_to_nothing():
    assert len(nu.compile(nu.Reject(False, "never")).terms) == 1


@pytest.mark.parametrize("check", [nu.Reject, nu.Ensure])
def test_a_check_needs_a_message(check):
    with pytest.raises(TypeError, match="message"):
        check(True)


# --- Ensure -------------------------------------------------------------------


def test_ensure_does_nothing_when_the_condition_holds():
    nu.run(nu.Ensure(nu.Int(nu.Add(1, 1)) == 2, "never"))


def test_ensure_raises_when_the_condition_does_not_hold():
    with pytest.raises(LookupError, match=r"^no 3$"):
        nu.run(nu.Ensure(nu.Int(nu.Add(1, 1)) == 3, "no ", 3, exc_cls=LookupError))


def test_ensure_raises_on_a_null_condition():
    with pytest.raises(RuntimeError, match="absent"):
        nu.run(nu.Ensure(nu.NullForm(), "absent"))


# --- Require ------------------------------------------------------------------


def test_require_yields_the_value_when_the_condition_holds():
    assert nu.run(nu.Require(nu.Int(2) > 1, nu.Int(2) * 3, "never"))[0] == 6


def test_require_raises_and_never_reads_the_value_when_it_does_not():
    read = []
    value = nu.Literal(factory=lambda: read.append(1) or 7)
    with pytest.raises(KeyError, match="missing x"):
        nu.run(nu.Require(nu.Int(2) > 3, value, "missing ", "x", exc_cls=KeyError))
    assert read == []


def test_require_raises_on_a_null_condition():
    with pytest.raises(RuntimeError, match="absent"):
        nu.run(nu.Require(nu.NullForm(), 1, "absent"))


async def test_require_runs_async():
    assert (await nu.arun(nu.Require(nu.Int(2) > 1, nu.Int(5), "never")))[0] == 5
    with pytest.raises(ValueError, match="no"):
        await nu.arun(nu.Require(nu.Int(2) > 3, nu.Int(5), "no", exc_cls=ValueError))


def test_require_pickles():
    term = nu.Require(nu.Int(2) > 1, nu.Int(5), "never", exc_cls=ValueError)
    assert nu.run(pickle.loads(pickle.dumps(term)))[0] == 5
