"""The shared vocabulary: ``Status``, states, exits, causes, and the rules that pick them.

States (workers and tasks): ``pending``, ``running``, ``stopping``, ``ended``.

Exits (tasks, closed set): ``ok``, ``failed``, ``revoked``, ``interrupted``,
``cancelled``, ``stopped``, ``killed``, ``lost``. The rule, ``exit_of``:

- a task that ends with no verb asked is ``ok`` or ``failed``;
- a task that ends after a verb was asked takes the strongest verb in effect
  (``interrupted`` < ``cancelled`` < ``stopped`` < ``killed``), whether it
  returned or raised; a raised error is kept on the status;
- ``lost`` means its worker or owner died without anyone asking (cause
  ``crashed``, ``init_failed`` or ``parent_died``) and overrides everything;
- ``revoked`` means it never started.

Causes (workers, closed set): ``stopped``, ``killed``, ``crashed``,
``init_failed``, ``parent_died``. The rule, ``cause_of``: ``stopped`` and
``killed`` mean this executor ended the worker because it was asked to; any
other end (an outside signal, the OOM killer, a lost node) is ``crashed``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from .handle import Handle


__all__ = [
    "CAUSES",
    "EXITS",
    "LET_GO",
    "LOST_CAUSES",
    "STATES",
    "VERB_EXITS",
    "Status",
    "cause_of",
    "exit_of",
    "let_go",
    "stronger",
]


STATES = ("pending", "running", "stopping", "ended")
EXITS = ("ok", "failed", "revoked", "interrupted", "cancelled", "stopped", "killed", "lost")
CAUSES = ("stopped", "killed", "crashed", "init_failed", "parent_died")
# The verbs that set a task's exit, weakest first.
VERB_EXITS = ("interrupted", "cancelled", "stopped", "killed")
# Worker causes that make a task on it ``lost``.
LOST_CAUSES = frozenset({"crashed", "init_failed", "parent_died"})
# Causes meaning the executor let the worker go because it was asked to.
LET_GO = frozenset({"stopped", "killed"})

_RANK = {verb: i for i, verb in enumerate(VERB_EXITS)}


def let_go(cause: str | None) -> bool:
    """Whether a worker ended because someone asked (``stopped`` or ``killed``)."""
    return cause in LET_GO


def stronger(a: str | None, b: str | None) -> str | None:
    """The stronger of two asked verbs (``interrupted`` < ``cancelled`` < ``stopped`` < ``killed``)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if _RANK[a] >= _RANK[b] else b


def exit_of(asked: str | None, *, failed: bool, cause: str | None = None) -> str:
    """A task's exit, from the strongest verb asked, whether it raised, and its worker's cause.

    Args:
        asked: the strongest verb in effect when it ended, or None.
        failed: whether the body raised.
        cause: the cause its worker or owner ended with, when that is what
            ended the task. ``stopped`` and ``killed`` count as verbs asked.
    """
    if cause in LOST_CAUSES:
        return "lost"
    if cause in LET_GO:
        asked = stronger(asked, cause)
    if asked is not None:
        return asked
    return "failed" if failed else "ok"


def cause_of(
    hint: str | None,
    exitcode: int | None,
    *,
    started: bool,
    escalated: bool = False,
    outside_kill: bool = False,
) -> str:
    """Why a worker ended: who started its end, else what the exit says.

    Args:
        hint: what this executor was asked to do to it (``stopped``,
            ``killed``, ``init_failed``, ``parent_died``), or None.
        exitcode: its exit code, None when unknown.
        started: whether it ever came up (an end before that is ``init_failed``).
        escalated: a stop that had to reach its forced rung (SIGTERM on
            mp), so the end was by force: ``killed``.
        outside_kill: a forced end this executor did not send while
            stopping politely: ``crashed``.
    """
    if hint == "stopped":
        if escalated:
            return "killed"
        return "crashed" if outside_kill else "stopped"
    if hint is not None:
        return hint
    if not started:
        return "init_failed"
    return "stopped" if exitcode == 0 else "crashed"


@dataclass(frozen=True)
class Status:
    """One worker or task, as its executor knows it: a snapshot, readable alive and after.

    Attributes:
        handle: the handle it was issued under.
        level: ``"worker"`` or ``"task"``.
        state: ``"pending"``, ``"running"``, ``"stopping"`` or ``"ended"``.
        exit: a task's exit once ended (see the module), else None.
        cause: a worker's cause once ended; a task's when its exit is
            ``lost`` or ``killed``.
        exitcode: the process exit code (mp, cluster workers).
        error: what failed the task, or what it raised while ending.
        started_at: wall clock time it started running.
        ended_at: wall clock time it ended.
        interrupted_at: wall clock time an interrupt was asked.
        jobs: a worker's running task ids.
        errors: a worker's last ``(task id, error)`` pairs, oldest first.
    """

    handle: Handle
    level: str
    state: str
    exit: str | None = None
    cause: str | None = None
    exitcode: int | None = None
    error: BaseException | None = None
    started_at: float | None = None
    ended_at: float | None = None
    interrupted_at: float | None = None
    jobs: tuple[str, ...] = ()
    errors: tuple[tuple[str, BaseException], ...] = ()

    @property
    def alive(self) -> bool:
        """Whether it has not ended yet."""
        return self.state != "ended"

    @property
    def id(self) -> str:
        """The handle's id."""
        return str(self.handle["id"])
