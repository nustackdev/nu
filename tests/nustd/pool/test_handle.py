"""Handles: two dict types, JSON-safe and picklable; the type says which, never the keys."""

from __future__ import annotations

import json
import pickle

import cloudpickle
import pytest

from nustd.pool import CarrierHandle, Handle, RunHandle, as_handle, carrier_of, new_ids


def test_ids_are_unique_per_instance_and_never_repeat():
    a, b = new_ids(), new_ids()
    assert a.owner != b.owner
    assert [a.next() for _ in range(5)] == [0, 1, 2, 3, 4]


def test_a_carrier_handle():
    ids = new_ids()
    c = ids.carrier("mp", pid=12, num=3)
    assert type(c) is CarrierHandle and isinstance(c, dict)
    assert c["kind"] == "mp" and c["carrier"].startswith(f"mp:{ids.owner}:c")
    assert c["owner"] == ids.owner and isinstance(c["owner_pid"], int) and c["host"]
    assert c["pid"] == 12 and c["num"] == 3
    assert json.loads(json.dumps(c)) == c
    assert c.kind == "mp" and c.id == c["carrier"]
    assert not {"level", "job", "owns_worker", "id", "run"} & set(c)


def test_a_run_handle_carries_every_key_of_its_carrier():
    ids = new_ids()
    c = ids.carrier("cluster", name="actor-1")
    r = ids.run(c)
    assert type(r) is RunHandle
    assert r["run"].startswith(f"cluster:{ids.owner}:r")
    assert set(r) - set(c) == {"run"}
    assert all(r[k] == v for k, v in c.items())
    assert r.id == r["run"]
    assert ids.run(c)["run"] != r["run"]


@pytest.mark.parametrize(
    "dumps, loads", [(pickle.dumps, pickle.loads), (cloudpickle.dumps, cloudpickle.loads)]
)
def test_a_handle_keeps_its_type_across_pickle(dumps, loads):
    ids = new_ids()
    c = ids.carrier("mp", pid=1)
    for h in (c, ids.run(c)):
        back = loads(dumps(h))
        assert type(back) is type(h) and back == h
        assert type(h.copy()) is type(h) and h.copy() == h and h.copy() is not h


def test_carrier_of_reads_keys_never_ids():
    c = CarrierHandle(kind="mp", carrier="anything at all", pid=7)
    r = RunHandle(c, run="no carrier in here")
    assert carrier_of(r) == c and type(carrier_of(r)) is CarrierHandle
    assert carrier_of(c) == c and carrier_of(c) is not c
    with pytest.raises(TypeError):
        carrier_of({"kind": "mp", "carrier": "c"})


def test_as_handle_types_plain_data_once():
    c = {"kind": "threads", "carrier": "threads:a:c0"}
    r = {**c, "run": "threads:a:r1"}
    assert type(as_handle(c)) is CarrierHandle and as_handle(c) == c
    assert type(as_handle(r)) is RunHandle and as_handle(r) == r
    assert type(as_handle(json.loads(json.dumps(as_handle(r))))) is RunHandle
    typed = as_handle(r)
    assert as_handle(typed) is typed
    for bad in ({"kind": "mp"}, 3, {"run": "x"}, {"kind": "tasks", "run": "tasks:a:r0"}):
        with pytest.raises(TypeError):
            as_handle(bad)
    assert issubclass(RunHandle, Handle) and issubclass(CarrierHandle, Handle)
