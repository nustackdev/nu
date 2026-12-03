"""The interactions of the ``nustd.mp`` fabric: the executor atoms over ``PoolRef``.

Each is the generic ``nustd.executor`` atom with ``PoolRef()`` as its default
executor slot, so ``Launch()`` addresses the untagged pool. See
``nustd.executor.interactions`` for the slots, sorts and gates, and
``WorkerPool`` for what each verb does to a process.

- create: ``Launch``, ``Workers``
- run work: ``Teleport`` (request/reply), ``Dispatch`` (fire and supervise,
  yields a task handle; ``worker=None`` gives the task a worker of its own)
- end work: ``Revoke`` (pending), ``Interrupt`` (cooperative flag),
  ``Cancel`` (raise into the body; SIGINT on a worker), ``Stop`` (graceful,
  the ladder on a worker), ``Kill`` (SIGKILL the group)
- inspect: ``Status``, ``Wait``

.. warning::

   A ``Dispatch`` body is held as data (a ``Literal``), so it is not part of
   the tree it sits in: no walker, rewrite, analysis or render reaches it.
   Apply any pass the body needs (``nustd.kv.auto_flow_atomic`` among them)
   to the body before building the ``Dispatch``.
"""

from __future__ import annotations

from nustd import executor

from .refs import PoolRef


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
    """Hands out one worker process from the pool and yields its handle."""

    default_ref = PoolRef


class Workers(executor.Workers):
    """Every live worker the pool has handed out, as handles, in launch order."""

    default_ref = PoolRef


class Teleport(executor.Teleport):
    """Runs the body in a pool worker and yields what it produced there."""

    default_ref = PoolRef


class Dispatch(executor.Dispatch):
    """Ships the body to a worker (or one of its own), returns once acked, yields its task handle."""

    default_ref = PoolRef


class Revoke(executor.Revoke):
    """Drops a pending task; on mp a task has started once dispatched, so False."""

    default_ref = PoolRef


class Interrupt(executor.Interrupt):
    """Sets a task's interrupt flag (every task's on a worker). Cooperative."""

    default_ref = PoolRef


class Cancel(executor.Cancel):
    """Raises into a task's body; on a worker, SIGINT to its group."""

    default_ref = PoolRef


class Stop(executor.Stop):
    """Ends a task or a worker gracefully within ``grace``; yields its status."""

    default_ref = PoolRef


class Kill(executor.Kill):
    """SIGKILL to the worker's group (a task's worker): ends it now."""

    default_ref = PoolRef


class Status(executor.Status):
    """Everything the pool knows about a task or worker, alive or gone."""

    default_ref = PoolRef


class Wait(executor.Wait):
    """Waits until a task or worker has ended, at most ``timeout``; yields its status."""

    default_ref = PoolRef
