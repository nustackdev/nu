"""Presets over ``nustd.pool.pools.threads``: the bracket that stands a thread pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that
dispatches to it::

    prog = threads.pool(
        name="io",
        limit=8,
        body=nu.let(lambda h: threads.wait(h, 10), h=threads.dispatch(fetch_all())),
    )

Leaving the bracket revokes queued runs (in the pool queue and on held
carriers), interrupts running ones, waits ``grace`` for carriers to end,
and abandons what is left (recorded ``lost``). It is re-exported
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
        limit: the most pool-placed runs running at once, each on a
            carrier of its own; the rest wait in the pool queue, pending
            and revocable. Held carriers (``launch``) do not count.
        grace: how long the close waits for interrupted runs before it
            abandons them.
        ctx: a bracket every carrier enters for itself on the
            provide-site Context and tears down when it ends (once per
            pool-placed run, once per held carrier); every run on that
            carrier sees what it binds. ``launch(ctx=...)`` overrides it.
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
