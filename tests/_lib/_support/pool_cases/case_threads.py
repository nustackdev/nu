"""threads in the conformance suite: revoke, interrupt and sync; async-only bodies refused.

``grace`` is short: the close test leaves a ``stubborn()`` body a thread
pool can only abandon, ending ``lost``. A thread carrier runs the sync
runner, so the nesting test opens a thread pool inside it.
"""

from __future__ import annotations

from nustd.pool.pools import threads

from . import PoolCase


CASE = PoolCase(
    kind="threads",
    module=threads,
    provide=lambda body, **knobs: threads.pool(
        name="conf", grace=1.0, strict=True, body=body, **knobs
    ),
    runners=("async", "sync"),
    async_bodies=False,
    nest="threads",
)
