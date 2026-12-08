"""Functional tests for Kh57Ref — sparse int-keyed map with range sampling.

Verifies:
- Roundtrip put/get/delete through the ref.
- Iteration in original int-key order.
- .sample() returns n items, deterministic with a seed, respects range.
- Stability under append outside the queried range.
- .range() yields items in ascending int-key order.
- Lazy/eager facet switching.
"""

from __future__ import annotations

import pytest

import nu
from nu import Literal, Shape, arun, run
from nustd.kv import IntRef, Kh57Ref
from nustd.kv.interactions.kh57 import Kh57Sample
from nustd.kv.refs.base import Facet


class Ledger(Shape):
    height = IntRef.slot()
    entries = Kh57Ref.slot(int)  # int-keyed, int-valued kh57 map


# ============================================================================
# ROUNDTRIP
# ============================================================================


def test_put_get(ctx) -> None:
    run(Ledger.entries.set_item(42, 100), ctx)
    assert run(Ledger.entries.get_item(42), ctx)[0] == 100


def test_delete(ctx) -> None:
    run(Ledger.entries.set_item(7, 700), ctx)
    assert run(Ledger.entries.get_item(7), ctx)[0] == 700
    run(Ledger.entries.del_item(7), ctx)
    got = run(Ledger.entries.get_item(7, Literal(-1)), ctx)[0]
    assert got == -1


def test_len_contains(ctx) -> None:
    for k in (1, 42, 999, 8000):
        run(Ledger.entries.set_item(k, k * 10), ctx)
    assert run(Ledger.entries.len(), ctx)[0] == 4
    assert run(Ledger.entries.contains(42), ctx)[0] is True
    assert run(Ledger.entries.contains(3), ctx)[0] is False


# ============================================================================
# ITERATION IN ORIGINAL KEY ORDER
# ============================================================================


def test_iteration_original_order(ctx) -> None:
    # Insert in scrambled order; iteration should yield ascending int keys.
    for k in (999, 42, 7, 8000, 100):
        run(Ledger.entries.set_item(k, str(k)), ctx)
    keys = list(run(Ledger.entries.keys(), ctx)[0])
    assert keys == [7, 42, 100, 999, 8000]


# ============================================================================
# SAMPLING
# ============================================================================


def _load_range(ctx, keys) -> None:
    for k in keys:
        run(Ledger.entries.set_item(k, k * 2), ctx)


def test_sample_returns_n(ctx) -> None:
    _load_range(ctx, range(10_000))
    result = run(Ledger.entries.sample(100), ctx)[0]
    assert len(result) == 100
    assert all(0 <= k < 10_000 for k, _ in result)
    assert all(v == k * 2 for k, v in result)


def test_sample_respects_range(ctx) -> None:
    _load_range(ctx, range(10_000))
    result = run(Ledger.entries.sample(50, begin=2_000, end=3_000), ctx)[0]
    assert len(result) == 50
    assert all(2_000 <= k < 3_000 for k, _ in result)


def test_sample_deterministic_with_seeded_rng(ctx) -> None:
    _load_range(ctx, range(5_000))
    from nustd.kv.interactions.kh57 import Kh57Sample

    q1 = Kh57Sample(Ledger.entries, 100, 0, 5_000, seed=42)
    q2 = Kh57Sample(Ledger.entries, 100, 0, 5_000, seed=42)
    s1 = run(q1, ctx)[0]
    s2 = run(q2, ctx)[0]
    assert s1 == s2


def test_a_seeded_sample_holds_no_state_across_runs(ctx) -> None:
    # The random source is made per evaluation, never kept on the term, so
    # one term run twice draws the same sample.
    _load_range(ctx, range(5_000))
    from nustd.kv.interactions.kh57 import Kh57Sample

    q = Kh57Sample(Ledger.entries, 100, 0, 5_000, seed=42)
    fields_before = nu.tree.fields(q)
    assert run(q, ctx)[0] == run(q, ctx)[0]
    assert nu.tree.fields(q) == fields_before


def test_sample_stability_under_out_of_range_append(ctx) -> None:
    _load_range(ctx, range(1, 10_001))
    from nustd.kv.interactions.kh57 import Kh57Sample

    q1 = Kh57Sample(Ledger.entries, 50, 1_000, 2_000, seed=0)
    s1 = run(q1, ctx)[0]
    # Append keys outside the queried range [1000, 2000).
    for k in range(10_001, 20_001):
        run(Ledger.entries.set_item(k, k * 2), ctx)
    q2 = Kh57Sample(Ledger.entries, 50, 1_000, 2_000, seed=0)
    s2 = run(q2, ctx)[0]
    assert set(s1) == set(s2)


# ============================================================================
# RANGE
# ============================================================================


def test_range_yields_in_key_order(ctx) -> None:
    _load_range(ctx, [500, 100, 300, 200, 400])
    got = list(run(Ledger.entries.range(150, 450), ctx)[0])
    assert [k for k, _ in got] == [200, 300, 400]
    assert [v for _, v in got] == [400, 600, 800]


def test_range_empty(ctx) -> None:
    run(Ledger.entries.init({}), ctx)
    got = list(run(Ledger.entries.range(0, 10), ctx)[0])
    assert got == []


def test_range_on_a_never_written_container_raises(ctx) -> None:
    with pytest.raises(KeyError):
        list(run(Ledger.entries.range(0, 10), ctx)[0])


# ============================================================================
# NULL ARGS
# ============================================================================


NULL_ARGS = {
    "sample_n": (lambda null: Ledger.entries.sample(null), "sample", "n"),
    "sample_begin": (lambda null: Ledger.entries.sample(5, null), "sample", "begin"),
    "sample_end": (lambda null: Ledger.entries.sample(5, 0, null), "sample", "end"),
    "range_begin": (lambda null: Ledger.entries.range(null, 10), "range", "begin"),
    "range_end": (lambda null: Ledger.entries.range(0, null), "range", "end"),
}


@pytest.mark.parametrize("name", NULL_ARGS)
def test_a_null_arg_is_refused_before_the_view(ctx, name) -> None:
    build, op, arg = NULL_ARGS[name]
    _load_range(ctx, [1, 2, 3])
    with pytest.raises(ValueError, match=rf"{op}\({arg}=\) read NULL"):
        run(build(Ledger.height), ctx)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["sample_begin", "range_end"])
async def test_a_null_arg_is_refused_before_the_view_async(ctx, name) -> None:
    build, op, arg = NULL_ARGS[name]
    _load_range(ctx, [1, 2, 3])
    with pytest.raises(ValueError, match=rf"{op}\({arg}=\) read NULL"):
        await arun(build(Ledger.height), ctx)


def test_none_bounds_stay_open(ctx) -> None:
    _load_range(ctx, [1, 2, 3])
    assert len(run(Ledger.entries.sample(10, None, None), ctx)[0]) == 3


def test_left_out_bounds_are_no_children() -> None:
    assert len(Kh57Sample(Ledger.entries, 10)._children) == 2
    assert len(Kh57Sample(Ledger.entries, 10, end=5, seed=1)._children) == 4


def test_left_out_begin_with_end_given(ctx) -> None:
    _load_range(ctx, [1, 2, 3])
    got = run(Kh57Sample(Ledger.entries, 10, end=3, seed=0), ctx)[0]
    assert sorted(k for k, _ in got) == [1, 2]


def test_a_bound_opened_at_run_time(ctx) -> None:
    _load_range(ctx, [1, 2, 3])
    run(Ledger.height.set(0), ctx)
    begin = nu.If(nu.Int(Ledger.height) > 0, Ledger.height, None)
    assert len(run(Ledger.entries.sample(10, begin), ctx)[0]) == 3
    run(Ledger.height.set(3), ctx)
    assert [k for k, _ in run(Ledger.entries.sample(10, begin), ctx)[0]] == [3]


# ============================================================================
# FACET
# ============================================================================


def test_facet_switch_returns_clone(ctx) -> None:
    ref = Ledger.entries
    eager = ref.eager
    lazy = ref.lazy
    assert eager._facet is Facet.EAGER
    assert lazy._facet is Facet.LAZY
    # switching preserves the shape / address
    assert eager._segment == ref._segment
