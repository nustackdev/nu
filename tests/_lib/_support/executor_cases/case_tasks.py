"""``nustd.tasks`` in the conformance suite: in-process asyncio tasks, all verbs but kill."""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from _support.executor_bodies import cooperative
from nustd import tasks

from . import ExecutorCase


if TYPE_CHECKING:
    from nustd.executor import Facade


def _pending(ex: Facade, body: nu.Nu) -> nu.Nu:
    """With ``limit=1``: a blocker takes the one slot, so ``body`` waits pending behind it."""
    return nu.let(lambda blocker: ex.dispatch(body), blocker=ex.dispatch(cooperative()))


CASE = ExecutorCase(
    kind="tasks",
    provide=lambda body: tasks.group(name="conf", limit=1, grace=2.0, strict=True, body=body),
    facade=tasks.Executor,
    runners=("async",),
    pending=_pending,
)
