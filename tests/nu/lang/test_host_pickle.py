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


def _ran(term: nu.Nu) -> object:
    return nu.run(term)[0]


@pytest.mark.parametrize("term", [doubled(2), Tripled(2)], ids=["decorated", "named"])
def test_a_host_atom_pickles_as_itself(term):
    back = pickle.loads(pickle.dumps(term))  # noqa: S301 - our own bytes
    assert type(back) is type(term)
    assert nu.run(back)[0] == nu.run(term)[0]


def test_a_host_atom_runs_in_a_spawned_worker():
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert pool.submit(_ran, doubled(Tripled(1))).result() == 6


def test_the_decorated_atom_keeps_its_camel_name():
    assert doubled.__name__ == "Doubled"
    assert doubled.__module__ == __name__


def test_wrapped_without_a_name_does_not_pickle():
    with pytest.raises(pickle.PicklingError):
        pickle.dumps(Bare(1))
