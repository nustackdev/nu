"""The law gate over ``nustd.redis`` trees. No server: compile-time only."""

from __future__ import annotations

import pytest

import nu
from nustd.redis.client import (
    RedisDelete,
    RedisExists,
    RedisExpire,
    RedisGet,
    RedisKeys,
    RedisPublish,
    RedisRef,
    RedisSet,
    RedisTtl,
    connect,
    local,
)
from nustd.redis.server import Ping, ServerRef, Url, server, url_for


Cache = RedisRef("cache")


class Scratch(nu.Shape):
    """Where these trees put what they read."""

    u = nu.mem.ObjectRef.slot()
    p = nu.mem.ObjectRef.slot()


TREES = {
    "url": nu.With(server("/nonexistent/vk"), body=Scratch.u.set(Url())),
    "ping": nu.With(server("/nonexistent/vk"), body=Scratch.p.set(Ping())),
    "fluent": nu.With(
        server("/nonexistent/vk"),
        body=nu.Sequential(
            Scratch.u.set(ServerRef().url()),
            Scratch.p.set(ServerRef().ping()),
        ),
    ),
    "explicit_ref": nu.With(server("/nonexistent/vk"), body=Url(ServerRef())),
    "client_reads": local(
        Cache,
        "/nonexistent/vk",
        body=nu.List.of(Cache.get("k"), Cache.exists("k"), Cache.ttl("k"), Cache.keys(("u",))),
    ),
    "client_writes": connect(
        Cache,
        "redis://localhost:1/0",
        body=nu.Sequential(
            Cache.set("k", 1, ex=5, nx=True),
            Cache.expire("k", 3),
            Cache.delete("k", "j"),
            Cache.publish("c", {"a": 1}),
        ),
    ),
    "write_then_read": local(
        Cache,
        "/nonexistent/vk",
        body=nu.let(lambda done: Cache.get("k"), done=Cache.set("k", 1)),
    ),
}


@pytest.mark.parametrize("name", sorted(TREES))
def test_validate_passes(name):
    nu.validate(nu.compile(TREES[name]))


@pytest.mark.parametrize("sort", [Url, Ping])
def test_reads_are_scalar_queries(sort):
    assert isinstance(sort(), nu.ScalarQuery)


@pytest.mark.parametrize(
    "atom",
    [Cache.get("k"), Cache.exists("k"), Cache.ttl("k"), Cache.keys()],
    ids=["get", "exists", "ttl", "keys"],
)
def test_client_reads_are_scalar_queries(atom):
    assert isinstance(atom, nu.ScalarQuery)


@pytest.mark.parametrize(
    "atom",
    [Cache.set("k", 1), Cache.delete("k"), Cache.expire("k", 1), Cache.publish("c", 1)],
    ids=["set", "delete", "expire", "publish"],
)
def test_client_changes_mutate_the_client_slot(atom):
    assert isinstance(atom, nu.ScalarAction)
    assert type(atom)._mutates.value == frozenset({0})


def test_the_client_terms_put_the_ref_in_slot_zero():
    built = {
        RedisGet: Cache.get("k"),
        RedisExists: Cache.exists("k"),
        RedisTtl: Cache.ttl("k"),
        RedisKeys: Cache.keys(),
        RedisSet: Cache.set("k", 1),
        RedisDelete: Cache.delete("k"),
        RedisExpire: Cache.expire("k", 1),
        RedisPublish: Cache.publish("c", 1),
    }
    for cls, atom in built.items():
        assert type(atom) is cls
        assert nu.tree.children(atom)[0] is Cache


def test_options_left_out_are_cut():
    assert len(nu.tree.children(Cache.get("k"))) == 2
    assert len(nu.tree.children(Cache.get("k", default=None))) == 3
    assert len(nu.tree.children(Cache.keys())) == 1
    assert len(nu.tree.children(Cache.set("k", 1))) == 3
    assert len(nu.tree.children(Cache.set("k", 1, nx=True))) == 4
    assert len(nu.tree.children(Cache.set("k", 1, ex=5, nx=True))) == 5


def test_exists_without_a_key_asks_for_the_binding():
    assert not isinstance(Cache.exists(), RedisExists)
    assert nu.run(Cache.exists())[0] is False


def test_the_fluent_form_puts_the_receiver_in_the_server_slot():
    ref = ServerRef()
    assert nu.tree.children(ref.url())[0] is ref
    assert nu.tree.children(ref.ping())[0] is ref
    assert type(ref.url()) is Url
    assert type(ref.ping()) is Ping


def test_the_atoms_carry_no_caller_value_in_a_field():
    for atom in (Url(), Ping()):
        assert not nu.tree.fields(atom)


def test_building_the_preset_starts_nothing():
    """A preset is a spec; the server exists only while the bracket is open."""
    bracket = server("/nonexistent/vk")
    assert isinstance(bracket, nu.Provide)
    assert nu.run(url_for("/nonexistent/vk"))[0].startswith("unix:///tmp/nu-redis-")


def test_importing_the_fabric_does_not_import_its_backends():
    """Workers import it to build a URL or a term; the backends load only on use."""
    import subprocess
    import sys

    code = (
        "import sys, nu, nustd; nu.run(nustd.redis.server.url_for('/x')); "
        "nustd.redis.client.RedisRef('c').set(('a', 1), 2); "
        "print(any(m in sys.modules for m in ('valkeylite', 'redis', 'msgpack', 'virtuals_binary_codec')))"
    )
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip() == "False"
