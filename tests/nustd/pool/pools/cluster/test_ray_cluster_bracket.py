"""RayCluster's shared init, with Ray faked: who shuts Ray down, and when."""

from __future__ import annotations

import itertools

import pytest
import ray

from nustd.pool.pools.cluster.fabric import resources


@pytest.fixture
def fake(monkeypatch):
    """A fake Ray: init starts a new job, shutdown ends it; the calls are recorded."""
    state: dict = {"job": None, "calls": []}
    jobs = itertools.count(1)

    def init(**_kwargs: object) -> None:
        state["job"] = ("session", next(jobs))
        state["calls"].append(("init", state["job"]))

    def shutdown() -> None:
        state["calls"].append(("shutdown", state["job"]))
        state["job"] = None

    monkeypatch.setattr(ray, "is_initialized", lambda: state["job"] is not None)
    monkeypatch.setattr(ray, "init", init)
    monkeypatch.setattr(ray, "shutdown", shutdown)
    monkeypatch.setattr(resources, "_job", lambda: state["job"])
    monkeypatch.setattr(resources, "_init", {"job": None, "users": 0})
    return state


def test_a_bracket_whose_ray_the_user_shut_down_leaves_a_newer_one_up(fake):
    old, new = resources.RayCluster(), resources.RayCluster()
    old.setup(None)  # type: ignore[arg-type]
    ray.shutdown()  # the user's own
    new.setup(None)  # type: ignore[arg-type]
    old.cleanup()
    assert fake["job"] == ("session", 2), (
        f"the old bracket shut down the new one's Ray: {fake['calls']}"
    )
    new.cleanup()
    assert fake["job"] is None


def test_brackets_sharing_one_init_shut_it_down_with_the_last(fake):
    a, b = resources.RayCluster(), resources.RayCluster()
    a.setup(None)  # type: ignore[arg-type]
    b.setup(None)  # type: ignore[arg-type]
    a.cleanup()
    assert fake["job"] == ("session", 1)
    b.cleanup()
    assert fake["job"] is None
