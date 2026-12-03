"""The interactions of the ``nustd.threads`` fabric: the executor atoms over ``ThreadPoolRef``.

Each is the generic ``nustd.executor`` atom with ``ThreadPoolRef()`` as its
default executor slot. Only the verbs a thread pool has are here; the
generic ``Cancel``, ``Stop``, ``Kill``, ``Launch``, ``Workers`` and
``Teleport`` given a ``ThreadPoolRef`` raise ``Unsupported`` at build.

- run work: ``Dispatch`` (queue a body, yields its task handle at once)
- end work: ``Revoke`` (still queued), ``Interrupt`` (cooperative flag)
- inspect: ``Status``, ``Wait``

.. warning::

   A ``Dispatch`` body is held as data (a ``Literal``): no pass over the
   enclosing tree reaches it. Apply what it needs to the body itself.
"""

from __future__ import annotations

from nustd import executor

from .refs import ThreadPoolRef


__all__ = ["Dispatch", "Interrupt", "Revoke", "Status", "Wait"]


class Dispatch(executor.Dispatch):
    """Queues the body on the thread pool and yields its task handle at once. Async-only bodies are refused."""

    default_ref = ThreadPoolRef


class Revoke(executor.Revoke):
    """Takes a queued task back so it never starts; False once a thread took it."""

    default_ref = ThreadPoolRef


class Interrupt(executor.Interrupt):
    """Sets a task's interrupt flag. Cooperative: the body decides."""

    default_ref = ThreadPoolRef


class Status(executor.Status):
    """Everything the pool knows about a task, alive or ended."""

    default_ref = ThreadPoolRef


class Wait(executor.Wait):
    """Waits until a task has ended, at most ``timeout``; yields its status."""

    default_ref = ThreadPoolRef
