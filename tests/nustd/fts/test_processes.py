"""Two spawned processes write one index file at once, each through its own backend."""

from __future__ import annotations

import multiprocessing

from _support.fts_workers import writer

from nustd.fts import SQLiteBackend


COUNT = 40


def test_two_processes_write_one_file(tmp_path):
    path = tmp_path / "index.db"
    setup = SQLiteBackend(path)
    setup.open()  # created once up front, as a host would
    setup.close()
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(2)
    out = ctx.Queue()
    children = [
        ctx.Process(target=writer, args=(str(path), me, COUNT, barrier, out)) for me in (0, 1)
    ]
    for child in children:
        child.start()
    assert sorted(out.get(timeout=60) for _ in children) == [0, 1]
    for child in children:
        child.join(timeout=30)
        assert child.exitcode == 0

    backend = SQLiteBackend(path)
    backend.open()
    try:
        for me in (0, 1):
            page = backend.query(f"writer{me} doc", limit=COUNT + 10)
            mine = sorted(hit.id for hit in page.hits if hit.id != b"shared")
            assert mine == sorted(f"w{me}-{i}".encode() for i in range(COUNT))
        (shared,) = backend.query("contested").hits
        assert shared.id == b"shared"
        assert shared.data in (b"0", b"1")
    finally:
        backend.close()
