"""nustd.threads - the thread executor (kind ``"threads"``). Stub: built in wave 1.

A pool of daemon threads in this process: ``dispatch`` runs a body on a
thread and hands back a task handle; ``revoke`` and a cooperative
``interrupt`` reach it; no ``cancel``, ``stop`` or ``kill`` (Python cannot
safely raise into or end another thread). Implements the
``nustd.executor`` protocol; its fabric is
``nustd.threads.fabric.ThreadPool`` (the path ``nustd.executor.kinds``
names), its facade ``threads.Executor``, its preset ``threads.pool(...)``.
"""

from __future__ import annotations


__all__: list[str] = []
