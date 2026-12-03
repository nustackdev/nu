"""The records and their words: ``RunStatus``, ``CarrierStatus``, states, exits, causes.

States (both nouns): ``pending``, ``running``, ``stopping``, ``ended``.

Exits belong to runs (closed set): ``ok``, ``failed``, ``revoked``,
``interrupted``, ``cancelled``, ``stopped``, ``killed``, ``lost``. The rule,
``exit_of``:

- a run that ends with no verb asked is ``ok`` or ``failed``;
- a run that ends after a verb was asked takes the strongest verb in effect
  (``interrupted`` < ``cancelled`` < ``stopped`` < ``killed``), whether it
  returned or raised; a raised error is kept on the status;
- ``lost`` means its carrier ended ``crashed``, ``init_failed`` or
  ``parent_died`` (nobody asked) and overrides everything;
- ``revoked`` means it never started.

Causes belong to carriers (closed set): ``stopped``, ``killed``,
``crashed``, ``init_failed``, ``parent_died``. How a cause is worked out
(exit codes, signal rungs, Ray errors) is the carrier's pool's business,
not the protocol's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from .handle import CarrierHandle, RunHandle


__all__ = [
    "CAUSES",
    "EXITS",
    "LET_GO",
    "LOST_CAUSES",
    "STATES",
    "VERB_EXITS",
    "CarrierStatus",
    "RunStatus",
    "exit_of",
    "let_go",
    "stronger",
]


STATES = ("pending", "running", "stopping", "ended")
EXITS = ("ok", "failed", "revoked", "interrupted", "cancelled", "stopped", "killed", "lost")
CAUSES = ("stopped", "killed", "crashed", "init_failed", "parent_died")
# The verbs that set a run's exit, weakest first.
VERB_EXITS = ("interrupted", "cancelled", "stopped", "killed")
# Carrier causes that make a run on it ``lost``.
LOST_CAUSES = frozenset({"crashed", "init_failed", "parent_died"})
# Causes meaning the pool let the carrier go because it was asked to.
LET_GO = frozenset({"stopped", "killed"})

_RANK = {verb: i for i, verb in enumerate(VERB_EXITS)}


def let_go(cause: str | None) -> bool:
    """Whether a carrier ended because someone asked (``stopped`` or ``killed``)."""
    return cause in LET_GO


def stronger(a: str | None, b: str | None) -> str | None:
    """The stronger of two asked verbs (``interrupted`` < ``cancelled`` < ``stopped`` < ``killed``)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if _RANK[a] >= _RANK[b] else b


def exit_of(asked: str | None, *, failed: bool, cause: str | None = None) -> str:
    """A run's exit, from the strongest verb asked, whether it raised, and its carrier's cause.

    Args:
        asked: the strongest verb in effect when it ended, or None.
        failed: whether the body raised.
        cause: the cause its carrier ended with, when that is what ended the
            run. ``stopped`` and ``killed`` count as verbs asked.
    """
    if cause in LOST_CAUSES:
        return "lost"
    if cause in LET_GO:
        asked = stronger(asked, cause)
    if asked is not None:
        return asked
    return "failed" if failed else "ok"


@dataclass(frozen=True)
class RunStatus:
    """One run, as its pool knows it: a snapshot, readable alive and after.

    Attributes:
        handle: its run handle.
        state: ``"pending"``, ``"running"``, ``"stopping"`` or ``"ended"``.
        exit: its exit once ended (see the module), else None.
        error: what failed it, or what it raised while ending.
        started_at: wall clock time it started running; None if it never did.
        ended_at: wall clock time it ended.
        interrupted_at: wall clock time an interrupt was asked.
    """

    handle: RunHandle
    state: str
    exit: str | None = None
    error: BaseException | None = None
    started_at: float | None = None
    ended_at: float | None = None
    interrupted_at: float | None = None

    @property
    def alive(self) -> bool:
        """Whether it has not ended yet."""
        return self.state != "ended"

    @property
    def id(self) -> str:
        """The run's id."""
        return str(self.handle["run"])


@dataclass(frozen=True)
class CarrierStatus:
    """One carrier, as its pool knows it: a snapshot, readable alive and after.

    Attributes:
        handle: its carrier handle.
        state: ``"pending"`` (being provisioned), ``"running"`` (up, busy
            or idle), ``"stopping"`` or ``"ended"``.
        cause: why it ended, once ended (see the module), else None.
        exitcode: its process exit code, where it has one (mp, cluster).
        run: the handle of the run on it now, None when idle.
        queued: the handles of the runs waiting on it, oldest first.
        errors: its runs' last ``(run id, error)`` pairs, oldest first.
        started_at: wall clock time it came up.
        ended_at: wall clock time it ended.
    """

    handle: CarrierHandle
    state: str
    cause: str | None = None
    exitcode: int | None = None
    run: RunHandle | None = None
    queued: tuple[RunHandle, ...] = ()
    errors: tuple[tuple[str, BaseException], ...] = ()
    started_at: float | None = None
    ended_at: float | None = None

    @property
    def alive(self) -> bool:
        """Whether it has not ended yet."""
        return self.state != "ended"

    @property
    def id(self) -> str:
        """The carrier's id."""
        return str(self.handle["carrier"])
