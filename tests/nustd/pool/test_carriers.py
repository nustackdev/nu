"""``CarrierBook``: live and ended carriers, one end per carrier, its runs ended with it."""

from __future__ import annotations

from nustd.pool import CarrierBook, CarrierRecord, Ids, RunBook


def _books(kept: int = 1024) -> tuple[Ids, RunBook, CarrierBook]:
    runs = RunBook()
    return Ids(), runs, CarrierBook(runs, kept=kept)


def test_a_carrier_is_live_then_ended_and_still_readable():
    ids, runs, carriers = _books()
    c = carriers.add(CarrierRecord(ids.carrier("t"), held=True))
    assert carriers.get(c.id) is c and carriers.held() == [c]
    assert carriers.end(c, "stopped") == []
    assert carriers.get(c.id) is None and carriers.find(c.id) is c
    status = c.status(runs)
    assert (status.state, status.cause) == ("ended", "stopped")
    assert carriers.end(c, "killed") is None  # once
    assert c.cause == "stopped"


def test_its_end_ends_its_runs_by_the_cause_or_by_runs_by():
    ids, runs, carriers = _books()
    c = carriers.add(CarrierRecord(ids.carrier("t"), held=True))
    current = runs.add(ids.run(c.handle), state="running").handle
    queued = runs.add(ids.run(c.handle), queue="carrier").handle
    runs.ask(current, "stopped")
    assert c.status(runs).run == current and c.status(runs).queued == (queued,)
    carriers.end(c, "killed", runs_by="stopped")
    assert c.cause == "killed"
    assert runs.status(current).exit == "stopped"
    assert runs.status(queued).exit == "revoked"


def test_ended_carriers_are_bounded():
    ids, _, carriers = _books(kept=2)
    records = [carriers.add(CarrierRecord(ids.carrier("t"), held=False)) for _ in range(3)]
    for record in records:
        carriers.end(record, "stopped")
    assert carriers.find(records[0].id) is None
    assert [carriers.find(r.id) for r in records[1:]] == records[1:]
