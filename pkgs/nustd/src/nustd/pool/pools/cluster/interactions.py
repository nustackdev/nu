"""The interactions of ``nustd.pool.pools.cluster``: the pool atoms over ``ActorPoolRef``.

Each is the generic ``nustd.pool`` atom with ``ActorPoolRef()`` as its default pool
slot, so ``Launch()`` addresses the untagged pool. See
``nustd.pool.interactions`` for the slots, sorts and gates, and
``ActorPool`` for what each verb does to a actor.

- carriers: ``Launch``, ``Carriers``
- runs: ``Teleport`` (request/reply), ``Dispatch`` (fire and supervise,
  yields a run handle), ``Revoke``, ``Interrupt``, ``Cancel``
- either: ``Stop``, ``Kill``, ``Status``, ``Wait``

.. warning::

   A ``Dispatch`` body is held as data (a ``Literal``), so it is not part of
   the tree it sits in: no walker, rewrite, analysis or render reaches it.
   Apply any pass the body needs (``nustd.kv.auto_flow_atomic`` among them)
   to the body before building the ``Dispatch``.
"""

from __future__ import annotations

from nustd import pool

from .refs import ActorPoolRef


__all__ = [
    "Cancel",
    "Carriers",
    "Dispatch",
    "Interrupt",
    "Kill",
    "Launch",
    "Revoke",
    "Status",
    "Stop",
    "Teleport",
    "Wait",
]


class Launch(pool.Launch):
    """Provisions one carrier (a Ray actor), holds it, and yields its carrier handle."""

    default_ref = ActorPoolRef


class Carriers(pool.Carriers):
    """Every live carrier of the pool, as handles."""

    default_ref = ActorPoolRef


class Teleport(pool.Teleport):
    """Starts a run of the body and yields what it produced there."""

    default_ref = ActorPoolRef


class Dispatch(pool.Dispatch):
    """Starts a run of the body and yields its run handle once the pool accepted it."""

    default_ref = ActorPoolRef


class Revoke(pool.Revoke):
    """Drops a pending run (in the pool queue or on a held carrier); whether it did."""

    default_ref = ActorPoolRef


class Interrupt(pool.Interrupt):
    """Sets a run's interrupt flag. Cooperative."""

    default_ref = ActorPoolRef


class Cancel(pool.Cancel):
    """Raises into a run's body."""

    default_ref = ActorPoolRef


class Stop(pool.Stop):
    """Ends a run or a carrier gracefully within ``grace``; yields its status."""

    default_ref = ActorPoolRef


class Kill(pool.Kill):
    """Ends a carrier (a run's carrier) by force, now."""

    default_ref = ActorPoolRef


class Status(pool.Status):
    """Everything the pool knows about a run or a carrier, alive or ended."""

    default_ref = ActorPoolRef


class Wait(pool.Wait):
    """Waits until a run or a carrier has ended, at most ``timeout``; yields its status."""

    default_ref = ActorPoolRef
