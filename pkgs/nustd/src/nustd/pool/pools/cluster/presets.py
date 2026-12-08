"""Presets over ``nustd.pool.pools.cluster``: the bracket that stands an actor pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that uses the
actors, inside a Ray connection (``RayCluster``, or a ``ray.init`` already
made). Every ``ActorPool`` knob is a keyword here, plus ``tags`` for a pool
that is not the only one in scope, and ``body`` for the tree itself::

    prog = nu.Provide(cluster.RayCluster, kwargs={"address": "ray://10.0.0.1:10001"},
        body=cluster.pool(
            name="cells",
            num_gpus=1,
            body=nu.let(lambda c: cluster.teleport(work, c), c=cluster.launch()),
        ),
    )

Leaving the bracket stops every actor still up, all at once, within
``grace``. It is re-exported at package level as ``cluster.pool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang.sentinels import UNSET, Unset
from nustd.pool.interactions import quoted

from .fabric import ActorPool


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import BoolArg, Bracket, DictArg, FloatArg, IntArg, NoneArg, Nu, StrArg


__all__ = ["pool"]


def pool(
    *,
    ctx: Bracket | Nu | Unset = UNSET,
    limit: IntArg | NoneArg = None,
    name: StrArg = "nu",
    grace: FloatArg = 5.0,
    ready_timeout: FloatArg = 60.0,
    ack_timeout: FloatArg = 30.0,
    num_cpus: FloatArg | Unset = UNSET,
    num_gpus: FloatArg | Unset = UNSET,
    node: StrArg | Unset = UNSET,
    resources: DictArg[str, float] | Unset = UNSET,
    namespace: StrArg | Unset = UNSET,
    detached: BoolArg = False,
    tags: Sequence[object] = (),
    body: Nu | Unset = UNSET,
) -> Provide:
    """Stands up an ``ActorPool`` for the body's duration and stops every actor at the end.

    Args:
        ctx: the bracket each actor enters once, on the actor, and tears
            down when it stops; each actor holds its own. ``Launch`` can
            override it per carrier. A bracket written here is quoted;
            any other term yields the bracket when the pool opens. Omit it
            for none.
        limit: the most actors the pool places itself at once; None for no
            limit. Runs the pool places itself wait pending in the pool
            queue over it. Held actors (``launch``) never count.
        name: the pool's name, part of every actor's name.
        grace: the budget for ending an actor, and for the close.
        ready_timeout: how long a launch waits for an actor to be placed
            and ready.
        ack_timeout: how long a dispatch waits for the actor's ack.
        num_cpus: CPUs each actor reserves; Ray's default when omitted.
        num_gpus: GPUs each actor reserves; none when omitted.
        node: place every actor on this node (``"red"``, ``"blue"``); any
            node when omitted.
        resources: custom Ray resources each actor reserves.
        namespace: the Ray namespace the actors are named in; the
            driver's when omitted.
        detached: actors outlive their driver. Off by default, so nothing
            outlives the host.
        tags: tags for the binding, so two pools in one scope can be told
            apart; read one back with ``cluster.Pool(tag)``.
        body: the tree that runs with the pool bound.

    Notes:
        - Every knob is a config child of the ``Provide``, so each can be
          computed; each is read when the pool opens. ``ctx`` is a bracket
          the actors open, so a bracket given as is is quoted as a Literal.
        - Async only: run the tree with ``nu.arun``.

    Yields:
        A ``Provide`` bracket binding the ``ActorPool``; transparent, it
        yields whatever ``body`` yields.
    """
    given = {
        "ctx": UNSET if ctx is UNSET else quoted(ctx),
        "resources": resources,
        "limit": limit,
        "name": name,
        "grace": grace,
        "ready_timeout": ready_timeout,
        "ack_timeout": ack_timeout,
        "num_cpus": num_cpus,
        "num_gpus": num_gpus,
        "node": node,
        "namespace": namespace,
        "detached": detached,
    }
    # An omitted knob is no child: the fabric's own default applies.
    kwargs = {k: v for k, v in given.items() if v is not UNSET}
    return Provide(ActorPool, kwargs=kwargs, body=None if body is UNSET else body, tags=tuple(tags))
