"""The interactions of the ``nustd.cluster`` executor: the executor atoms over ``ActorPoolRef``.

Each is the generic ``nustd.executor`` atom with ``ActorPoolRef()`` as its
default executor slot, so ``Launch()`` addresses the untagged pool. See
``nustd.executor.interactions`` for the slots, sorts and gates, and
``ActorPool`` for what each verb does to an actor.

- create: ``Launch``, ``Workers``
- run work: ``Teleport`` (request/reply; cancelling it cancels the body on
  the actor), ``Dispatch`` (fire and supervise, yields a task handle;
  ``worker=None`` gives the task an actor of its own)
- end work: ``Revoke`` (pending), ``Interrupt`` (cooperative flag),
  ``Cancel`` (raise into the body), ``Stop`` (graceful), ``Kill``
  (``ray.kill``)
- inspect: ``Status``, ``Wait``

All async only: run them with ``nu.arun``.

.. warning::

   A ``Dispatch`` body is held as data (a ``Literal``), so it is not part of
   the tree it sits in: no walker, rewrite, analysis or render reaches it.
   Apply any pass the body needs to the body before building the
   ``Dispatch``.
"""

from __future__ import annotations

from nustd import executor

from .refs import ActorPoolRef


__all__ = [
    "Cancel",
    "Dispatch",
    "Interrupt",
    "Kill",
    "Launch",
    "Revoke",
    "Status",
    "Stop",
    "Teleport",
    "Wait",
    "Workers",
]


class Launch(executor.Launch):
    """Creates one actor in the pool and yields its worker handle."""

    default_ref = ActorPoolRef


class Workers(executor.Workers):
    """Every live actor the pool has handed out, as handles, in launch order."""

    default_ref = ActorPoolRef


class Teleport(executor.Teleport):
    """Runs the body on an actor and yields what it produced there."""

    default_ref = ActorPoolRef


class Dispatch(executor.Dispatch):
    """Ships the body to an actor (or one of its own), returns once acked, yields its task handle."""

    default_ref = ActorPoolRef


class Revoke(executor.Revoke):
    """Drops a pending task; on cluster a task has started once dispatched, so False."""

    default_ref = ActorPoolRef


class Interrupt(executor.Interrupt):
    """Sets a task's interrupt flag (every task's on a worker). Cooperative."""

    default_ref = ActorPoolRef


class Cancel(executor.Cancel):
    """Cancels a task's body at its next await on the actor (every body on a worker)."""

    default_ref = ActorPoolRef


class Stop(executor.Stop):
    """Ends a task or an actor gracefully within ``grace``; yields its status."""

    default_ref = ActorPoolRef


class Kill(executor.Kill):
    """``ray.kill`` on the actor (a task's actor): ends it now."""

    default_ref = ActorPoolRef


class Status(executor.Status):
    """Everything the pool knows about a task or actor, alive or gone."""

    default_ref = ActorPoolRef


class Wait(executor.Wait):
    """Waits until a task or actor has ended, at most ``timeout``; yields its status."""

    default_ref = ActorPoolRef
