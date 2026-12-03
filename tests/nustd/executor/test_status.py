"""The vocabulary rules: exits, causes, ``let_go``."""

from __future__ import annotations

import pytest

from nustd.executor import CAUSES, EXITS, LET_GO, STATES, StatusRecord, cause_of, exit_of, let_go


def test_the_closed_sets():
    assert STATES == ("pending", "running", "stopping", "ended")
    assert set(EXITS) == {
        "ok",
        "failed",
        "revoked",
        "interrupted",
        "cancelled",
        "stopped",
        "killed",
        "lost",
    }
    assert set(CAUSES) == {"stopped", "killed", "crashed", "init_failed", "parent_died"}
    assert frozenset({"stopped", "killed"}) == LET_GO


@pytest.mark.parametrize(
    ("asked", "failed", "cause", "exit"),
    [
        (None, False, None, "ok"),
        (None, True, None, "failed"),
        ("interrupted", False, None, "interrupted"),
        ("interrupted", True, None, "interrupted"),  # the error is detail
        ("cancelled", False, None, "cancelled"),
        ("stopped", True, None, "stopped"),
        ("killed", False, None, "killed"),
        (None, False, "stopped", "stopped"),
        (None, False, "killed", "killed"),
        ("interrupted", False, "killed", "killed"),
        ("killed", False, "stopped", "killed"),
        (None, False, "crashed", "lost"),
        ("killed", False, "crashed", "lost"),  # lost overrides everything
        (None, True, "init_failed", "lost"),
        ("stopped", False, "parent_died", "lost"),
    ],
)
def test_exit_rule(asked, failed, cause, exit):
    assert exit_of(asked, failed=failed, cause=cause) == exit


@pytest.mark.parametrize(
    ("hint", "code", "started", "escalated", "outside", "cause"),
    [
        (None, 0, True, False, False, "stopped"),
        (None, 1, True, False, False, "crashed"),
        (None, -9, True, False, False, "crashed"),
        (None, None, False, False, False, "init_failed"),
        ("stopped", 0, True, False, False, "stopped"),
        ("stopped", -2, True, False, False, "stopped"),
        ("stopped", 143, True, True, False, "killed"),
        ("stopped", -9, True, False, True, "crashed"),
        ("killed", -9, True, False, False, "killed"),
        ("init_failed", 1, False, False, False, "init_failed"),
        ("parent_died", -9, True, False, False, "parent_died"),
    ],
)
def test_cause_rule(hint, code, started, escalated, outside, cause):
    got = cause_of(hint, code, started=started, escalated=escalated, outside_kill=outside)
    assert got == cause


def test_let_go():
    assert let_go("stopped") and let_go("killed")
    assert not let_go("crashed") and not let_go(None)


def test_status_alive_and_id():
    handle = {"kind": "tasks", "level": "task", "id": "tasks:a:t0"}
    assert StatusRecord(handle=handle, level="task", state="running").alive
    ended = StatusRecord(handle=handle, level="task", state="ended", exit="ok")
    assert not ended.alive
    assert ended.id == "tasks:a:t0"
