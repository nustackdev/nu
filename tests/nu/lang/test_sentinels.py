"""Unit tests for ``nu.lang.sentinels``: UNSET, the internal argument marker."""

from __future__ import annotations

from nu.lang.null import NULL, is_null
from nu.lang.sentinels import UNSET, Sentinel, Unset, is_sentinel


def test_unset_is_a_sentinel() -> None:
    assert isinstance(UNSET, Unset)
    assert isinstance(UNSET, Sentinel)
    assert repr(UNSET) == "<UNSET>"


def test_unset_is_not_null() -> None:
    assert not is_null(UNSET)
    assert UNSET != NULL


def test_is_sentinel_matches_unset_only() -> None:
    assert is_sentinel(UNSET)
    for v in (NULL, 0, None, False, ""):
        assert not is_sentinel(v)


def _held_is_unset(held: dict) -> bool:
    return held["arg"] is UNSET


def test_unset_survives_a_pickle_as_the_same_object() -> None:
    import copy
    import pickle

    held = {"arg": UNSET}
    assert pickle.loads(pickle.dumps(held))["arg"] is UNSET  # noqa: S301 - our own bytes
    assert copy.deepcopy(held)["arg"] is UNSET


def test_unset_reaches_a_spawned_worker_as_unset() -> None:
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert pool.submit(_held_is_unset, {"arg": UNSET}).result()
