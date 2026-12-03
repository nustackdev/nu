"""``RunBook``: run records, both queues, per-carrier views, carrier ends, waits."""

from __future__ import annotations

import asyncio
import threading

import pytest

from nustd.pool import RunBook, UnknownHandle, new_ids


@pytest.fixture
def ids():
    return new_ids()


def test_a_run_goes_pending_running_ended(ids):
    book = RunBook()
    c = ids.carrier("mp")
    r = ids.run(c)
    record = book.add(r, queue="pool", data=(7, True))
    assert record.state == "pending" and record.queue == "pool" and record.data == (7, True)
    assert book.start(r)
    assert book.status(r).state == "running" and book.find(r).queue is None
    status = book.end(r)
    assert status.state == "ended" and status.exit == "ok"
    assert book.end(r) is None  # idempotent
    assert book.status(r).exit == "ok"  # readable after


def test_an_unknown_run_is_unknown(ids):
    with pytest.raises(UnknownHandle):
        RunBook().status(ids.run(ids.carrier("mp")))


def test_a_queue_must_be_one_of_the_two(ids):
    with pytest.raises(ValueError, match="queue"):
        RunBook().add(ids.run(ids.carrier("mp")), queue="elsewhere")


def test_the_strongest_verb_asked_is_the_exit(ids):
    book = RunBook()
    r = ids.run(ids.carrier("tasks"))
    book.add(r, state="running")
    book.ask(r, "interrupted")
    assert book.find(r).signal.is_set()
    book.ask(r, "stopped")
    assert book.status(r).state == "stopping"
    book.ask(r, "cancelled")
    assert book.end(r, error=RuntimeError("x")).exit == "stopped"


def test_revoke_only_while_pending(ids):
    book = RunBook()
    c = ids.carrier("threads")
    a, b = ids.run(c), ids.run(c)
    book.add(a, queue="carrier")
    book.add(b, state="running")
    assert book.revoke(a) is True
    status = book.status(a)
    assert status.exit == "revoked" and status.started_at is None
    assert book.revoke(a) is False
    assert book.revoke(b) is False


def test_both_queues_are_fifo_and_per_carrier(ids):
    book = RunBook()
    c1, c2 = ids.carrier("mp"), ids.carrier("mp")
    p1, p2 = ids.run(ids.carrier("mp")), ids.run(ids.carrier("mp"))
    running = ids.run(c1)
    q1, q2, q3 = ids.run(c1), ids.run(c1), ids.run(c2)
    book.add(p1, queue="pool")
    book.add(running, state="running")
    book.add(q1, queue="carrier")
    book.add(p2, queue="pool")
    book.add(q2, queue="carrier")
    book.add(q3, queue="carrier")
    assert [r.id for r in book.queued(queue="pool")] == [p1["run"], p2["run"]]
    assert [r.id for r in book.queued(c1)] == [q1["run"], q2["run"]]
    assert [r.id for r in book.queued(c2, queue="carrier")] == [q3["run"]]
    assert book.current(c1).id == running["run"]
    assert book.current(c2) is None
    assert [r.id for r in book.on(c1)] == [running["run"], q1["run"], q2["run"]]
    run, queued = book.carrier_view(c1)
    assert run == running and queued == (q1, q2)


def test_revoke_queued_by_carrier_or_queue(ids):
    book = RunBook()
    c = ids.carrier("mp")
    pooled, held, live = ids.run(ids.carrier("mp")), ids.run(c), ids.run(c)
    book.add(pooled, queue="pool")
    book.add(held, queue="carrier")
    book.add(live, state="running")
    assert [s.handle["run"] for s in book.revoke_queued(c)] == [held["run"]]
    assert [s.handle["run"] for s in book.revoke_queued(queue="pool")] == [pooled["run"]]
    assert book.status(held).exit == "revoked" and book.status(pooled).exit == "revoked"
    assert book.status(live).state == "running"


@pytest.mark.parametrize(
    ("cause", "exit"), [("stopped", "stopped"), ("killed", "killed"), ("crashed", "lost")]
)
def test_a_carrier_end_ends_its_run_by_the_cause_and_revokes_its_queue(ids, cause, exit):
    book = RunBook()
    c, other = ids.carrier("mp"), ids.carrier("mp")
    running, queued, elsewhere = ids.run(c), ids.run(c), ids.run(other)
    book.add(running, state="running")
    book.add(queued, queue="carrier")
    book.add(elsewhere, state="running")
    statuses = book.end_carrier(c, cause=cause)
    assert {s.handle["run"]: s.exit for s in statuses} == {
        running["run"]: exit,
        queued["run"]: "revoked",
    }
    assert book.status(elsewhere).state == "running"


def test_wait_wakes_a_thread_and_a_loop(ids):
    book = RunBook()
    r = ids.run(ids.carrier("threads"))
    book.add(r, state="running")
    threading.Timer(0.05, book.end, args=(r,)).start()
    assert book.wait(r, 5).exit == "ok"

    async def main() -> str:
        r2 = ids.run(ids.carrier("tasks"))
        book.add(r2, state="running")
        asyncio.get_running_loop().call_later(0.05, book.end, r2)
        return (await book.await_(r2, 5)).exit

    assert asyncio.run(main()) == "ok"


def test_ended_records_are_bounded(ids):
    book = RunBook(kept=2)
    runs = [ids.run(ids.carrier("tasks")) for _ in range(3)]
    for r in runs:
        book.add(r, state="running")
        book.end(r)
    with pytest.raises(UnknownHandle):
        book.status(runs[0])
    assert book.status(runs[2]).exit == "ok"
