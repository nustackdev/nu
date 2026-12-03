"""Presets over ``nustd.pool.pools.threads``: the bracket that stands a thread pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that
dispatches to it::

    prog = threads.pool(
        name="io",
        limit=8,
        body=nu.let(lambda h: threads.wait(h, 10), h=threads.dispatch(fetch_all())),
    )

Leaving the bracket revokes queued runs, interrupts running ones, waits
``grace``, and abandons what is left (recorded ``lost``). It is re-exported
at package level as ``threads.pool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import Literal

from .fabric import ThreadPool


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import Bracket, Nu


__all__ = ["pool"]


def pool(
    *,
    name: str = "nu",
    limit: int = 4,
    grace: float = 5.0,
    ctx: Bracket | None = None,
    strict: bool = False,
    tags: Sequence[object] = (),
    body: Nu | None = None,
) -> Provide:
    """Stands up a ``ThreadPool`` for the body's duration and closes it at the end.

    Args:
        name: the pool's name; its threads are named ``nu:{name}-t{n}``.
        limit: the most bodies running at once; the rest queue,
            pending and revocable.
        grace: how long the close waits for interrupted runs before it
            abandons them.
        ctx: a bracket entered once on the provide-site Context; every
            body sees what it binds.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so a body that could not cross to a process fails here too.
        tags: tags for the binding; read one back with
            ``threads.Pool(tag)``.
        body: the tree that runs with the pool bound. Leave it out to use
            the preset inside a ``With``.

    Notes:
        - Works under ``nu.run`` and ``nu.arun``. Under ``nu.arun`` the
          close waits on the loop without blocking it.
        - ``ctx`` is a bracket the pool opens, not run here, so it is
          quoted as a Literal.

    Yields:
        A ``Provide`` bracket binding the ``ThreadPool``; transparent, it
        yields whatever ``body`` yields.

    Example:
        nu.run(threads.pool(limit=2, body=tree))
    """
    kwargs = {
        "name": name,
        "limit": limit,
        "grace": grace,
        # A term handed to the pool as data, not evaluated in this tree.
        "ctx": Literal(ctx),
        "strict": strict,
    }
    return Provide(ThreadPool, kwargs=kwargs, body=body, tags=tuple(tags))
