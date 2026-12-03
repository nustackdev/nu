"""Handles: plain JSON-safe dicts, kinds, worker of a task."""

from __future__ import annotations

import json

import pytest

from nustd.executor import is_handle, is_task, kind_of, new_ids, worker_of


def test_new_ids_are_unique_per_instance_and_never_repeat():
    a, b = new_ids(), new_ids()
    assert a.owner != b.owner
    assert [a.next() for _ in range(5)] == [0, 1, 2, 3, 4]
    base = a.base("threads", "task")
    assert base["kind"] == "threads" and base["level"] == "task"
    assert base["owner"] == a.owner and isinstance(base["owner_pid"], int)
    assert json.loads(json.dumps(base)) == base


def test_kind_and_level():
    worker = {"kind": "mp", "level": "worker", "id": "mp:ab:w3", "wid": 3}
    task = {**worker, "level": "task", "id": "mp:ab:w3.j7", "job": 7, "owns_worker": False}
    assert kind_of(task) == "mp"
    assert is_task(task) and not is_task(worker)
    assert is_handle(worker) and not is_handle({"kind": "mp"}) and not is_handle(3)
    with pytest.raises(TypeError):
        kind_of({"id": "x"})


def test_worker_of_a_task_handle():
    worker = {"kind": "mp", "level": "worker", "id": "mp:ab:w3", "wid": 3}
    task = {**worker, "level": "task", "id": "mp:ab:w3.j7", "job": 7, "owns_worker": True}
    assert worker_of(task) == worker
    assert worker_of(worker) == worker
    cluster = {
        "kind": "cluster",
        "level": "task",
        "id": "cluster:ab:actor-1:j2",
        "job": 2,
        "owns_worker": False,
    }
    assert worker_of(cluster)["id"] == "cluster:ab:actor-1"


def test_worker_of_a_task_with_no_worker():
    with pytest.raises(TypeError):
        worker_of({"kind": "tasks", "level": "task", "id": "tasks:ab:t0", "task": 0})
