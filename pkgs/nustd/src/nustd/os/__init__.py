"""``nustd.os``: the process a tree runs in, its working directory, environment and pid.

The process side of Python's ``os``, as terms on one fabric slot,
:data:`PROCESS`. Unbound, it is the process the tree runs in (in a pool
worker, the worker's own); bind a ``FakeProcess`` to give a tree a process of
its own. There is no ``os.path``: pure path work is ``nustd.pathlib``, disk
work the ``nustd.fs`` fabric.

Import it like the stdlib::

    from nustd import os

    nu.run(os.chdir("/srv") >> os.getcwd())
"""

from __future__ import annotations

from nustd.os.fabric import FakeProcess, Process
from nustd.os.functions import chdir, environ, getcwd, getenv, getpid, putenv, unsetenv
from nustd.os.refs import PROCESS, ProcessRef


__all__ = [
    "PROCESS",
    "FakeProcess",
    "Process",
    "ProcessRef",
    "chdir",
    "environ",
    "getcwd",
    "getenv",
    "getpid",
    "putenv",
    "unsetenv",
]
