"""``nustd.threads`` in the conformance suite: revoke, interrupt and sync; async-only bodies refused.

The preset runs two threads, so ``pending`` fills both with cooperative
blockers before it dispatches the body, which then waits in the queue. The
close interrupts the blockers. ``grace`` is short: the close test leaves a
``stubborn()`` body a thread pool can only abandon, ending ``lost``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from _support.executor_bodies import cooperative
from nustd import threads

from . import ExecutorCase


if TYPE_CHECKING:
    from nustd.executor import Facade


WORKERS = 2  # _pending fills exactly this many threads


def _pending(ex: Facade, body: nu.Nu) -> nu.Nu:
    """Both threads busy with blockers, then ``body``: its handle, still queued."""
    return nu.let(
        lambda b0, b1, h: h,
        b0=ex.dispatch(cooperative()),
        b1=ex.dispatch(cooperative()),
        h=ex.dispatch(body),
    )


CASE = ExecutorCase(
    kind="threads",
    provide=lambda body: threads.pool(
        name="conf", max_workers=WORKERS, grace=1.0, strict=True, body=body
    ),
    facade=threads.Executor,
    runners=("async", "sync"),
    pending=_pending,
    marks=(),
    async_bodies=False,
)
