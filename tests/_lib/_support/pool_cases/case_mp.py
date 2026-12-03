"""mp in the conformance suite: processes, the reference pool, every capability."""

from __future__ import annotations

from nustd.pool.pools import mp

from . import PoolCase


CASE = PoolCase(
    kind="mp",
    module=mp,
    provide=lambda body, **knobs: mp.pool(name="conf", grace=2.0, body=body, **knobs),
    runners=("async", "sync"),
)
