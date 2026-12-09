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

    def init(**kwargs: object) -> None:
        state["job"] = ("session", next(jobs))
        state["kwargs"] = kwargs
        state["calls"].append(("init", state["job"]))

    def shutdown() -> None:
        state["calls"].append(("shutdown", state["job"]))
        state["job"] = None

    monkeypatch.setattr(ray, "is_initialized", lambda: state["job"] is not None)
    monkeypatch.setattr(ray, "init", init)
    monkeypatch.setattr(ray, "shutdown", shutdown)
    monkeypatch.setattr(resources, "_job", lambda: state["job"])
    monkeypatch.setattr(resources, "_init", {"job": None, "users": 0, "child_kill_off": False})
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


CONFIG = "kill_child_processes_on_worker_exit"


@pytest.mark.parametrize(
    ("given", "want"),
    [
        ({}, {CONFIG: False}),
        ({"_system_config": {"other": 1}}, {"other": 1, CONFIG: False}),
        ({"_system_config": {CONFIG: True}}, {CONFIG: True}),
    ],
)
def test_a_bracket_that_starts_a_local_ray_turns_child_kill_off_for_its_cluster(
    fake, monkeypatch, given, want
):
    monkeypatch.delenv("RAY_kill_child_processes_on_worker_exit", raising=False)
    env = {"env_vars": {"A": "1"}}
    kept = {k: dict(v) for k, v in given.items()}
    bracket = resources.RayCluster(address="local", runtime_env=env, **given)
    bracket.setup(None)  # type: ignore[arg-type]
    assert fake["kwargs"]["_system_config"] == want
    assert fake["kwargs"]["runtime_env"] is env, "the user's runtime_env was changed"
    assert env == {"env_vars": {"A": "1"}}
    assert given == kept, "the user's _system_config was changed"
    bracket.cleanup()


@pytest.mark.parametrize("address", ["auto", "ray://head:10001", None])
def test_a_bracket_joining_a_cluster_passes_no_system_config(fake, monkeypatch, address):
    monkeypatch.delenv("RAY_kill_child_processes_on_worker_exit", raising=False)
    bracket = resources.RayCluster(address=address)
    bracket.setup(None)  # type: ignore[arg-type]
    assert "_system_config" not in fake["kwargs"]
    bracket.cleanup()


def test_a_child_kill_value_in_the_drivers_environment_is_left_to_it(fake, monkeypatch):
    monkeypatch.setenv("RAY_kill_child_processes_on_worker_exit", "1")
    bracket = resources.RayCluster(address="local")
    bracket.setup(None)  # type: ignore[arg-type]
    assert "_system_config" not in fake["kwargs"]
    bracket.cleanup()
