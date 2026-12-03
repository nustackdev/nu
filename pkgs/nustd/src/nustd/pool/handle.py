"""Handles: what a pool hands out for a carrier or a run, as a plain dict.

A handle is JSON-safe (str, int, float and bool values only), so a record can
store it as is and another process can read it back. Two shapes, told apart
by their keys:

- carrier handle: ``{"kind", "carrier", ...}``. ``carrier`` is the carrier's
  id; the rest belongs to the pool (pid, pgid, actor name, ...).
- run handle: ``{"kind", "run", ...}`` plus every key of its carrier's
  handle. ``run`` is the run's id.

So the carrier of a run is read from its keys (``carrier_of``), never parsed
out of an id. ``kind`` is the pool's kind (``mp``, ``cluster``, ``threads``,
``tasks``), the same word as its module.

Common keys every pool sets on the carrier handle (and so on its runs'):

- ``owner``: the issuing pool instance's random id
- ``host``: the hostname it was issued on
- ``owner_pid``: the issuing process

Ids are unique per pool instance and never reused
(``"<kind>:<owner>:c<n>"``, ``"<kind>:<owner>:r<n>"`` from ``Ids``). Which
carrier a run got by default (one of its own, a spare) is pool policy, kept
in the pool's books, not on the handle.
"""

from __future__ import annotations

import itertools
import os
import secrets
import socket
import threading
from typing import TYPE_CHECKING, TypedDict


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = [
    "RUN_KEYS",
    "Handle",
    "Ids",
    "carrier_of",
    "id_of",
    "is_carrier",
    "is_handle",
    "is_run",
    "kind_of",
    "new_ids",
]


class Handle(TypedDict, total=False):
    """The keys every handle may carry, for type checkers. Pools add their own."""

    kind: str
    carrier: str
    run: str
    owner: str
    host: str
    owner_pid: int


# The keys a run handle adds over its carrier's.
RUN_KEYS = ("run",)


class Ids:
    """One pool instance's identity: an owner id and a counter that never repeats.

    Attributes:
        owner: a short random hex id, fresh per instance.
        host: this machine's hostname.
        pid: this process's id.
    """

    __slots__ = ("_counter", "_lock", "host", "owner", "pid")

    def __init__(self) -> None:
        self.owner = secrets.token_hex(4)
        self.host = socket.gethostname()
        self.pid = os.getpid()
        self._counter = itertools.count()
        self._lock = threading.Lock()

    def next(self) -> int:
        """The next number, thread safe, never repeated in this instance."""
        with self._lock:
            return next(self._counter)

    def carrier(self, kind: str, n: int | None = None, **keys: object) -> dict[str, object]:
        """A new carrier handle of ``kind``: the common keys, its id, and the pool's own ``keys``.

        Args:
            kind: the pool kind.
            n: the number in its id; the next one when None.
            **keys: the pool's own keys (JSON-safe values).
        """
        number = self.next() if n is None else n
        return {
            "kind": kind,
            "carrier": f"{kind}:{self.owner}:c{number}",
            "owner": self.owner,
            "host": self.host,
            "owner_pid": self.pid,
            **keys,
        }

    def run(self, carrier: Mapping[str, object], n: int | None = None) -> dict[str, object]:
        """A new run handle on ``carrier``: every key of the carrier's handle plus ``run``."""
        number = self.next() if n is None else n
        return {**carrier, "run": f"{carrier['kind']}:{self.owner}:r{number}"}


def new_ids() -> Ids:
    """A fresh identity for one pool instance: owner id plus a counter."""
    return Ids()


def is_handle(value: object) -> bool:
    """Whether ``value`` looks like a handle: a dict with ``kind`` and ``carrier`` or ``run``."""
    return isinstance(value, dict) and "kind" in value and ("carrier" in value or "run" in value)


def is_run(handle: Mapping[str, object]) -> bool:
    """Whether ``handle`` is a run handle."""
    return is_handle(handle) and "run" in handle


def is_carrier(handle: Mapping[str, object]) -> bool:
    """Whether ``handle`` is a carrier handle."""
    return is_handle(handle) and "run" not in handle


def kind_of(handle: Mapping[str, object]) -> str:
    """The pool kind a handle belongs to.

    Raises:
        TypeError: ``handle`` is not a handle.
    """
    if not is_handle(handle):
        msg = f"not a pool handle: {handle!r}"
        raise TypeError(msg)
    return str(handle["kind"])


def id_of(handle: Mapping[str, object]) -> str:
    """The id of what ``handle`` names: the run's for a run handle, else the carrier's."""
    if not is_handle(handle):
        msg = f"not a pool handle: {handle!r}"
        raise TypeError(msg)
    return str(handle["run"] if "run" in handle else handle["carrier"])


def carrier_of(handle: Mapping[str, object]) -> dict[str, object]:
    """The carrier handle a run handle's keys name. A carrier handle comes back as a copy.

    Raises:
        TypeError: not a handle, or a run handle with no carrier keys.
    """
    if not is_handle(handle):
        msg = f"not a pool handle: {handle!r}"
        raise TypeError(msg)
    if "carrier" not in handle:
        msg = f"a {handle.get('kind')} run handle with no carrier keys: {handle!r}"
        raise TypeError(msg)
    return {k: v for k, v in handle.items() if k not in RUN_KEYS}
