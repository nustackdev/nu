"""Validation of the (child, mode) tuple syntax on Parallel.

Bad tuple shapes are misuse of structure and fail at ``__init__``. A mode is
a value, plain or computed, so a bad one fails when the Parallel runs, before
any arm does. Only ``Parallel`` (and its forced-mode variants) accept the
tuple syntax.
"""

from __future__ import annotations

import pytest

import nu
from nu.core.flows import Parallel
from nu.domains.shape.interactions import SetCmd
from nu.lang import Literal, Ref


def _set(name: str, value: object) -> SetCmd:
    """A Command writing ``value`` through a bare Ref named ``name``."""
    return SetCmd(Ref(name), Literal(value))


def test_bad_mode_string_raises_value_error_when_run() -> None:
    tree = Parallel((_set("a", 1), "banana"))
    with pytest.raises(ValueError, match="Parallel child mode must be"):
        nu.run(tree)


def test_non_string_mode_raises_value_error_when_run() -> None:
    tree = Parallel((_set("a", 1), 42))
    with pytest.raises(ValueError, match="Parallel child mode must be"):
        nu.run(tree)


def test_wrong_tuple_shape_raises_type_error() -> None:
    with pytest.raises(TypeError, match="Parallel child override must be"):
        Parallel((_set("a", 1), "threaded", "extra"))


def test_first_tuple_element_must_be_nu() -> None:
    with pytest.raises(TypeError, match="Parallel child override must be"):
        Parallel(("not a nu", "threaded"))


def test_non_nu_non_tuple_child_rejected() -> None:
    with pytest.raises(TypeError, match="child must be a Nu instance"):
        Parallel(42)


def test_mixed_tuple_and_plain_construction_ok() -> None:
    # Sanity: mixing bare and tuple forms constructs without error.
    tree = Parallel((_set("a", 1), "async"), _set("b", 2))
    # [*arms, modes]: the modes are one child past the arms, split by n_arms.
    assert tree.n_arms == 2
    assert nu.run(nu.tree.children(tree)[2])[0] == ("async", None)
