"""The interactions of ``nustd.tasks``: the executor atoms over ``TaskGroupRef``.

Each is the generic ``nustd.executor`` atom with ``TaskGroupRef()`` as its
default executor slot, so ``Dispatch()`` addresses the untagged group. See
``nustd.executor.interactions`` for the slots, sorts and gates, and
``TaskGroup`` for what each verb does to a task.

- run work: ``Dispatch`` (fire and supervise, yields a task handle at once)
- end work: ``Revoke`` (pending), ``Interrupt`` (cooperative flag),
  ``Cancel`` (a cancel at the body's next await), ``Stop`` (interrupt, then
  cancel within ``grace``)
- inspect: ``Status``, ``Wait``

``Launch``, ``Workers``, ``Teleport`` and ``Kill`` are not here: a task group
has no workers and no forced end, and the generic atoms raise
``Unsupported`` for it.

.. warning::

   A ``Dispatch`` body is held as data (a ``Literal``), so no pass over the
   enclosing tree reaches it. Apply any pass the body needs to the body
   before building the ``Dispatch``.
"""

from __future__ import annotations

from nustd import executor

from .refs import TaskGroupRef


__all__ = ["Cancel", "Dispatch", "Interrupt", "Revoke", "Status", "Stop", "Wait"]


class Dispatch(executor.Dispatch):
    """Runs the body as an asyncio task in the group; yields its task handle at once."""

    default_ref = TaskGroupRef


class Revoke(executor.Revoke):
    """Drops a task still waiting for a slot, so it never starts; whether it was."""

    default_ref = TaskGroupRef


class Interrupt(executor.Interrupt):
    """Sets a task's interrupt flag. Cooperative."""

    default_ref = TaskGroupRef


class Cancel(executor.Cancel):
    """Raises ``CancelledError`` into a task's body at its next await."""

    default_ref = TaskGroupRef


class Stop(executor.Stop):
    """Interrupts a task, cancels it at 60% of ``grace``; yields its status."""

    default_ref = TaskGroupRef


class Status(executor.Status):
    """Everything the group knows about a task, alive or ended."""

    default_ref = TaskGroupRef


class Wait(executor.Wait):
    """Waits until a task has ended, at most ``timeout``; yields its status."""

    default_ref = TaskGroupRef
