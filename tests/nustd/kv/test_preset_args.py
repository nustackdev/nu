"""Navigator presets take nu args: a term for any value, an option left out drops its kwarg.

Verifies:
- A term given for a value reaches the fabric's constructor evaluated.
- An option left out is no kwarg, so the fabric's own default applies.
- ``secondary_refresh_interval=None`` (never catch up) is passed, distinct from left out.
- The sqlite stack runs end to end with its path and options given as terms.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

import nu
import nustd
from nustd.kv import Snapshot, Transaction
from nustd.kv.fabrics import HostedObserver, LMDBStorage, RocksDBStorage, SQLiteStorage


if TYPE_CHECKING:
    from pathlib import Path


def _kwargs(bracket: nu.Nu, cls: type) -> dict:
    """The kwargs the ``Provide`` of ``cls`` in ``bracket`` builds it with, evaluated."""
    found: list[dict] = []

    def walk(term: nu.Nu) -> None:
        if isinstance(term, nu.Provide) and nu.run(term._children[1])[0] is cls:
            found.append(nu.run(term._children[3])[0])
        for child in term._children:
            if isinstance(child, nu.Nu):
                walk(child)

    walk(bracket)
    (kwargs,) = found
    return kwargs


ROCKS = [nustd.kv.rocksdb_navigator, nustd.kv.rocksdb_navigator_redis]
SQLITE = [nustd.kv.sqlite_navigator, nustd.kv.sqlite_navigator_redis]


@pytest.mark.parametrize("preset", ROCKS)
def test_rocksdb_options_left_out_are_no_kwargs(preset) -> None:
    got = _kwargs(preset("db"), RocksDBStorage)
    assert not {"secondary_path", "secondary_refresh_interval", "options"} & set(got)


@pytest.mark.parametrize("preset", ROCKS)
def test_rocksdb_never_catching_up_is_passed(preset) -> None:
    got = _kwargs(preset("db", secondary_refresh_interval=None), RocksDBStorage)
    assert "secondary_refresh_interval" in got
    assert got["secondary_refresh_interval"] is None


@pytest.mark.parametrize("preset", ROCKS)
def test_rocksdb_values_may_be_terms(preset) -> None:
    got = _kwargs(
        preset(
            nu.Str("dir/") + "db",
            read_only=nu.Bool(True),
            secondary_path=nu.Str("sec"),
            secondary_refresh_interval=nu.Float(0.5),
            options=nu.Dict.of(max_open_files=8),
        ),
        RocksDBStorage,
    )
    assert got["path"] == "dir/db"
    assert got["read_only"] is True
    assert got["secondary_path"] == "sec"
    assert got["secondary_refresh_interval"] == 0.5
    assert got["options"] == {"max_open_files": 8}


@pytest.mark.parametrize("preset", SQLITE)
def test_sqlite_options_left_out_are_no_kwargs(preset) -> None:
    got = _kwargs(preset("kv.sqlite"), SQLiteStorage)
    assert not {"mmap_size", "cache_size", "pragmas"} & set(got)


def test_lmdb_values_may_be_terms() -> None:
    got = _kwargs(
        nustd.kv.lmdb_navigator(nu.Str("env"), map_size=nu.Int(1 << 20), sync=nu.Bool(False)),
        LMDBStorage,
    )
    assert (got["path"], got["map_size"], got["sync"]) == ("env", 1 << 20, False)


def test_served_observer_tag_left_out_is_no_kwarg() -> None:
    assert _kwargs(nustd.kv.served_observer("127.0.0.1:0"), HostedObserver) == {}
    tagged = nustd.kv.served_observer("127.0.0.1:0", target_tag="shard")
    assert _kwargs(tagged, HostedObserver) == {"target_tag": "shard"}


class Store(nu.Shape):
    count = nustd.kv.IntRef.slot()


def test_sqlite_runs_with_terms_for_path_and_options(tmp_path: Path) -> None:
    path = nu.Str(str(tmp_path)) + "/kv.sqlite"
    stack = nustd.kv.sqlite_navigator(
        path, busy_timeout=nu.Float(5.0), cache_size=nu.Int(-2000), pragmas=nu.Dict.of()
    )
    nu.run(nu.With(stack, body=Transaction(Store.count.set(7))))
    got, _ = nu.run(nu.With(nustd.kv.sqlite_navigator(path), body=Snapshot(Store.count)))
    assert got == 7
