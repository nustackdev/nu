"""Handles: two shapes, plain JSON-safe dicts; the carrier of a run is read from its keys."""

from __future__ import annotations

import json

import pytest

from nustd.pool import carrier_of, id_of, is_carrier, is_handle, is_run, kind_of, new_ids


def test_ids_are_unique_per_instance_and_never_repeat():
    a, b = new_ids(), new_ids()
    assert a.owner != b.owner
    assert [a.next() for _ in range(5)] == [0, 1, 2, 3, 4]


def test_a_carrier_handle():
    ids = new_ids()
    c = ids.carrier("mp", pid=12, num=3)
    assert c["kind"] == "mp" and c["carrier"].startswith(f"mp:{ids.owner}:c")
    assert c["owner"] == ids.owner and isinstance(c["owner_pid"], int) and c["host"]
    assert c["pid"] == 12 and c["num"] == 3
    assert json.loads(json.dumps(c)) == c
    assert is_carrier(c) and not is_run(c)
    assert not {"level", "job", "owns_worker", "id", "run"} & set(c)


def test_a_run_handle_carries_every_key_of_its_carrier():
    ids = new_ids()
    c = ids.carrier("cluster", name="actor-1")
    r = ids.run(c)
    assert r["run"].startswith(f"cluster:{ids.owner}:r")
    assert set(r) - set(c) == {"run"}
    assert all(r[k] == v for k, v in c.items())
    assert is_run(r) and not is_carrier(r)
    assert ids.run(c)["run"] != r["run"]


def test_carrier_of_reads_keys_never_ids():
    c = {"kind": "mp", "carrier": "anything at all", "pid": 7}
    r = {**c, "run": "no carrier in here"}
    assert carrier_of(r) == c
    assert carrier_of(c) == c and carrier_of(c) is not c
    with pytest.raises(TypeError):
        carrier_of({"kind": "tasks", "run": "tasks:a:r0"})
    with pytest.raises(TypeError):
        carrier_of({"id": "x"})


def test_kind_and_id():
    c = {"kind": "threads", "carrier": "threads:a:c0"}
    r = {**c, "run": "threads:a:r1"}
    assert kind_of(r) == "threads"
    assert id_of(r) == "threads:a:r1" and id_of(c) == "threads:a:c0"
    assert is_handle(c) and is_handle(r)
    assert not is_handle({"kind": "mp"}) and not is_handle(3) and not is_handle({"run": "x"})
    with pytest.raises(TypeError):
        kind_of({"id": "x"})
