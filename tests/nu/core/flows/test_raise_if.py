"""``nu.RaiseIf``: the check as a term."""

from __future__ import annotations

import pytest

import nu


def test_a_true_condition_raises_the_joined_message():
    with pytest.raises(ValueError, match=r"^two is 2$"):
        nu.run(nu.RaiseIf(nu.Int(nu.Add(1, 1)) == 2, "two is ", nu.Add(1, 1), exc_cls=ValueError))


def test_a_false_or_null_condition_does_nothing():
    nu.run(nu.RaiseIf(nu.Int(nu.Add(1, 1)) == 3, "never"))
    nu.run(nu.RaiseIf(nu.Literal(factory=lambda: None), "never"))


def test_a_literal_false_folds_to_nothing():
    assert len(nu.compile(nu.RaiseIf(False, "never")).terms) == 1


def test_a_message_is_required():
    with pytest.raises(TypeError, match="message"):
        nu.RaiseIf(True)
