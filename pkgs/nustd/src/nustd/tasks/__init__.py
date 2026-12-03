"""nustd.tasks - the managed asyncio task executor (kind ``"tasks"``). Stub: built in wave 1.

A task group in this process: ``dispatch`` runs a body as an asyncio task
and hands back a task handle; ``revoke``, ``interrupt``, ``cancel`` and
``stop`` reach it; no ``kill`` (no isolation). Implements the
``nustd.executor`` protocol; its fabric is ``nustd.tasks.fabric.TaskGroup``
(the path ``nustd.executor.kinds`` names), its facade ``tasks.Executor``,
its preset ``tasks.group(...)``.
"""

from __future__ import annotations


__all__: list[str] = []
