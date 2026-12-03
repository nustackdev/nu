"""Handles: what a pool hands out for a carrier or a run, typed.

Two types, both ``dict`` subclasses so a handle stays JSON-safe (str, int,
float and bool values only) and picklable, and crosses to another process
(mp, Ray) with its type:

- ``CarrierHandle``: ``{"kind", "carrier", ...}``. ``carrier`` is the
  carrier's id; the rest belongs to the pool (pid, pgid, actor name, ...).
- ``RunHandle``: ``{"kind", "run", ...}`` plus every key of its carrier's
  handle. ``run`` is the run's id.

What a handle is comes from its type, set where the pool makes it (``Ids``):
code checks ``isinstance``, never which keys are present. A handle read back
as plain data (a stored record, JSON) is typed again once, at that boundary,
by ``as_handle``, the only code here that looks at keys. The carrier of a run
is read from its keys (``carrier_of``), never parsed out of an id. ``kind``
is the pool's kind (``mp``, ``cluster``, ``threads``, ``tasks``), the same
word as its module.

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
from collections.abc import Mapping
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from typing_extensions import Self


__all__ = [
    "CarrierHandle",
    "Handle",
    "Ids",
    "RunHandle",
    "as_handle",
    "carrier_of",
    "new_ids",
]


class Handle(dict):
    """The base of both handle types: a plain dict with a type. Never made bare."""

    __slots__ = ()

    def copy(self) -> Self:
        """A shallow copy of the same type."""
        return type(self)(self)

    @property
    def kind(self) -> str:
        """The pool kind it belongs to."""
        return str(self["kind"])

    @property
    def id(self) -> str:
        """The id of what it names."""
        raise NotImplementedError


class CarrierHandle(Handle):
    """A carrier's handle: ``{"kind", "carrier", ...}`` plus the pool's own keys."""

    __slots__ = ()

    @property
    def id(self) -> str:
        """The carrier's id."""
        return str(self["carrier"])


class RunHandle(Handle):
    """A run's handle: ``{"kind", "run", ...}`` plus every key of its carrier's handle."""

    __slots__ = ()

    @property
    def id(self) -> str:
        """The run's id."""
        return str(self["run"])


def as_handle(data: object) -> Handle:
    """``data`` as a typed handle: a handle as is, a plain mapping typed by its keys.

    The one boundary for handles read back as plain data (a stored record,
    JSON, a dict built by hand).

    Raises:
        TypeError: ``data`` is not a handle.
    """
    if isinstance(data, Handle):
        return data
    if isinstance(data, Mapping) and "kind" in data:
        if "run" in data and "carrier" in data:
            return RunHandle(data)
        if "carrier" in data:
            return CarrierHandle(data)
    msg = f"not a pool handle: {data!r}"
    raise TypeError(msg)


def carrier_of(handle: Handle) -> CarrierHandle:
    """The carrier handle a run handle's keys name. A carrier handle comes back as a copy.

    Raises:
        TypeError: ``handle`` is not a handle.
    """
    if isinstance(handle, CarrierHandle):
        return handle.copy()
    if isinstance(handle, RunHandle):
        return CarrierHandle({k: v for k, v in handle.items() if k != "run"})
    msg = f"not a pool handle: {handle!r}"
    raise TypeError(msg)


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

    def carrier(self, kind: str, n: int | None = None, **keys: object) -> CarrierHandle:
        """A new carrier handle of ``kind``: the common keys, its id, and the pool's own ``keys``.

        Args:
            kind: the pool kind.
            n: the number in its id; the next one when None.
            **keys: the pool's own keys (JSON-safe values).
        """
        number = self.next() if n is None else n
        return CarrierHandle(
            kind=kind,
            carrier=f"{kind}:{self.owner}:c{number}",
            owner=self.owner,
            host=self.host,
            owner_pid=self.pid,
            **keys,
        )

    def run(self, carrier: CarrierHandle, n: int | None = None) -> RunHandle:
        """A new run handle on ``carrier``: every key of the carrier's handle plus ``run``."""
        number = self.next() if n is None else n
        return RunHandle(carrier, run=f"{carrier['kind']}:{self.owner}:r{number}")


def new_ids() -> Ids:
    """A fresh identity for one pool instance: owner id plus a counter."""
    return Ids()
