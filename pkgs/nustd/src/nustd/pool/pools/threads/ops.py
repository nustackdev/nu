"""The ``nustd.pool.pools.threads`` ops: the facade with no tag.

``threads.launch(...)`` is ``threads.Pool().launch(...)``; for a tag, use the facade,
``threads.Pool("gpu").launch(...)``. The Context picks the binding a ref reads.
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
