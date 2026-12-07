"""Nu surface for Python's ``sys``: the standard streams and what the process has installed.

The streams, as Python's ``sys`` names them: ``stdout``, ``stderr`` and
``stdin`` are the stream Refs ``nu.print`` and ``nu.input`` hold, reading as
the stream ``sys`` holds at that moment. To point one elsewhere for a span,
``nustd.contextlib.redirect_stdout``; to catch a body's output apart from
other bodies', ``nustd.capture``.

The entry points:

Two interactions, no fabric to bind:

    - EntryPoints(group, name=UNSET): a Query, every entry point registered
      under ``group`` (only those named ``name`` when given), read live from
      the installed distributions.
    - LoadEntryPoint(PROCESS, ep): an Action, ``ep``'s target imported and
      yielded. Importing mutates the process, so it writes :data:`PROCESS`
      and the effect analysis sees a write, never a pure read.

The ops wrap them and inject the ref::

    import nustd.sys as sys

    eps = nu.run(sys.entry_points("nuspace.extensions"))[0]
    spec = nu.run(sys.load_entry_point(eps[0]))[0]

Each entry is an ``importlib.metadata.EntryPoint``: its ``name``, its
target as ``value`` (``"pkg.mod:attr"``), its ``group`` and ``dist``.
Listing order is the installed order, as ``importlib.metadata`` gives it.
"""

from __future__ import annotations

from nu.core.io import STDERR as stderr  # noqa: N811 - mirrors sys.stderr
from nu.core.io import STDIN as stdin  # noqa: N811 - mirrors sys.stdin
from nu.core.io import STDOUT as stdout  # noqa: N811 - mirrors sys.stdout

from .functions import entry_points, load_entry_point
from .interactions import EntryPoints, LoadEntryPoint
from .refs import PROCESS, ProcessRef


__all__ = [
    "PROCESS",
    "EntryPoints",
    "LoadEntryPoint",
    "ProcessRef",
    "entry_points",
    "load_entry_point",
    "stderr",
    "stdin",
    "stdout",
]
