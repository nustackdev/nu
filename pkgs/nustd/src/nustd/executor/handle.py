"""Handles: what an executor hands out for a worker or a task, as a plain dict.

A handle is JSON-safe (str, int, float and bool values only), so a record can
store it as is and another process can read it back. Callers read only
``kind``, ``level`` and ``id``; every other key belongs to the executor that
issued it.

Common keys:

- ``kind``: ``"mp"``, ``"cluster"``, ``"tasks"`` or ``"threads"``
- ``level``: ``"worker"`` or ``"task"``
- ``id``: unique, never reused (``"<kind>:<owner>:..."``)
- ``owner``: the issuing executor instance's random id
- ``host``: the hostname it was issued on
- ``owner_pid``: the issuing process

A task handle on a worker executor (mp, cluster) carries its worker's keys
plus ``job`` and ``owns_worker``, and its id is the worker's id plus a job
suffix (``.j<n>`` for mp, ``:j<n>`` for cluster), so ``worker_of`` can derive
the worker's handle from it.
"""

from __future__ import annotations

import itertools
import os
import re
import secrets
import socket
import threading
from typing import TYPE_CHECKING, TypedDict


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = [
    "Handle",
    "Ids",
    "is_handle",
    "is_task",
    "kind_of",
    "new_ids",
    "worker_of",
]


class Handle(TypedDict, total=False):
    """The keys every handle carries, for type checkers. Executors add their own."""

    kind: str
    level: str
    id: str
    owner: str
    host: str
    owner_pid: int


# The keys a task handle adds over its worker's.
_TASK_KEYS = ("job", "owns_worker")
# A job suffix on a task id: ``.j<n>`` (mp) or ``:j<n>`` (cluster).
_JOB_SUFFIX = re.compile(r"[.:]j\d+$")


class Ids:
    """One executor instance's identity: an owner id and a counter that never repeats.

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

    def base(self, kind: str, level: str) -> dict[str, object]:
        """The common keys for a new handle of ``kind`` at ``level`` (no ``id`` yet)."""
        return {
            "kind": kind,
            "level": level,
            "owner": self.owner,
            "host": self.host,
            "owner_pid": self.pid,
        }


def new_ids() -> Ids:
    """A fresh identity for one executor instance: owner id plus a counter."""
    return Ids()


def is_handle(value: object) -> bool:
    """Whether ``value`` looks like a handle: a dict with ``kind``, ``level`` and ``id``."""
    return isinstance(value, dict) and all(k in value for k in ("kind", "level", "id"))


def kind_of(handle: Mapping[str, object]) -> str:
    """The executor kind a handle belongs to.

    Raises:
        TypeError: ``handle`` is not a handle.
    """
    if not is_handle(handle):
        msg = f"not an executor handle: {handle!r}"
        raise TypeError(msg)
    return str(handle["kind"])


def is_task(handle: Mapping[str, object]) -> bool:
    """Whether ``handle`` is a task handle (else a worker handle)."""
    return handle.get("level") == "task"


def worker_of(handle: Mapping[str, object]) -> dict[str, object]:
    """The worker handle a task handle runs on (mp, cluster). A worker handle comes back as is.

    Raises:
        TypeError: a task handle with no worker (tasks, threads).
    """
    if not is_task(handle):
        return dict(handle)
    if "job" not in handle:
        msg = f"a {handle.get('kind')} task handle has no worker"
        raise TypeError(msg)
    worker = {k: v for k, v in handle.items() if k not in _TASK_KEYS}
    worker["level"] = "worker"
    worker["id"] = _JOB_SUFFIX.sub("", str(handle["id"]))
    return worker
