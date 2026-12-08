"""kh57 atoms: read a sub-range of an int-keyed series, sampled or whole.

A ``Kh57Ref`` names a container whose keys are integers spread across levels,
built so that a uniform sample of any sub-range costs about the same whether
the range holds a thousand entries or a billion. These two atoms are the read
side of that: one draws a bounded sample, the other materializes everything.

Both take the container Ref at slot 0 and their bounds as ordinary children,
so a bound can be another Ref read at run time rather than a number fixed when
the tree was written. Both come back as a list of ``(int_key, value)`` pairs
and an absent container is the backend's to answer.

Neither is written directly in normal use. ``Kh57Ref.sample`` and
``Kh57Ref.range`` build them, already wrapped in the ``Object`` form.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from nu.lang import ScalarQuery
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET, Unset


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import IntArg, NoneArg, Nu
    from nu.lang.runtime import Runtime


__all__ = [
    "Kh57Range",
    "Kh57Sample",
]


def _child_nid(rt: Runtime, nid: int, slot: int) -> int:
    return rt.program.children[nid][slot]


def _rng(seed: int | None) -> random.Random | None:
    """The random source for one evaluation: fresh from ``seed``, None for the module one."""
    return None if seed is None else random.Random(seed)  # noqa: S311 - sampling, not crypto


_SAMPLE_OPTIONAL = ("begin", "end", "seed")


def _refuse_null(op: str, **args: object) -> None:
    """Refuse an arg that read NULL before the view is called: no key or size is NULL."""
    for name, value in args.items():
        if is_null(value):
            raise ValueError(f"{op}({name}=) read NULL: branch on it first (IsNull)")


class Kh57Sample(ScalarQuery):
    """Draws a uniform sample of a kh57 series' sub-range, in bounded time.

    Cost tracks ``n`` rather than the size of the range, so sampling a window
    holding a billion entries is no dearer than one holding a thousand. That
    is what makes it usable as the read behind a live chart over a series that
    keeps growing.

    Args:
        ref: the kh57 container Ref to sample.
        n: the ceiling on how many pairs come back. A range holding fewer
            than ``n`` entries yields all of them.
        begin: inclusive lower bound on the int key. Left out, or reading
            None, the range is open at the bottom.
        end: exclusive upper bound on the int key. Left out, or reading
            None, the range is open at the top.

    Notes:
        - ``n``, ``begin`` and ``end`` are children, so each may be a Ref
          read at run time; a raw value is wrapped as a Literal. A bound
          left out is no child at all; a bound given may still read None
          when it runs, so whether a side is open can be decided at run
          time.
        - The keyword-only ``seed`` makes the sample reproducible. It is a
          child too, so it may be computed. Each evaluation draws from a
          fresh ``random.Random(seed)``, so a seeded sample depends only on
          the seed and the data; left out, or reading None, the module
          random source is used.
        - The sample is stable under appends outside the queried range: rows
          landing above ``end`` do not disturb what a fixed window returns.
        - Bounds are evaluated after the container is opened, so a missing
          container short-circuits before they run.
        - ``n``, ``begin`` or ``end`` reading NULL raises ``ValueError``
          before the view is called; None is the open bound, NULL is not.

    Yields:
        A list of ``(int_key, value)`` pairs, unordered.

    Example:
        class State(nu.Shape):
            nums = nustd.kv.Kh57Ref.slot(int)
            cursor = nustd.kv.IntRef.slot()

        app = nu.With(
            nustd.kv.memory_navigator(),
            body=nustd.kv.Snapshot(Kh57Sample(State.nums, 200, 0, State.cursor)),
        )
    """

    def __init__(
        self,
        ref: Nu,
        n: IntArg,
        begin: IntArg | NoneArg | Unset = UNSET,
        end: IntArg | NoneArg | Unset = UNSET,
        *,
        seed: IntArg | NoneArg | Unset = UNSET,
    ) -> None:
        given = {"begin": begin, "end": end, "seed": seed}
        present = tuple(k for k in _SAMPLE_OPTIONAL if given[k] is not UNSET)
        super().__init__(ref, n, *(given[k] for k in present))
        # A field: Term.evolve copies it, so a rewrite keeps which children
        # follow ``n``.
        self._given: tuple[str, ...] = present

    def _bounds(self, values: tuple[object, ...]) -> dict[str, object]:
        """Name the optional children's values; one left out reads None, the open bound."""
        bounds: dict[str, object] = dict.fromkeys(_SAMPLE_OPTIONAL)
        bounds.update(zip(self._given, values, strict=True))
        return bounds

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]
        _ref_thunk, n_thunk, *rest = children

        def thunk(rt: Runtime) -> object:
            view = ref._fetch(rt, _child_nid(rt, nid, 0))
            n = n_thunk(rt)
            b = self._bounds(tuple(t(rt) for t in rest))
            _refuse_null("sample", n=n, **b)
            return view.sample(n, b["begin"], b["end"], rng=_rng(b["seed"]))  # type: ignore[arg-type]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]
        _ref_thunk, n_thunk, *rest = children

        async def athunk(rt: Runtime) -> object:
            view = await ref._afetch(rt, _child_nid(rt, nid, 0))
            n = await n_thunk(rt)
            b = self._bounds(tuple([await t(rt) for t in rest]))
            _refuse_null("sample", n=n, **b)
            return view.sample(n, b["begin"], b["end"], rng=_rng(b["seed"]))  # type: ignore[arg-type]

        return athunk


class Kh57Range(ScalarQuery):
    """Reads a kh57 series' sub-range whole, in ascending key order.

    The keys of a kh57 container are spread across levels, so a range is
    assembled by merging one ordered walk per level. Cost tracks the size of
    the range, unlike ``Kh57Sample``: this is the atom for a window you know
    is small, and the wrong one for a window that grows without bound.

    The merged walk is drained into a list before the value leaves the atom,
    to match ``Kh57Sample``'s scalar shape. Anyone wanting to stream iterates
    the list.

    Args:
        ref: the kh57 container Ref to read.
        begin: inclusive lower bound on the int key. Must be non-negative.
        end: exclusive upper bound on the int key. Must not exceed the key
            space the container's level layout covers.

    Notes:
        - ``begin`` and ``end`` are children, so either may be a Ref read at
          run time; a raw value is wrapped as a Literal.
        - Unlike ``Kh57Sample`` the bounds are required, not optional: there
          is no open-ended form.
        - An empty or inverted range (``begin >= end``) yields an empty list
          rather than an error. Out-of-space bounds do raise ``ValueError``.
        - Bounds are evaluated after the container is opened, so a missing
          container short-circuits before they run.
        - A bound reading NULL raises ``ValueError`` before the view is
          called.

    Yields:
        A list of ``(int_key, value)`` pairs with ``begin <= int_key < end``,
        ascending by key.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=nustd.kv.Snapshot(Kh57Range(State.nums, 0, 100)),
        )
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]
        _ref_thunk, begin_thunk, end_thunk = children

        def thunk(rt: Runtime) -> object:
            view = ref._fetch(rt, _child_nid(rt, nid, 0))
            begin = begin_thunk(rt)
            end = end_thunk(rt)
            _refuse_null("range", begin=begin, end=end)
            return list(view.range(begin, end))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]
        _ref_thunk, begin_thunk, end_thunk = children

        async def athunk(rt: Runtime) -> object:
            view = await ref._afetch(rt, _child_nid(rt, nid, 0))
            begin = await begin_thunk(rt)
            end = await end_thunk(rt)
            _refuse_null("range", begin=begin, end=end)
            return list(view.range(begin, end))

        return athunk
