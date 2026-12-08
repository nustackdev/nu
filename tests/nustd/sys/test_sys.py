"""nustd.sys: entry points listed live, targets loaded, the load marked as a write."""

from __future__ import annotations

import asyncio
import sys
from importlib.metadata import EntryPoint

import pytest

import nu
import nustd
import nustd.sys as nsys
from nu.lang.attributes import Sort


GROUP = "nustd.test.sys"


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """A fake distribution on ``sys.path`` registering two targets under :data:`GROUP`."""
    dist = tmp_path / "nustd_sys_demo-0.1.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: nustd-sys-demo\nVersion: 0.1\n")
    (dist / "entry_points.txt").write_text(
        f"[{GROUP}]\nalpha = nustd_sys_demo_target:VALUE\nbeta = nustd_sys_demo_target:make\n"
    )
    (tmp_path / "nustd_sys_demo_target.py").write_text(
        "VALUE = 'alpha value'\n\ndef make():\n    return 'made'\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    yield tmp_path
    sys.modules.pop("nustd_sys_demo_target", None)


def _listed(group: str = GROUP) -> tuple[EntryPoint, ...]:
    return nu.run(nsys.entry_points(group))[0]


def test_lists_a_group_with_name_and_target(installed):
    eps = _listed()
    assert [(ep.name, ep.value) for ep in eps] == [
        ("alpha", "nustd_sys_demo_target:VALUE"),
        ("beta", "nustd_sys_demo_target:make"),
    ]
    assert all(ep.group == GROUP for ep in eps)
    assert eps[0].dist is not None
    assert eps[0].dist.version == "0.1"


def test_a_name_lists_only_those_named_it(installed):
    assert [ep.name for ep in nu.run(nsys.entry_points(GROUP, "beta"))[0]] == ["beta"]
    assert nu.run(nsys.entry_points(GROUP, nu.Str("gone")))[0] == ()


def test_lists_on_the_async_path(installed):
    eps = asyncio.run(nu.arun(nsys.EntryPoints(GROUP, nu.Str("al") + "pha")))[0]
    assert [ep.name for ep in eps] == ["alpha"]


def test_an_unknown_group_lists_nothing():
    assert _listed("nustd.test.sys.none") == ()


def test_a_package_installed_later_shows_on_the_next_read(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    group = "nustd.test.sys.late"
    assert _listed(group) == ()
    dist = tmp_path / "nustd_sys_late-0.1.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: nustd-sys-late\nVersion: 0.1\n")
    (dist / "entry_points.txt").write_text(f"[{group}]\nlate = json:dumps\n")
    assert [ep.name for ep in _listed(group)] == ["late"]


def test_loads_a_target(installed):
    alpha, beta = _listed()
    assert nu.run(nsys.load_entry_point(alpha))[0] == "alpha value"
    make = nu.run(nsys.load_entry_point(beta))[0]
    assert make() == "made"
    assert "nustd_sys_demo_target" in sys.modules


def test_loads_a_target_async(installed):
    alpha, _ = _listed()
    assert asyncio.run(nu.arun(nsys.load_entry_point(alpha)))[0] == "alpha value"


def test_lists_then_loads_in_one_tree(installed):
    first = nu.GetItem(nsys.EntryPoints(GROUP), 0)
    assert nu.run(nsys.LoadEntryPoint(nsys.PROCESS, first))[0] == "alpha value"


def test_a_missing_target_raises(tmp_path):
    ep = EntryPoint(name="gone", value="nustd_sys_no_such_module:x", group=GROUP)
    with pytest.raises(ModuleNotFoundError):
        nu.run(nsys.load_entry_point(ep))


def test_load_takes_only_an_entry_point():
    with pytest.raises(TypeError, match="EntryPoint"):
        nu.run(nsys.load_entry_point("json:dumps"))


def test_listing_is_a_pure_query():
    term = nsys.EntryPoints(GROUP)
    assert nu.tree.is_pure(term)
    assert nu.tree.writes(term) == frozenset()
    assert type(term)._attributes["sort"].value is Sort.SCALAR_QUERY


def test_loading_writes_the_process():
    ep = EntryPoint(name="dumps", value="json:dumps", group=GROUP)
    term = nsys.LoadEntryPoint(nsys.PROCESS, ep)
    assert not nu.tree.is_pure(term)
    assert nu.tree.writes(term) == frozenset({nsys.PROCESS})
    assert nu.tree.fabrics(term) == frozenset({nsys.ProcessRef})
    assert type(term)._attributes["sort"].value is Sort.SCALAR_ACTION
    # The op wraps the same action; the write shows through the Form.
    assert nu.tree.writes(nsys.load_entry_point(ep)) == frozenset({nsys.PROCESS})


def test_reachable_from_nustd():
    assert nustd.sys is nsys
    assert "sys" in nustd.__all__
