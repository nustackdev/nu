"""Functional tests for ``nustd.itertools`` - drive the atoms through the engine.

Every member is asserted against the real ``itertools`` result. Iterator
results are materialized with a ``Collect`` over the returned stream atom
(each function returns the raw ``StreamQuery`` -- no ``Iterator`` wrapping,
so cardinality lines up and ``Collect`` accepts the stream directly).
Higher-order members build their predicate / function from a lambda over
mem refs - ``lambda x: x < 4``, ``lambda acc, x: acc + x``, ``lambda p: p[0]``.

Both paths are covered: ``run`` (sync) for every member, ``arun`` (async) for a
representative spread including the higher-order and combinatoric atoms.
"""

from __future__ import annotations

import asyncio
import itertools as pit
import operator
from contextlib import contextmanager

import pytest

import nu
import nustd
from nu.core import Collect
from nu.lang import NULL, Context
from nu.lang.helpers import afirst, arun, compile, first, run
from nustd.itertools import (
    accumulate,
    batched,
    chain,
    chain_from_iterable,
    combinations,
    combinations_with_replacement,
    compress,
    count,
    cycle,
    dropwhile,
    filterfalse,
    groupby,
    islice,
    pairwise,
    permutations,
    product,
    repeat,
    starmap,
    takewhile,
    tee,
    zip_longest,
)


def mat(stream: object) -> list:
    """Materialize a stream atom to a list via the sync engine path."""
    value, _ = run(Collect(stream))
    return value


async def amat(stream: object) -> list:
    """Materialize a stream atom to a list via the async engine path."""
    value, _ = await arun(Collect(stream))
    return value


# --- infinite sources -------------------------------------------------------


def test_count() -> None:
    assert mat(islice(count(), 5)) == list(pit.islice(pit.count(), 5))


def test_count_start_step() -> None:
    assert mat(islice(count(10, 3), 4)) == list(pit.islice(pit.count(10, 3), 4))


def test_cycle() -> None:
    assert mat(islice(cycle([1, 2, 3]), 7)) == list(pit.islice(pit.cycle([1, 2, 3]), 7))


def test_repeat_times() -> None:
    assert mat(repeat(9, 4)) == list(pit.repeat(9, 4))


def test_repeat_infinite_bounded() -> None:
    assert mat(islice(repeat("x"), 3)) == list(pit.islice(pit.repeat("x"), 3))


# --- pure combinators -------------------------------------------------------


def test_chain() -> None:
    assert mat(chain([1, 2], [3, 4], [5])) == list(pit.chain([1, 2], [3, 4], [5]))


def test_chain_empty() -> None:
    assert mat(chain()) == list(pit.chain())


def test_chain_from_iterable() -> None:
    src = [[1, 2], [3], [4, 5]]
    assert mat(chain_from_iterable(src)) == list(pit.chain.from_iterable(src))


def test_islice_stop() -> None:
    assert mat(islice(range(10), 4)) == list(pit.islice(range(10), 4))


def test_islice_start_stop() -> None:
    assert mat(islice(range(10), 2, 6)) == list(pit.islice(range(10), 2, 6))


def test_islice_start_stop_step() -> None:
    assert mat(islice(range(20), 1, 15, 3)) == list(pit.islice(range(20), 1, 15, 3))


def test_compress() -> None:
    data, sel = ["a", "b", "c", "d"], [1, 0, 1, 1]
    assert mat(compress(data, sel)) == list(pit.compress(data, sel))


def test_pairwise() -> None:
    assert mat(pairwise([1, 2, 3, 4])) == list(pit.pairwise([1, 2, 3, 4]))


def test_pairwise_short() -> None:
    assert mat(pairwise([1])) == list(pit.pairwise([1]))


def test_batched() -> None:
    expected = [(0, 1, 2), (3, 4, 5), (6,)]
    assert mat(batched(range(7), 3)) == expected


def test_zip_longest_default_fill() -> None:
    assert mat(zip_longest([1, 2, 3], ["a"])) == list(pit.zip_longest([1, 2, 3], ["a"]))


def test_zip_longest_fillvalue() -> None:
    got = mat(zip_longest([1, 2, 3], ["a"], fillvalue=0))
    assert got == list(pit.zip_longest([1, 2, 3], ["a"], fillvalue=0))


def test_product() -> None:
    assert mat(product([1, 2], ["a", "b"])) == list(pit.product([1, 2], ["a", "b"]))


def test_product_repeat() -> None:
    assert mat(product([0, 1], repeat=3)) == list(pit.product([0, 1], repeat=3))


def test_permutations_full() -> None:
    assert mat(permutations([1, 2, 3])) == list(pit.permutations([1, 2, 3]))


def test_permutations_r() -> None:
    assert mat(permutations([1, 2, 3, 4], 2)) == list(pit.permutations([1, 2, 3, 4], 2))


def test_combinations() -> None:
    assert mat(combinations([1, 2, 3, 4], 2)) == list(pit.combinations([1, 2, 3, 4], 2))


def test_combinations_with_replacement() -> None:
    got = mat(combinations_with_replacement([1, 2, 3], 2))
    assert got == list(pit.combinations_with_replacement([1, 2, 3], 2))


# --- higher-order -----------------------------------------------------------


def test_takewhile() -> None:
    src = [1, 2, 3, 8, 1, 2]
    got = mat(takewhile(lambda x: x < 4, src))
    assert got == list(pit.takewhile(lambda x: x < 4, src))


def test_takewhile_first_false() -> None:
    got = mat(takewhile(lambda x: x < 4, [9, 1, 2]))
    assert got == list(pit.takewhile(lambda x: x < 4, [9, 1, 2]))


def test_dropwhile() -> None:
    src = [1, 2, 3, 8, 1, 2]
    got = mat(dropwhile(lambda x: x < 4, src))
    assert got == list(pit.dropwhile(lambda x: x < 4, src))


def test_dropwhile_all_dropped() -> None:
    got = mat(dropwhile(lambda x: x < 100, [1, 2, 3]))
    assert got == list(pit.dropwhile(lambda x: x < 100, [1, 2, 3]))


def test_filterfalse() -> None:
    src = [1, 2, 3, 4, 5, 6]
    got = mat(filterfalse(lambda x: x % 2, src))
    assert got == list(pit.filterfalse(lambda x: x % 2, src))


def test_accumulate_default_sum() -> None:
    assert mat(accumulate([1, 2, 3, 4, 5])) == list(pit.accumulate([1, 2, 3, 4, 5]))


def test_accumulate_with_func_sum() -> None:
    src = [1, 2, 3, 4]
    got = mat(accumulate(src, lambda acc, x: acc + x))
    assert got == list(pit.accumulate(src, operator.add))


def test_accumulate_with_func_product() -> None:
    src = [1, 2, 3, 4]
    got = mat(accumulate(src, lambda acc, x: acc * x))
    assert got == list(pit.accumulate(src, operator.mul))


def test_accumulate_single() -> None:
    assert mat(accumulate([42])) == list(pit.accumulate([42]))


def test_starmap() -> None:
    src = [(1, 2), (3, 4), (5, 6)]
    got = mat(starmap(lambda p: p[0] + p[1], src))
    assert got == list(pit.starmap(operator.add, src))


def test_starmap_mul() -> None:
    src = [(2, 3), (4, 5)]
    got = mat(starmap(lambda p: p[0] * p[1], src))
    assert got == list(pit.starmap(operator.mul, src))


def test_groupby_identity() -> None:
    src = [1, 1, 2, 3, 3, 3, 1]
    got = mat(groupby(src))
    assert got == [(k, tuple(g)) for k, g in pit.groupby(src)]


def test_groupby_key() -> None:
    src = [1, 3, 5, 2, 4, 7]
    got = mat(groupby(src, lambda x: x % 2))
    assert got == [(k, tuple(g)) for k, g in pit.groupby(src, lambda x: x % 2)]


# --- tee (ScalarQuery returning a tuple of iterators) -----------------------


def test_tee_default() -> None:
    value, _ = run(tee([1, 2, 3]))
    assert [list(it) for it in value] == [list(it) for it in pit.tee([1, 2, 3])]


def test_tee_n() -> None:
    value, _ = run(tee([1, 2, 3, 4], 3))
    assert [list(it) for it in value] == [list(it) for it in pit.tee([1, 2, 3, 4], 3)]


# --- async path -------------------------------------------------------------


def test_async_chain() -> None:
    got = asyncio.run(amat(chain([1, 2], [3, 4])))
    assert got == list(pit.chain([1, 2], [3, 4]))


def _amat_sync(stream: object) -> list:
    return asyncio.run(amat(stream))


BOTH = pytest.mark.parametrize("drain", [mat, _amat_sync], ids=["sync", "async"])


def _scope(log: list) -> type[nu.Bracket]:
    """A bracket over a stream that logs when it opens and closes."""

    class Scope(nu.Bracket):
        @contextmanager
        def _open(self, ctx: Context) -> object:
            log.append("open")
            try:
                yield ctx
            finally:
                log.append("close")

    return Scope


@BOTH
@pytest.mark.parametrize(
    ("bounds", "pulled"),
    [((3,), 3), ((0,), 0), ((2, 4), 4), ((1, 8, 3), 8), ((None, 2), 2)],
)
def test_islice_pulls_nothing_past_its_last_item(drain: object, bounds: tuple, pulled: int) -> None:
    seen: list = []
    see = nu.host(lambda x: seen.append(x) or x, name="See")
    source = nu.Map(count(), lambda x: see(x))
    assert drain(islice(source, *bounds)) == list(pit.islice(range(100), *bounds))
    # The last item may come before the end that was given.
    assert len(seen) <= pulled


@BOTH
@pytest.mark.parametrize("bounds", [(-1,), (0, -1), (0, 4, 0), ("x",)])
def test_islice_refuses_bad_bounds(drain: object, bounds: tuple) -> None:
    with pytest.raises(ValueError, match="islice"):
        drain(islice([1, 2], *bounds))


@BOTH
def test_islice_without_an_end_goes_to_the_end(drain: object) -> None:
    assert drain(islice(range(5), None)) == [0, 1, 2, 3, 4]
    assert drain(islice(range(5), 1, None)) == [1, 2, 3, 4]
    assert drain(islice(range(5), 0, None, 2)) == [0, 2, 4]


async def test_islice_closes_its_source_when_it_is_done_async() -> None:
    log: list = []
    source = _scope(log)(nu.Iter([1, 2, 3]))
    # Read before the loop runs again: closed by the slice, not by a finalizer.
    assert await amat(islice(source, 2)) == [1, 2]
    assert log == ["open", "close"]


@BOTH
def test_chain_from_iterable_takes_list_items(drain: object) -> None:
    assert drain(chain_from_iterable([[1, 2], [], [3]])) == [1, 2, 3]


@BOTH
def test_chain_from_iterable_takes_stream_items(drain: object) -> None:
    src = [[1, 2], [], [3]]
    assert drain(chain_from_iterable(nu.Map(nu.Iter(src), lambda xs: nu.Iter(xs)))) == [1, 2, 3]
    assert drain(chain_from_iterable(nu.Map(nu.Iter([[], []]), lambda xs: nu.Iter(xs)))) == []


@BOTH
def test_chain_from_iterable_raises_on_a_null_item(drain: object) -> None:
    with pytest.raises(TypeError, match="iteration over <NULL>"):
        drain(chain_from_iterable(nu.Iter(nu.Literal([[1], NULL]))))


def test_chain_from_iterable_closes_the_inner_stream_on_an_early_stop() -> None:
    log: list = []
    scope = _scope(log)
    tree = chain_from_iterable(nu.Map(nu.Iter([[1, 2], [3]]), lambda xs: scope(nu.Iter(xs))))
    assert first(compile(tree))[0] == 1
    assert log == ["open", "close"]


async def test_chain_from_iterable_closes_the_inner_stream_on_an_early_stop_async() -> None:
    log: list = []
    scope = _scope(log)
    tree = chain_from_iterable(nu.Map(nu.Iter([[1, 2], [3]]), lambda xs: scope(nu.Iter(xs))))
    # Read before the loop runs again: closed by the walk, not by a finalizer.
    assert (await afirst(compile(tree)))[0] == 1
    assert log == ["open", "close"]


@BOTH
def test_chain_from_iterable_passes_an_inner_error_and_closes(drain: object) -> None:
    log: list = []
    scope = _scope(log)
    inner = nu.Map(
        nu.Iter([[1, 0], [2]]),
        lambda xs: scope(nu.Map(nu.Iter(xs), lambda x: 1 // nu.Int(x))),
    )
    with pytest.raises(ZeroDivisionError):
        drain(chain_from_iterable(inner))
    assert log == ["open", "close"]


def test_async_count_islice() -> None:
    got = asyncio.run(amat(islice(count(5, 2), 4)))
    assert got == list(pit.islice(pit.count(5, 2), 4))


def test_async_cycle() -> None:
    got = asyncio.run(amat(islice(cycle([1, 2]), 5)))
    assert got == list(pit.islice(pit.cycle([1, 2]), 5))


def test_async_product() -> None:
    got = asyncio.run(amat(product([1, 2], ["a", "b"])))
    assert got == list(pit.product([1, 2], ["a", "b"]))


def test_async_combinations() -> None:
    got = asyncio.run(amat(combinations([1, 2, 3, 4], 2)))
    assert got == list(pit.combinations([1, 2, 3, 4], 2))


def test_async_zip_longest() -> None:
    got = asyncio.run(amat(zip_longest([1, 2, 3], ["a"], fillvalue=-1)))
    assert got == list(pit.zip_longest([1, 2, 3], ["a"], fillvalue=-1))


def test_async_takewhile() -> None:
    src = [1, 2, 3, 9, 1]
    got = asyncio.run(amat(takewhile(lambda x: x < 4, src)))
    assert got == list(pit.takewhile(lambda x: x < 4, src))


def test_async_accumulate_func() -> None:
    src = [1, 2, 3, 4]
    got = asyncio.run(amat(accumulate(src, lambda acc, x: acc + x)))
    assert got == list(pit.accumulate(src, operator.add))


def test_async_starmap() -> None:
    src = [(1, 2), (3, 4)]
    got = asyncio.run(amat(starmap(lambda p: p[0] + p[1], src)))
    assert got == list(pit.starmap(operator.add, src))


def test_async_groupby() -> None:
    src = [1, 1, 2, 2, 3]
    got = asyncio.run(amat(groupby(src)))
    assert got == [(k, tuple(g)) for k, g in pit.groupby(src)]


def test_async_tee() -> None:
    value, _ = asyncio.run(arun(tee([1, 2, 3], 2)))
    assert [list(it) for it in value] == [list(it) for it in pit.tee([1, 2, 3], 2)]


# --- the frame stays the run's own ----------------------------------------------


class Out(nu.Shape):
    log = nu.mem.ListRef.slot(object)


_SCOPED = [
    (lambda: takewhile(lambda x: x < 3, [1, 2, 3, 1]), [1, 2]),
    (lambda: dropwhile(lambda x: x < 3, [1, 2, 3, 1]), [3, 1]),
    (lambda: filterfalse(lambda x: x < 3, [1, 2, 3, 4]), [3, 4]),
    (lambda: accumulate([1, 2, 3], lambda acc, x: acc * x), [1, 2, 6]),
    (lambda: starmap(lambda p: p[0] + p[1], [(1, 2), (3, 4)]), [3, 7]),
    (lambda: groupby([1, 1, 2], lambda x: x * 10), [(10, (1, 1)), (20, (2,))]),
]
_SCOPED_IDS = ["takewhile", "dropwhile", "filterfalse", "accumulate", "starmap", "groupby"]


def _outer() -> tuple[dict, Context]:
    data: dict = {"log": []}
    return data, Context().bind(dict, data, Out)


@pytest.mark.parametrize(("build", "expected"), _SCOPED, ids=_SCOPED_IDS)
def test_the_run_frame_never_reaches_the_caller(build: object, expected: list) -> None:
    data, ctx = _outer()
    value, out = run(Collect(build()), ctx)  # type: ignore[operator]
    assert value == expected
    assert out is ctx
    assert data == {"log": []}


@pytest.mark.parametrize(("build", "expected"), _SCOPED, ids=_SCOPED_IDS)
async def test_the_run_frame_never_reaches_the_caller_async(build: object, expected: list) -> None:
    _, ctx = _outer()
    value, out = await arun(Collect(build()), ctx)  # type: ignore[operator]
    assert value == expected
    assert out is ctx


class Limit(nu.Shape):
    below = nu.mem.IntRef.slot()


def test_a_body_reads_the_outer_frame_too() -> None:
    ctx = Context().bind(dict, {"below": 3}, Limit)
    value, _ = run(Collect(takewhile(lambda x: x < Limit.below, [1, 2, 5, 1])), ctx)
    assert value == [1, 2]


def test_accumulate_lambda_may_take_only_the_running_value() -> None:
    assert mat(accumulate([1, 2, 3], lambda acc: acc + 100)) == [1, 101, 201]


def test_accumulate_lambda_of_three_raises() -> None:
    with pytest.raises(TypeError, match="so its lambda takes at most 2"):
        accumulate([1], lambda a, b, c: a)


def test_a_plain_tree_body_reads_nothing() -> None:
    assert mat(filterfalse(nu.Bool(False), [1, 2])) == [1, 2]


# --- stream detection and chaining ------------------------------------------


class _Pop(nu.Service):
    """A mutating stream endpoint, so ``pop()`` builds a stream action."""

    pop = nustd.service.StreamActionRef.method()


class _Stack:
    def __init__(self) -> None:
        self.items = [1, 2, 3]

    def pop(self):
        while self.items:
            yield self.items.pop()


@pytest.mark.parametrize(
    "build",
    [
        lambda: nu.List.of(1, 2, 3).iter(),
        lambda: nu.Snapshot(nu.List.of(1, 2, 3).iter()),
        lambda: _Pop.pop(),
        lambda: chain([1], [2, 3]),
    ],
    ids=["iterator_form", "snapshot_over_stream", "stream_action", "itertools_result"],
)
def test_a_stream_argument_is_reused_not_reopened(build: object) -> None:
    from nustd.itertools.functions import _stream

    term = build()
    assert _stream(term) is term


def test_a_snapshot_over_a_stream_feeds_an_itertools_member() -> None:
    assert mat(pairwise(nu.Snapshot(nu.List.of(1, 2, 3).iter()))) == [(1, 2), (2, 3)]


def test_a_stream_action_feeds_an_itertools_member() -> None:
    stack = _Stack()
    app = nu.With(nustd.service.bind(_Pop, target=stack), body=pairwise(_Pop.pop()).to_list())
    assert run(app)[0] == [(3, 2), (2, 1)]
    assert stack.items == []


def test_an_itertools_result_keeps_chaining() -> None:
    doubled = islice(count(), 4).map(lambda x: nu.Int(x) * 2)
    assert run(doubled.to_list())[0] == [0, 2, 4, 6]
    assert run(chain([1, 2], [3]).sum())[0] == 6
