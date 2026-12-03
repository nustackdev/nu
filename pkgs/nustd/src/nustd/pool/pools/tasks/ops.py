"""The ``nustd.pool.pools.tasks`` ops: the facade with no tag.

``tasks.launch(...)`` is ``tasks.Pool().launch(...)``; for a tag, use the facade,
``tasks.Pool("gpu").launch(...)``. The Context picks the binding a ref reads.
"""

from __future__ import annotations

from .facade import Pool


__all__ = [
    "cancel",
    "carriers",
    "dispatch",
    "interrupt",
    "interrupted",
    "kill",
    "launch",
    "revoke",
    "status",
    "stop",
    "teleport",
    "until_interrupted",
    "wait",
]


launch = Pool().launch
carriers = Pool().carriers
dispatch = Pool().dispatch
teleport = Pool().teleport
revoke = Pool().revoke
interrupt = Pool().interrupt
cancel = Pool().cancel
stop = Pool().stop
kill = Pool().kill
status = Pool().status
wait = Pool().wait
interrupted = Pool.interrupted
until_interrupted = Pool.until_interrupted
