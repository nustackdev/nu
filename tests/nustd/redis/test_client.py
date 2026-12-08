"""``RedisRef`` terms against a real private server, under ``nu.run`` and ``nu.arun``.

Each test brings up its own server with ``local(...)`` (the keyspace is not
persisted, so a server lives exactly as long as one tree) and runs a body that
writes, then reads. ``then(first, read)`` sequences one change before a read.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
from pathlib import Path

import msgpack
import pytest
import redis as redispy
from virtuals_binary_codec import EncodeError

import nu
from nu.lang.null import is_null
from nustd.redis.client import RedisClient, RedisGet, RedisRef, connect, local
from nustd.redis.client.codec import encode_key
from nustd.redis.server import RedisServer
from nustd.redis.server.resources import socket_path_at


Cache = RedisRef("cache")


class Runner:
    """Runs a term under ``nu.run`` or ``nu.arun``, by ``mode``, and gives its value."""

    def __init__(self, mode: str) -> None:
        self.mode = mode

    def __call__(self, term):
        if self.mode == "sync":
            return nu.run(term)[0]
        return asyncio.run(nu.arun(term))[0]


@pytest.fixture(params=["sync", "async"])
def go(request):
    return Runner(request.param)


@pytest.fixture
def data_dir():
    d = tempfile.mkdtemp(prefix="nu-redis-test-")
    try:
        yield d
    finally:
        sock = socket_path_at(d)
        if Path(sock).exists():
            Path(sock).unlink()
        shutil.rmtree(d, ignore_errors=True)


def then(first, read):
    """``first`` runs, then ``read``, whose value the term yields."""
    return nu.let(lambda done: read, done=first)


def steps(*changes, read):
    """Each change in order, then ``read``."""
    term = read
    for change in reversed(changes):
        term = then(change, term)
    return term


def on(data_dir, body):
    return local(Cache, data_dir, body=body)


# --- set and get --------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["text", 42, -1.5, None, True, b"\x00\xff", {"a": [1, {"b": b"x"}]}, [1, "a"]],
)
def test_set_then_get(go, data_dir, value):
    assert go(on(data_dir, then(Cache.set("k", value), Cache.get("k")))) == value


def test_set_yields_true(go, data_dir):
    assert go(on(data_dir, Cache.set("k", 1))) is True


def test_a_tuple_value_comes_back_a_list(go, data_dir):
    assert go(on(data_dir, then(Cache.set("k", (1, 2)), Cache.get("k")))) == [1, 2]


def test_primitive_and_tuple_keys(go, data_dir):
    body = steps(
        Cache.set("a", 1),
        Cache.set(7, 2),
        Cache.set(("user", 42), 3),
        read=nu.List.of(Cache.get("a"), Cache.get(("a",)), Cache.get(7), Cache.get(("user", 42))),
    )
    assert go(on(data_dir, body)) == [1, 1, 2, 3]


def test_a_list_key_is_the_tuple_key(go, data_dir):
    body = then(
        Cache.set(["user", 42], "x"), nu.List.of(Cache.get(("user", 42)), Cache.get(["user", 42]))
    )
    assert go(on(data_dir, body)) == ["x", "x"]


def test_get_a_missing_key(go, data_dir):
    body = nu.List.of(
        Cache.get("nope"), Cache.get("nope", default=7), Cache.get("nope", default=None)
    )
    assert go(on(data_dir, body)) == [None, 7, None]


def test_get_default_does_not_hide_a_stored_value(go, data_dir):
    assert go(on(data_dir, then(Cache.set("k", 0), Cache.get("k", default=9)))) == 0


# --- exists, delete -----------------------------------------------------------


def test_exists(go, data_dir):
    body = then(Cache.set("k", 1), nu.List.of(Cache.exists("k"), Cache.exists("nope")))
    assert go(on(data_dir, body)) == [True, False]


def test_delete_yields_the_count_and_removes(go, data_dir):
    body = steps(
        Cache.set("a", 1),
        Cache.set(("b", 1), 2),
        read=then(Cache.delete("a", ("b", 1), "nope"), nu.List.of(Cache.exists("a"), Cache.keys())),
    )
    assert go(on(data_dir, body)) == [False, []]
    body = then(Cache.set("a", 1), Cache.delete("a", "nope"))
    assert go(on(data_dir, body)) == 1


def test_delete_nothing(go, data_dir):
    assert go(on(data_dir, Cache.delete())) == 0


# --- expiry -------------------------------------------------------------------


def test_ttl_of_a_key_without_expiry_and_a_missing_key(go, data_dir):
    body = then(Cache.set("k", 1), nu.List.of(Cache.ttl("k"), Cache.ttl("nope")))
    assert go(on(data_dir, body)) == [-1, -2]


def test_set_with_ex(go, data_dir):
    ttl = go(on(data_dir, then(Cache.set("k", 1, ex=100), Cache.ttl("k"))))
    assert 98 <= ttl <= 100


def test_expire(go, data_dir):
    body = then(Cache.set("k", 1), then(Cache.expire("k", 50), Cache.ttl("k")))
    assert 48 <= go(on(data_dir, body)) <= 50
    assert go(on(data_dir, Cache.expire("nope", 50))) is False


def test_an_expired_key_is_gone(go, data_dir):
    # A host function as the step between, so the wait happens inside the tree.
    wait = nu.host(lambda: time.sleep(1.2) or True, name="Wait")
    body = steps(Cache.set("k", 1, ex=1), wait(), read=Cache.get("k", default="gone"))
    assert go(on(data_dir, body)) == "gone"


# --- nx -----------------------------------------------------------------------


def test_nx_writes_only_a_missing_key(go, data_dir):
    body = then(
        Cache.set("k", "first"),
        nu.List.of(Cache.set("k", "second", nx=True), Cache.set("other", "x", nx=True)),
    )
    assert go(on(data_dir, body)) == [False, True]
    body = then(Cache.set("k", "first"), then(Cache.set("k", "second", nx=True), Cache.get("k")))
    assert go(on(data_dir, body)) == "first"


def test_nx_false_overwrites(go, data_dir):
    body = then(Cache.set("k", "first"), then(Cache.set("k", "second", nx=False), Cache.get("k")))
    assert go(on(data_dir, body)) == "second"


# --- keys ---------------------------------------------------------------------


def _fill(*keys):
    return [Cache.set(k, 0) for k in keys]


def test_keys_lists_everything_in_key_order(go, data_dir):
    body = steps(*_fill(("user", 10), "b", ("user", 2), "a", 5, ("user",)), read=Cache.keys())
    assert go(on(data_dir, body)) == [5, "a", "b", "user", ("user", 2), ("user", 10)]


def test_keys_under_a_prefix(go, data_dir):
    body = steps(
        *_fill(("user", 1), ("user", 2, "x"), "user", "username", ("org", 1)),
        read=nu.List.of(
            Cache.keys("user"), Cache.keys(("user", 2)), Cache.keys(["org"]), Cache.keys("us")
        ),
    )
    assert go(on(data_dir, body)) == [
        ["user", ("user", 1), ("user", 2, "x")],
        [("user", 2, "x")],
        [("org", 1)],
        [],
    ]


def test_keys_prefix_escapes_glob_specials(go, data_dir):
    body = steps(
        *_fill(("a*", 1), ("ab", 1), ("a?", 1), ("[a]", 1), ("\\", 1)),
        read=nu.List.of(Cache.keys("a*"), Cache.keys("a?"), Cache.keys("[a]"), Cache.keys("\\")),
    )
    assert go(on(data_dir, body)) == [[("a*", 1)], [("a?", 1)], [("[a]", 1)], [("\\", 1)]]


def test_keys_of_an_empty_store(go, data_dir):
    assert go(on(data_dir, Cache.keys())) == []


# --- terms everywhere ---------------------------------------------------------


def test_terms_as_keys_values_and_options(go, data_dir):
    key = nu.List.of("user", nu.Int(40) + 2)
    value = nu.Dict.of(name=nu.Str("A") + "da")
    body = then(
        Cache.set(key, value, ex=nu.Int(50) + 10, nx=nu.Bool(True)),
        nu.List.of(Cache.get(("user", 42)), Cache.ttl(key), Cache.keys(nu.Str("us") + "er")),
    )
    got = go(on(data_dir, body))
    assert got[0] == {"name": "Ada"}
    assert 58 <= got[1] <= 60
    assert got[2] == [("user", 42)]


def test_a_computed_client_name(go, data_dir):
    ref = RedisRef(nu.Str("ca") + "che")
    assert go(local(ref, data_dir, body=then(ref.set("k", 1), Cache.get("k")))) == 1


def test_two_clients_under_two_names(go, data_dir):
    other = RedisRef("other")
    url = f"unix://{socket_path_at(data_dir)}"
    body = connect(other, url, body=then(Cache.set("k", "via cache"), other.get("k")))
    assert go(on(data_dir, body)) == "via cache"


# --- bad keys -----------------------------------------------------------------


@pytest.mark.parametrize("key", [("a", 1.5), ("a", None), (("a",),)])
def test_a_bad_key_component_raises_when_the_term_runs(go, data_dir, key):
    term = Cache.get(key)  # builds fine
    with pytest.raises(EncodeError):
        go(on(data_dir, term))


@pytest.mark.parametrize("key", [None, 1.5, True])
def test_a_bad_key_shape_raises_when_the_term_runs(go, data_dir, key):
    with pytest.raises(TypeError, match="redis key"):
        go(on(data_dir, Cache.set(key, 1)))


# --- publish ------------------------------------------------------------------


def test_publish_without_subscribers(go, data_dir):
    assert go(on(data_dir, Cache.publish("events", {"a": 1}))) == 0


def test_publish_reaches_a_subscriber(go, data_dir):
    srv = RedisServer(data_dir=data_dir)
    srv.setup(None)
    try:
        sub = redispy.Redis.from_url(srv.url).pubsub()
        sub.subscribe("events")
        assert sub.get_message(timeout=1.0)["type"] == "subscribe"
        count = go(connect(Cache, srv.url, body=Cache.publish("events", {"id": 7})))
        assert count == 1
        msg = sub.get_message(timeout=1.0)
        assert msg["channel"] == b"events"
        assert msgpack.unpackb(msg["data"], raw=False) == {"id": 7}
        sub.close()
    finally:
        srv.cleanup()


def test_the_wire_format(data_dir):
    """Keys are the codec's bytes and values msgpack, as another client sees them."""
    srv = RedisServer(data_dir=data_dir)
    srv.setup(None)
    try:
        nu.run(connect(Cache, srv.url, body=Cache.set(("user", 42), {"a": 1})))
        raw = redispy.Redis.from_url(srv.url).get(encode_key(("user", 42)))
        assert msgpack.unpackb(raw, raw=False) == {"a": 1}
    finally:
        srv.cleanup()


# --- unbound ------------------------------------------------------------------


def test_an_unbound_ref_reads_null(go):
    assert is_null(go(Cache))
    assert go(Cache.exists()) is False


def test_a_bound_ref_reads_the_client(go, data_dir):
    got = go(on(data_dir, nu.List.of(Cache.exists(), Cache)))
    assert got[0] is True
    assert isinstance(got[1], RedisClient)


@pytest.mark.parametrize(
    "term",
    [Cache.get("k"), Cache.keys(), Cache.set("k", 1), Cache.delete("k"), Cache.publish("c", 1)],
    ids=["get", "keys", "set", "delete", "publish"],
)
def test_a_term_on_an_unbound_ref_raises_naming_it(go, term):
    with pytest.raises(RuntimeError, match="no redis client 'cache' is bound"):
        go(term)


def test_the_client_slot_is_a_term():
    with pytest.raises(TypeError, match="client slot is a term"):
        RedisGet("cache", "k")


@pytest.mark.parametrize("name", ["", 3, None])
def test_a_bad_name_is_refused(name):
    with pytest.raises(TypeError, match="RedisRef or its name"):
        RedisRef(name)


# --- lifecycle ----------------------------------------------------------------


def test_the_client_closes_with_its_bracket(go, data_dir):
    seen = []
    keep = nu.host(lambda c: seen.append(c) or True, name="Keep")
    go(on(data_dir, keep(Cache)))
    (client,) = seen
    with pytest.raises(RuntimeError, match="not open"):
        client.sync  # noqa: B018 - the property raises
