"""The stop sequence on a started run, shared by every pool: interrupt, cancel, wait out the grace.

``stop(run, grace)`` in the ontology's words: interrupt, cancel where the
pool has ``cancel``, wait out the grace. The interrupt goes first and gets
``POLITE`` of the grace on its own; then the cancel, and the rest of the
grace. A pool without ``cancel`` (threads) gives the interrupt all of it.
What comes after (an escalation on the carrier, or nothing) is the pool's.

Both forms wait on the run's ``RunBook`` record, so they return as soon as
the run ends. A wait cut short (a cancellation, a ``KeyboardInterrupt``)
still sends the cancel before it goes on up, so a stop cancelled midway
never leaves the run asked and unreached.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Callable

    from .book import RunBook
    from .handle import RunHandle
    from .records import RunStatus


__all__ = ["POLITE", "astop_run", "stop_run"]


# The share of a stop's grace the interrupt gets before the cancel.
POLITE = 0.6


def stop_run(
    book: RunBook,
    run: RunHandle | str,
    grace: float,
    *,
    interrupt: Callable[[], object],
    cancel: Callable[[], object] | None,
) -> RunStatus:
    """The stop sequence, blocking the calling thread; the run's status at its end or at ``grace``.

    Args:
        book: the pool's run book.
        run: the run (started; a pending one is the pool's to revoke first).
        grace: the whole budget.
        interrupt: delivers the interrupt.
        cancel: delivers the cancel; None for a pool without ``cancel``.
    """
    end = time.monotonic() + grace
    try:
        interrupt()
        status = book.wait(run, POLITE * grace if cancel is not None else grace)
        if status.alive and cancel is not None:
            cancel()
            status = book.wait(run, max(end - time.monotonic(), 0.0))
    except BaseException:
        if cancel is not None:
            cancel()
        raise
    return status


async def astop_run(
    book: RunBook,
    run: RunHandle | str,
    grace: float,
    *,
    interrupt: Callable[[], object],
    cancel: Callable[[], object] | None,
) -> RunStatus:
    """``stop_run`` on the running loop: the waits are awaits, no thread is held."""
    end = time.monotonic() + grace
    try:
        interrupt()
        status = await book.await_(run, POLITE * grace if cancel is not None else grace)
        if status.alive and cancel is not None:
            cancel()
            status = await book.await_(run, max(end - time.monotonic(), 0.0))
    except BaseException:
        if cancel is not None:
            cancel()
        raise
    return status
