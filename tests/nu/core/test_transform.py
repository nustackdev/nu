"""Tests for the transform atoms.

Map and Filter hand each item to a lambda child (a dynamic binding) and
evaluate the tree it builds per item. Flatten / Unique are
single-source lenses. Sorted is a scalar query: iterable in, list out.
Coverage runs real programs through ``run``.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager

import pytest

import nu
from nu.core import Collect, Filter, Iter, Lt, Map, Mul
from nu.core.transform import Flatten, Sorted, Unique
from nu.engine.validation.law import ValidationError
from nu.forms.collections import List
from nu.lang import NULL, Attr, Cardinality, Literal
from nu.lang.helpers import afirst, arun, compile, first, run, validate


# --- Sorted: iterable in, list out ----------------------------------------


def test_sorted_orders_a_list_value_into_a_new_list():
    value, _ = run(Sorted(Literal((3, 1, 2))))
    assert value == [1, 2, 3]


def test_sorted_orders_a_ref():
    class Port(nu.Shape):
        tags = nu.ListRef.slot(str)

    ctx = nu.Context().bind(dict, {"tags": ["b", "c", "a"]}, Port)
    assert run(Sorted(Port.tags), ctx)[0] == ["a", "b", "c"]


def test_sorted_orders_a_collected_stream_sync_and_async():
    term = Sorted(Collect(Map(Iter(Literal([3, 1, 2])), lambda item: Mul(item, Literal(10)))))
    assert run(term)[0] == [10, 20, 30]
    assert asyncio.run(arun(term))[0] == [10, 20, 30]


def test_sorted_refuses_a_bare_stream():
    with pytest.raises(ValidationError, match="scalar_stream_refused"):
        run(Sorted(Iter(Literal([3, 1, 2]))))


def test_sorted_propagates_empty():
    with pytest.raises(TypeError):
        run(Sorted(Literal(NULL)))[0]
    with pytest.raises(TypeError):
        asyncio.run(arun(Sorted(Literal(NULL))))[0]


def test_sorted_is_a_scalar_and_validates():
    program = compile(Sorted(Literal([3, 1, 2])))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.SCALAR
    assert validate(program) is program


def test_sorted_function_gives_a_list_form():
    xs = nu.sorted([3, 1, 2])
    assert isinstance(xs, List)
    assert run(xs.len())[0] == 3
    assert run(xs.index(3))[0] == 2


# --- single-source lenses (Flatten / Unique) -----------------------------


def test_flatten_concatenates_one_level():
    value, _ = run(Collect(Flatten(Iter(Literal([[1, 2], [3], [4, 5]])))))
    assert value == [1, 2, 3, 4, 5]


def _drain_sync(stream):
    return run(Collect(stream))[0]


def _drain_async(stream):
    return asyncio.run(arun(Collect(stream)))[0]


BOTH = pytest.mark.parametrize("drain", [_drain_sync, _drain_async], ids=["sync", "async"])


def _scope(log):
    """A bracket over a stream that logs when it opens and closes."""

    class Scope(nu.Bracket):
        @contextmanager
        def _open(self, ctx):
            log.append("open")
            try:
                yield ctx
            finally:
                log.append("close")

    return Scope


@BOTH
def test_flatten_takes_list_items(drain):
    assert drain(Flatten(Iter(Literal([[1, 2], [], [3]])))) == [1, 2, 3]


@BOTH
def test_flatten_takes_stream_items(drain):
    xs, ys = nu.List.of(1, 2).iter(), nu.List.of(10, 20).iter()
    pairs = xs.map(lambda a: ys.map(lambda b: nu.Int(a) + nu.Int(b))).flatten()
    assert drain(pairs) == [11, 21, 12, 22]


@BOTH
def test_flatten_skips_empty_inner_streams(drain):
    assert drain(Flatten(Map(Iter(Literal([[], [1], [], [2, 3], []])), lambda xs: Iter(xs)))) == [
        1,
        2,
        3,
    ]
    assert drain(Flatten(Map(Iter(Literal([[], []])), lambda xs: Iter(xs)))) == []


@BOTH
def test_flatten_of_streams_goes_one_level(drain):
    assert drain(Flatten(Map(Iter(Literal([[[1], [2]], [[3]]])), lambda xs: Iter(xs)))) == [
        [1],
        [2],
        [3],
    ]


@BOTH
def test_flatten_raises_on_a_null_item(drain):
    with pytest.raises(TypeError, match="iteration over <NULL>"):
        drain(Flatten(Iter(Literal([[1], NULL]))))


def test_flatten_closes_the_inner_stream_on_an_early_stop():
    log = []
    scope = _scope(log)
    tree = Flatten(Map(Iter(Literal([[1, 2], [3]])), lambda xs: scope(Iter(xs))))
    assert first(compile(tree))[0] == 1
    assert log == ["open", "close"]


async def test_flatten_closes_the_inner_stream_on_an_early_stop_async():
    log = []
    scope = _scope(log)
    tree = Flatten(Map(Iter(Literal([[1, 2], [3]])), lambda xs: scope(Iter(xs))))
    # Read before the loop runs again: closed by the walk, not by a finalizer.
    assert (await afirst(compile(tree)))[0] == 1
    assert log == ["open", "close"]


@BOTH
def test_flatten_passes_an_inner_error_and_closes_the_inner_stream(drain):
    log = []
    scope = _scope(log)
    tree = Flatten(
        Map(
            Iter(Literal([[1, 0], [2]])),
            lambda xs: scope(Map(Iter(xs), lambda x: 1 // nu.Int(x))),
        )
    )
    with pytest.raises(ZeroDivisionError):
        drain(tree)
    assert log == ["open", "close"]


def test_unique_drops_repeats_first_seen_order():
    value, _ = run(Collect(Unique(Iter(Literal([1, 2, 1, 3, 2])))))
    assert value == [1, 2, 3]


def test_a_single_source_lens_is_a_stream_and_validates():
    program = compile(Unique(Literal([3, 1, 2])))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.STREAM
    assert validate(program) is program


# --- Map -----------------------------------------------------------------


def test_map_is_a_stream():
    program = compile(Map(Iter(Literal([1, 2, 3])), lambda item: Mul(item, Literal(10))))
    assert program.attr(program.root, Attr.CARDINALITY) is Cardinality.STREAM


def test_map_applies_its_transform_per_item():
    tree = Collect(Map(Iter(Literal([1, 2, 3])), lambda item: Mul(item, Literal(10))))
    value, _ = run(tree)
    assert value == [10, 20, 30]


def test_map_takes_a_tree_that_reads_no_item():
    tree = Collect(Map(Iter(Literal([1, 2])), Literal(0)))
    value, _ = run(tree)
    assert value == [0, 0]


# --- Filter --------------------------------------------------------------


def test_filter_keeps_matching_items():
    tree = Collect(Filter(Iter(Literal([1, 2, 3, 4])), lambda item: Lt(item, Literal(3))))
    value, _ = run(tree)
    assert value == [1, 2]


# --- Iterator.map / Iterator.filter -------------------------------------


def test_iterator_map_takes_a_lambda():
    assert run(nu.List.of(1, 2).iter().map(lambda x: nu.Int(x) * 10).to_list())[0] == [10, 20]


def test_iterator_map_takes_a_tree_that_reads_no_item():
    assert run(nu.List.of(1, 2).iter().map(Literal(7)).to_list())[0] == [7, 7]


def test_iterator_filter_takes_a_lambda():
    assert run(nu.List.of(1, 2, 3, 4).iter().filter(lambda x: x > 2).to_list())[0] == [3, 4]


def test_iterator_filter_takes_a_tree_that_reads_no_item():
    assert run(nu.List.of(1, 2, 3).iter().filter(Literal(False)).to_list())[0] == []


@pytest.mark.parametrize("method", ["map", "filter"])
def test_iterator_methods_refuse_a_lambda_taking_more_than_the_item(method):
    xs = nu.List.of(1, 2).iter()
    with pytest.raises(TypeError, match="hands its body 1 value"):
        getattr(xs, method)(lambda x, y: x)


def test_iterator_lambdas_chain():
    xs = nu.List.of(1, 2, 3).iter().filter(lambda x: x > 1).map(lambda x: nu.Int(x) * 10)
    assert run(xs.to_list())[0] == [20, 30]


# --- composition ---------------------------------------------------------


def test_a_lens_chain_stays_a_stream_and_evaluates():
    tree = Collect(
        Filter(
            Map(Iter(Literal([1, 2, 3])), lambda item: Mul(item, Literal(10))),
            lambda item: Lt(item, Literal(25)),
        )
    )
    program = compile(tree)
    assert validate(program) is program
    value, _ = run(tree)
    assert value == [10, 20]
