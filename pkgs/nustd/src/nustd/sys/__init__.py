"""Nu surface for what the running Python process has installed: entry points.

Two interactions, no fabric to bind:

    - EntryPoints(group): a Query, every entry point registered under
      ``group``, read live from the installed distributions.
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
]
