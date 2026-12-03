"""Presets over ``nustd.pool.pools.tasks``: the bracket that stands a task pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that
dispatches runs. Every ``TaskPool`` knob is a keyword, plus ``tags`` and
``body``::

    prog = tasks.pool(
        name="cells",
        limit=8,
        body=nu.let(lambda h: tasks.wait(h), h=tasks.dispatch(child)),
    )

Leaving the bracket revokes pending runs and stops the running ones and the
held carriers within ``grace``. Re-exported as ``tasks.pool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import Literal

from .fabric import TaskPool


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import Bracket, Nu


__all__ = ["pool"]


def pool(
    *,
    name: str = "nu",
    limit: int | None = None,
    grace: float = 5.0,
    ctx: Bracket | None = None,
    strict: bool = False,
    tags: Sequence[object] = (),
    body: Nu | None = None,
) -> Provide:
    """Stands up a ``TaskPool`` for the body's duration and ends every run at the end.

    Args:
        name: the pool's name, carried on its handles.
        limit: at most this many placed runs (each on a fresh carrier) at
            once; the rest wait pending in the pool queue. None runs them
            all at once. Held carriers (``launch``) are not counted.
        grace: the budget for ``stop`` and for the close.
        ctx: a bracket every carrier keeps open for its life, each its own,
            entered on the provide-site Context; the runs on that carrier
            see what it binds. ``launch(ctx)`` overrides it per carrier.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so what could not cross to an mp carrier fails here too.
        tags: tags for the binding; read one back with ``tasks.Pool(tag)``.
        body: the tree that runs with the pool bound. Leave it out to use
            the preset inside a ``With``, or as an mp carrier's ``ctx``.

    Notes:
        - Async only (``nu.arun``).
        - Every knob is a config child of the ``Provide``, so each can be
          computed. ``ctx`` is a bracket the pool opens, so it is quoted
          as a Literal.

    Yields:
        A ``Provide`` bracket binding the ``TaskPool``; transparent, it
        yields whatever ``body`` yields.

    Example:
        nu.arun(mp.pool(ctx=tasks.pool(limit=8), body=tree))
    """
    kwargs = {
        "name": name,
        "limit": limit,
        "grace": grace,
        "ctx": Literal(ctx),
        "strict": strict,
    }
    return Provide(TaskPool, kwargs=kwargs, body=body, tags=tuple(tags))
