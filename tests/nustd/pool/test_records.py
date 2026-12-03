"""The records and their words: states, exits, causes, ``let_go``, the exit rule."""

from __future__ import annotations

import pytest

from nustd.pool import (
    CAUSES,
    EXITS,
    LET_GO,
    STATES,
    CarrierStatus,
    RunStatus,
    exit_of,
    let_go,
)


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


def test_let_go():
    assert let_go("stopped") and let_go("killed")
    assert not let_go("crashed") and not let_go(None)


def test_the_protocol_works_out_no_causes():
    import nustd.pool as protocol

    assert not hasattr(protocol, "cause_of")


def test_run_status_alive_and_id():
    handle = {"kind": "tasks", "carrier": "tasks:a:c0", "run": "tasks:a:r1"}
    assert RunStatus(handle=handle, state="running").alive
    ended = RunStatus(handle=handle, state="ended", exit="ok")
    assert not ended.alive
    assert ended.id == "tasks:a:r1"
    assert not hasattr(ended, "cause") and not hasattr(ended, "level")


def test_carrier_status_alive_id_run_and_queue():
    handle = {"kind": "mp", "carrier": "mp:a:c0"}
    run = {**handle, "run": "mp:a:r1"}
    queued = {**handle, "run": "mp:a:r2"}
    status = CarrierStatus(handle=handle, state="running", run=run, queued=(queued,))
    assert status.alive and status.id == "mp:a:c0"
    assert status.run == run and status.queued == (queued,)
    ended = CarrierStatus(handle=handle, state="ended", cause="killed")
    assert not ended.alive and ended.cause == "killed"
    assert not hasattr(ended, "exit") and not hasattr(ended, "level")
