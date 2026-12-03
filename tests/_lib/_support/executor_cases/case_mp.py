"""``nustd.mp`` in the conformance suite: the reference executor, every capability."""

from __future__ import annotations

from nustd import mp

from . import ExecutorCase


CASE = ExecutorCase(
    kind="mp",
    provide=lambda body: mp.pool(name="conf", grace=2.0, body=body),
    facade=mp.Executor,
    runners=("async", "sync"),
    pending=None,
    marks=(),
)
