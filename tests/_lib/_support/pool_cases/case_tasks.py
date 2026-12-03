"""tasks in the conformance suite: asyncio tasks in this process, all verbs but kill."""

from __future__ import annotations

from nustd.pool.pools import tasks

from . import PoolCase


CASE = PoolCase(
    kind="tasks",
    module=tasks,
    provide=lambda body, **knobs: tasks.pool(
        name="conf", grace=2.0, strict=True, body=body, **knobs
    ),
)
