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
from nu.lang.sentinels import UNSET, Unset
from nustd.pool.interactions import quoted

from .fabric import TaskPool


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import BoolArg, Bracket, FloatArg, IntArg, NoneArg, Nu, StrArg


__all__ = ["pool"]


def pool(
    *,
    name: StrArg = "nu",
    limit: IntArg | NoneArg = None,
    grace: FloatArg = 5.0,
    ctx: Bracket | Nu | Unset = UNSET,
    strict: BoolArg = False,
    tags: Sequence[object] = (),
    body: Nu | Unset = UNSET,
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
            A bracket written here is quoted; any other term yields the
            bracket when the pool opens. Omit it for none.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so what could not cross to an mp carrier fails here too.
        tags: tags for the binding; read one back with ``tasks.Pool(tag)``.
        body: the tree that runs with the pool bound. Leave it out to use
            the preset inside a ``With``, or as an mp carrier's ``ctx``.

    Notes:
        - Async only (``nu.arun``).
        - Every knob is a config child of the ``Provide``, so each can be
          computed; each is read when the pool opens. ``limit`` under 1
          raises ``ValueError`` then. ``ctx`` is a bracket the pool opens,
          so a bracket given as is is quoted as a Literal.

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
        "strict": strict,
    }
    if ctx is not UNSET:
        kwargs["ctx"] = quoted(ctx)
    return Provide(TaskPool, kwargs=kwargs, body=None if body is UNSET else body, tags=tuple(tags))
