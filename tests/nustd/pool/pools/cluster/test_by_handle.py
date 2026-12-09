"""The cluster pool's handles over time (tier A): ended carriers let go of their actors; a fresh connect retries.

An ended carrier's record stays readable (up to the pool's kept count) but
holds no Ray actor handle: every verb on it reads the record, none calls the
actor. A fresh driver's connect for ``probe`` / ``reap`` tries again when
the cluster's client server failed to start its session, and only then.
"""

from __future__ import annotations

import pytest

from nustd.pool import CarrierHandle
from nustd.pool.pools.cluster import fabric


class _FakeRay:
    """Ray's ``init`` failing ``fails`` times with ``error``, then connecting."""

    def __init__(self, fails: int, error: BaseException) -> None:
        self.fails = fails
        self.error = error
        self.inits = 0
        self.shutdowns = 0
        self.up = False

    def is_initialized(self) -> bool:
        return self.up

    def init(self, **_: object) -> None:
        self.inits += 1
        if self.inits <= self.fails:
            raise self.error
        self.up = True

    def shutdown(self) -> None:
        self.shutdowns += 1


_SESSION = ConnectionAbortedError("Initialization failure from server:\nTraceback ...")
_HANDLE = CarrierHandle(
    kind="cluster",
    carrier="cluster:x:c1",
    name="nu-x-c1",
    namespace="ns",
    address="ray://10.9.9.9:10001",
)


def test_a_fresh_connect_retries_a_session_the_client_server_failed_to_start(monkeypatch):
    ray = _FakeRay(fails=2, error=_SESSION)
    monkeypatch.setattr(fabric, "_ray", lambda: ray)
    monkeypatch.setattr(fabric, "_SESSION_PAUSE", 0.0, raising=False)
    fabric._connect(_HANDLE)
    assert (ray.inits, ray.up) == (3, True)
    assert ray.shutdowns == 2  # each failed start's half-made session dropped


def test_a_fresh_connect_gives_up_after_a_few_tries(monkeypatch):
    ray = _FakeRay(fails=100, error=_SESSION)
    monkeypatch.setattr(fabric, "_ray", lambda: ray)
    monkeypatch.setattr(fabric, "_SESSION_PAUSE", 0.0, raising=False)
    with pytest.raises(ConnectionAbortedError):
        fabric._connect(_HANDLE)
    assert ray.inits == 3


@pytest.mark.parametrize(
    "error",
    [ConnectionError("Ray Client connection failed"), ValueError("bad address"), RuntimeError("x")],
)
def test_a_fresh_connect_does_not_retry_other_failures(monkeypatch, error):
    ray = _FakeRay(fails=1, error=error)
    monkeypatch.setattr(fabric, "_ray", lambda: ray)
    monkeypatch.setattr(fabric, "_SESSION_PAUSE", 0.0, raising=False)
    with pytest.raises(type(error)):
        fabric._connect(_HANDLE)
    assert ray.inits == 1
