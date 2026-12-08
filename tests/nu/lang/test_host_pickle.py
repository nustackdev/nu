"""Host atoms pickle: a term holding one reaches a worker as the same atom."""

from __future__ import annotations

import multiprocessing
import pickle
from concurrent.futures import ProcessPoolExecutor

import pytest

import nu


@nu.host
def doubled(x: int) -> int:
    return x * 2


def _tripled(x: int) -> int:
    return x * 3


Tripled = nu.host(_tripled, name="Tripled")


def _bare(x: int) -> int:
    return x


Bare = nu.host(_bare)


def _renamed(x: int) -> int:
    return x + 1


Short = nu.host(_renamed, name="LongerAtomName")

Anonymous = nu.host(lambda x: x, name="Anonymous")


def _ran(term: nu.Nu) -> object:
    return nu.run(term)[0]


@pytest.mark.parametrize(
    "term",
    [doubled(2), Tripled(2), Bare(2), Short(2), Anonymous(2)],
    ids=["decorated", "named", "unnamed", "renamed", "lambda-at-its-name"],
)
def test_a_host_atom_pickles_as_itself(term):
    back = pickle.loads(pickle.dumps(term))  # noqa: S301 - our own bytes
    assert type(back) is type(term)
    assert nu.run(back)[0] == nu.run(term)[0]


def test_a_host_atom_runs_in_a_spawned_worker():
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert pool.submit(_ran, Short(doubled(Tripled(1)))).result() == 7


def test_the_decorated_atom_keeps_its_camel_name():
    assert doubled.__name__ == "Doubled"
    assert doubled.__module__ == __name__


def test_an_inline_lambda_atom_does_not_pickle():
    inline = nu.host(lambda x: x, name="Inline")
    with pytest.raises((pickle.PicklingError, AttributeError)):
        pickle.dumps(inline(1))
