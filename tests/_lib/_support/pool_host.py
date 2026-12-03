"""A host process running a ``ProcessPool``, for the tests that kill or signal the host.

Run as ``python -m _support.pool_host <mode>`` with ``tests/_lib`` on
``PYTHONPATH``. Every line it prints is one JSON object, so the test can read
its state while it runs.

Modes:

- ``kill``: three carriers, one idle, one holding its loop in a sync sleep, one
  whose body started a ``sleep`` subprocess. Prints their pids and pgids and
  the subprocess's pid, then sleeps until killed. The test SIGKILLs it and
  checks nothing survives.
- ``sigint``: two carriers, one spinning in a sync busy loop, one idle. Prints
  ``ready``, sleeps until a SIGINT lands on it, then reports whether the
  carriers were left alone (the spin still running, the idle one answering),
  cleans up in order and exits 0.
- ``exit``: two carriers, one holding its loop in a sync sleep, and no cleanup
  at all: the host just returns. Carriers are not daemon processes, so without
  the pool's own atexit hook the interpreter would join them forever.
"""

from __future__ import annotations

import json
import os
import sys
import time

import nu
from _support.pool_carriers import Block, Sleeper, Spin
from nustd.pool.pools.mp import ProcessPool


def _say(**fields: object) -> None:
    sys.stdout.write(json.dumps(fields) + "\n")
    sys.stdout.flush()


def _kill_mode() -> None:
    pool = ProcessPool(name="host")
    pool.setup(None)
    idle = pool.launch()
    blocked = pool.launch()
    parent = pool.launch()
    pool.dispatch(Block(600), blocked)
    sleeper = pool.teleport(Sleeper(600), parent)
    _say(
        host=os.getpid(),
        carriers=[
            [w, pool.status(w).handle["pid"], pool.status(w).handle.get("pgid")]
            for w in (idle, blocked, parent)
        ],
        sleeper=sleeper,
    )
    time.sleep(600)


def _sigint_mode() -> None:
    pool = ProcessPool(name="host")
    pool.setup(None)
    spinning = pool.launch()
    idle = pool.launch()
    pool.dispatch(Spin(600), spinning)
    _say(
        ready=True,
        host=os.getpid(),
        pids=[pool.status(spinning).handle["pid"], pool.status(idle).handle["pid"]],
    )
    try:
        time.sleep(600)
    except KeyboardInterrupt:
        time.sleep(0.3)  # had the SIGINT reached the spinning carrier, its body would be over
        _say(
            interrupted=True,
            spin_running=pool.status(spinning).run is not None,
            idle_answers=pool.teleport(nu.Add(1, 2), idle),
        )
        pool.cleanup()
        _say(cleaned=True, carriers=pool.carriers())
        return
    _say(interrupted=False)


def _exit_mode() -> None:
    pool = ProcessPool(name="host")
    pool.setup(None)
    idle = pool.launch()
    blocked = pool.launch()
    pool.dispatch(Block(600), blocked)
    _say(
        host=os.getpid(), pids=[pool.status(idle).handle["pid"], pool.status(blocked).handle["pid"]]
    )
    # No cleanup: the pool is simply dropped on the floor at interpreter exit.


if __name__ == "__main__":
    {"kill": _kill_mode, "sigint": _sigint_mode, "exit": _exit_mode}[sys.argv[1]]()
